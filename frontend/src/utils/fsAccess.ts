/** 浏览器文件系统访问：选择本机文件夹并把下载流直接写入用户电脑。 */

export interface DirHandle {
  name: string
  getFileHandle(name: string, options?: { create?: boolean }): Promise<FileHandle>
  removeEntry?(name: string): Promise<void>
  queryPermission?(options: { mode: 'readwrite' }): Promise<PermissionState>
  requestPermission?(options: { mode: 'readwrite' }): Promise<PermissionState>
}

export interface FileHandle {
  createWritable(): Promise<WritableStreamLike>
}

interface WritableStreamLike {
  write(chunk: Uint8Array): Promise<void>
  close(): Promise<void>
  abort?(): Promise<void>
}

interface PickerWindow extends Window {
  showDirectoryPicker?: (options?: {
    id?: string
    mode?: 'read' | 'readwrite'
  }) => Promise<DirHandle>
}

const CT_EXT: Record<string, string> = {
  'video/mp4': '.mp4',
  'video/webm': '.webm',
  'video/quicktime': '.mov',
  'video/x-matroska': '.mkv',
  'video/x-flv': '.flv',
  'audio/mpeg': '.mp3',
  'audio/mp4': '.m4a',
  'audio/aac': '.aac',
  'audio/wav': '.wav',
  'audio/ogg': '.ogg',
  'audio/flac': '.flac',
  'image/jpeg': '.jpg',
  'image/png': '.png',
  'image/webp': '.webp',
  'image/gif': '.gif',
  'image/heic': '.heic',
}

export function extFromContentType(contentType?: string | null): string {
  const key = String(contentType || '').split(';')[0].trim().toLowerCase()
  return CT_EXT[key] || ''
}

export function supportsDirectoryPicker(): boolean {
  return typeof (window as PickerWindow).showDirectoryPicker === 'function'
}

export async function pickDirectory(): Promise<DirHandle | null> {
  const picker = (window as PickerWindow).showDirectoryPicker
  if (!picker) throw new Error('当前浏览器不支持选择本机文件夹，请使用 Chrome 或 Edge 并通过 HTTPS 访问')
  try {
    return await picker({ id: 'bagaoji-media', mode: 'readwrite' })
  } catch (e) {
    if (e instanceof DOMException && e.name === 'AbortError') return null
    throw e
  }
}

export async function ensureWritePermission(handle: DirHandle): Promise<boolean> {
  try {
    if (handle.queryPermission) {
      const state = await handle.queryPermission({ mode: 'readwrite' })
      if (state === 'granted') return true
    }
    if (handle.requestPermission) {
      return (await handle.requestPermission({ mode: 'readwrite' })) === 'granted'
    }
    return true
  } catch {
    return false
  }
}

// ------------------------------------------------------------ 句柄持久化

const DB_NAME = 'bagaoji-fs'
const STORE = 'handles'
const KEY = 'downloadDir'

function openFsDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, 1)
    req.onupgradeneeded = () => {
      if (!req.result.objectStoreNames.contains(STORE)) {
        req.result.createObjectStore(STORE)
      }
    }
    req.onsuccess = () => resolve(req.result)
    req.onerror = () => reject(req.error ?? new Error('无法打开浏览器本地数据库'))
  })
}

export async function loadSavedDirectory(): Promise<DirHandle | null> {
  try {
    const db = await openFsDb()
    return await new Promise<DirHandle | null>((resolve, reject) => {
      const tx = db.transaction(STORE, 'readonly')
      const req = tx.objectStore(STORE).get(KEY)
      req.onsuccess = () => resolve((req.result as DirHandle | undefined) || null)
      req.onerror = () => reject(req.error)
    })
  } catch {
    return null
  }
}

export async function saveDirectory(handle: DirHandle): Promise<void> {
  try {
    const db = await openFsDb()
    await new Promise<void>((resolve, reject) => {
      const tx = db.transaction(STORE, 'readwrite')
      tx.objectStore(STORE).put(handle, KEY)
      tx.oncomplete = () => resolve()
      tx.onerror = () => reject(tx.error)
      tx.onabort = () => reject(tx.error)
    })
  } catch {
    /* 句柄持久化失败不影响本次下载 */
  }
}

// ------------------------------------------------------------ 文件写入

function replaceExt(name: string, ext: string): string {
  const dot = name.lastIndexOf('.')
  const stem = dot > 0 ? name.slice(0, dot) : name
  return stem + ext
}

export async function uniqueFileName(dir: DirHandle, desired: string): Promise<string> {
  const dot = desired.lastIndexOf('.')
  const stem = dot > 0 ? desired.slice(0, dot) : desired
  const ext = dot > 0 ? desired.slice(dot) : ''
  for (let k = 0; k < 500; k += 1) {
    const candidate = k === 0 ? desired : `${stem}(${k})${ext}`
    try {
      await dir.getFileHandle(candidate)
    } catch (e) {
      if (e instanceof DOMException && e.name === 'NotFoundError') return candidate
      if (e instanceof Error && 'name' in e && (e as { name?: string }).name === 'NotFoundError') {
        return candidate
      }
      return candidate
    }
  }
  return `${stem}(${Date.now()})${ext}`
}

export interface WrittenFile {
  name: string
  bytes: number
}

/** 把 fetch 的响应体流式写入所选文件夹，按 Content-Type 修正后缀。 */
export async function writeResponseToDirectory(
  dir: DirHandle,
  desiredName: string,
  response: Response,
  onProgress: (loaded: number, total: number) => void,
): Promise<WrittenFile> {
  let name = desiredName
  const realExt = extFromContentType(response.headers.get('content-type'))
  if (realExt) {
    const currentExt = desiredName.includes('.')
      ? desiredName.slice(desiredName.lastIndexOf('.')).toLowerCase()
      : ''
    if (currentExt !== realExt) name = replaceExt(name, realExt)
  }
  name = await uniqueFileName(dir, name)
  const fileHandle = await dir.getFileHandle(name, { create: true })
  const writable = await fileHandle.createWritable()
  const total = Number(response.headers.get('content-length') || 0)
  let loaded = 0
  try {
    const reader = response.body?.getReader()
    if (!reader) {
      const buf = new Uint8Array(await response.arrayBuffer())
      await writable.write(buf)
      loaded = buf.byteLength
      onProgress(loaded, total || loaded)
    } else {
      for (;;) {
        const { done, value } = await reader.read()
        if (done) break
        if (value?.byteLength) {
          await writable.write(value)
          loaded += value.byteLength
          onProgress(loaded, total)
        }
      }
    }
    await writable.close()
    return { name, bytes: loaded }
  } catch (e) {
    try {
      await writable.abort?.()
    } catch {
      /* 忽略中止异常 */
    }
    try {
      await dir.removeEntry?.(name)
    } catch {
      /* 忽略清理失败 */
    }
    throw e
  }
}

/** 无文件夹权限时的兜底：把文件交给浏览器默认下载目录。 */
export async function downloadResponseToBrowser(
  desiredName: string,
  response: Response,
  onProgress: (loaded: number, total: number) => void,
): Promise<WrittenFile> {
  let name = desiredName
  const contentType = (response.headers.get('content-type') || 'application/octet-stream').split(';')[0]
  const realExt = extFromContentType(contentType)
  if (realExt) {
    const currentExt = desiredName.includes('.')
      ? desiredName.slice(desiredName.lastIndexOf('.')).toLowerCase()
      : ''
    if (currentExt !== realExt) name = replaceExt(name, realExt)
  }
  const total = Number(response.headers.get('content-length') || 0)
  const chunks: Uint8Array[] = []
  let loaded = 0
  const reader = response.body?.getReader()
  if (!reader) {
    const buf = new Uint8Array(await response.arrayBuffer())
    chunks.push(buf)
    loaded = buf.byteLength
    onProgress(loaded, total || loaded)
  } else {
    for (;;) {
      const { done, value } = await reader.read()
      if (done) break
      if (value?.byteLength) {
        chunks.push(value)
        loaded += value.byteLength
        onProgress(loaded, total)
      }
    }
  }
  const blob = new Blob(chunks as BlobPart[], { type: contentType || 'application/octet-stream' })
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = name
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
  window.setTimeout(() => URL.revokeObjectURL(url), 30000)
  return { name, bytes: loaded }
}
