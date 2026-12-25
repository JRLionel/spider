import type {
  HistoryDetailResponse,
  HistoryDownload,
  HistoryFile,
  HistoryItem,
  HistoryListResponse,
  HistoryStats,
  MediaResult,
  TaskSnapshot,
} from '../api/types'
import { openDb, plain, requestToPromise, transactionDone } from '../utils/idb'

interface HistoryRecord extends HistoryItem {
  dedupe_key: string
}

interface DownloadRecord extends HistoryDownload {
  history_id: number | null
}

type NewHistoryRecord = Omit<HistoryRecord, 'id'> & { id?: number }

export interface DownloadRowInput {
  history_id: number | null
  title: string
  files: HistoryFile[]
}

interface PendingDownload {
  task_id: string
  created_at: number
  items: Array<{ key: string; title: string }>
}

export function dedupeKey(res: MediaResult): string {
  const platform = (res.platform || '').trim()
  const itemId = (res.item_id || '').trim()
  if (itemId) return `${platform}:${itemId}`
  return `${platform}:url:${(res.input_url || '').trim()}`
}

function bestQuality(streams: MediaResult['video_streams']): string | null {
  let best: NonNullable<MediaResult['video_streams']>[number] | null = null
  let bestScore = -1
  for (const stream of streams || []) {
    const score = (stream.height || 0) * 1000000 + (stream.size || 0)
    if (score > bestScore) {
      bestScore = score
      best = stream
    }
  }
  if (!best) return null
  if (best.quality) return String(best.quality)
  if (best.width && best.height) return `${best.width}x${best.height}`
  if (best.height) return `${best.height}P`
  return null
}

function toHistoryItem(record: HistoryRecord): HistoryItem {
  return {
    id: record.id,
    created_at: record.created_at,
    parsed_at: record.parsed_at,
    platform: record.platform,
    platform_label: record.platform_label,
    kind: record.kind,
    item_id: record.item_id,
    input_url: record.input_url,
    item_url: record.item_url,
    title: record.title,
    author: record.author,
    cover: record.cover,
    duration: record.duration,
    ok: record.ok,
    video_count: record.video_count,
    image_count: record.image_count,
    best_quality: record.best_quality,
    download_count: record.download_count,
    last_download_at: record.last_download_at,
    payload: record.payload,
  }
}

function toDownload(record: DownloadRecord): HistoryDownload {
  return {
    id: record.id,
    task_id: record.task_id,
    created_at: record.created_at,
    status: record.status,
    out_dir: record.out_dir,
    title: record.title,
    error: record.error,
    files: record.files || [],
  }
}

function buildRecord(
  payload: MediaResult,
  existing: HistoryRecord | undefined,
  key: string,
  now: number,
): NewHistoryRecord {
  const streams = payload.video_streams || []
  const images = payload.image_details || []
  const record: NewHistoryRecord = {
    dedupe_key: key,
    created_at: existing?.created_at ?? now,
    parsed_at: now,
    platform: payload.platform || '',
    platform_label: payload.platform_label || '',
    kind: payload.kind || '',
    item_id: payload.item_id ?? null,
    input_url: payload.input_url || '',
    item_url: payload.item_url ?? null,
    title: payload.title ?? null,
    author: payload.author ?? null,
    cover: payload.cover ?? null,
    duration: payload.duration ?? null,
    ok: true,
    video_count: streams.length,
    image_count: images.length,
    best_quality: bestQuality(streams),
    download_count: existing?.download_count ?? 0,
    last_download_at: existing?.last_download_at ?? null,
    payload,
  }
  if (existing) record.id = existing.id
  return record
}

function computeStats(all: HistoryRecord[]): HistoryStats {
  const cutoff = Date.now() / 1000 - 7 * 86400
  let video = 0
  let audio = 0
  let note = 0
  let week = 0
  const platforms = new Map<string, { label: string; count: number }>()
  for (const item of all) {
    if (item.ok) {
      if (item.kind === 'video') video += 1
      else if (item.kind === 'audio') audio += 1
      else note += 1
    }
    if ((item.parsed_at || 0) >= cutoff) week += 1
    const value = item.platform || ''
    const entry = platforms.get(value) || {
      label: item.platform_label || item.platform || '未知来源',
      count: 0,
    }
    entry.count += 1
    platforms.set(value, entry)
  }
  return {
    all: all.length,
    video,
    audio,
    note,
    week,
    platforms: [...platforms.entries()]
      .map(([value, info]) => ({ value, label: info.label, count: info.count }))
      .sort((a, b) => b.count - a.count),
  }
}

async function upsertResult(res: MediaResult, now: number): Promise<number | null> {
  if (!res.ok) return null
  const db = await openDb()
  const key = dedupeKey(res)
  return new Promise((resolve, reject) => {
    const tx = db.transaction('history', 'readwrite')
    const store = tx.objectStore('history')
    const getReq = store.index('dedupe_key').get(key)
    let savedId: number | null = null
    getReq.onsuccess = () => {
      const existing = getReq.result as HistoryRecord | undefined
      const payload = plain(res)
      if (existing) {
        const old = existing.payload || ({} as MediaResult)
        if (!(payload.transcript || '').trim() && old.transcript) {
          payload.transcript = old.transcript
        }
        if (!(payload.summary || '').trim() && old.summary) {
          payload.summary = old.summary
        }
      }
      const putReq = store.put(buildRecord(payload, existing, key, now))
      putReq.onsuccess = () => {
        savedId = putReq.result as number
      }
      putReq.onerror = () => reject(putReq.error)
    }
    getReq.onerror = () => reject(getReq.error)
    tx.oncomplete = () => resolve(savedId)
    tx.onerror = () => reject(tx.error)
    tx.onabort = () => reject(tx.error)
  })
}

export async function saveParseResults(
  results: MediaResult[],
  now = Date.now() / 1000,
): Promise<Array<number | null>> {
  const ids: Array<number | null> = []
  for (const res of results) {
    ids.push(await upsertResult(res, now))
  }
  return ids
}

export async function listHistory(params: {
  limit?: number
  offset?: number
  keyword?: string
  platform?: string
  kind?: string
}): Promise<HistoryListResponse> {
  const limit = Math.max(1, Math.min(Number(params.limit) || 20, 100))
  const offset = Math.max(0, Number(params.offset) || 0)
  const keyword = (params.keyword || '').trim().toLowerCase()
  const platform = (params.platform || '').trim()
  const kind = params.kind || ''
  const db = await openDb()
  const tx = db.transaction('history', 'readonly')
  const all = (await requestToPromise(
    tx.objectStore('history').getAll(),
  )) as HistoryRecord[]
  const stats = computeStats(all)
  const filtered = all.filter((item) => {
    if (keyword) {
      const haystack = [item.title || '', item.author || '', item.input_url || '']
        .join('\n')
        .toLowerCase()
      if (!haystack.includes(keyword)) return false
    }
    if (platform && (item.platform || '') !== platform) return false
    if (kind === 'video' && !(item.ok && item.kind === 'video')) return false
    if (kind === 'audio' && !(item.ok && item.kind === 'audio')) return false
    if (kind === 'note' && !(item.ok && item.kind !== 'video' && item.kind !== 'audio')) {
      return false
    }
    return true
  })
  filtered.sort((a, b) => b.parsed_at - a.parsed_at || b.id - a.id)
  return {
    items: filtered.slice(offset, offset + limit).map(toHistoryItem),
    total: filtered.length,
    stats,
  }
}

async function downloadsOf(historyId: number): Promise<DownloadRecord[]> {
  const db = await openDb()
  const tx = db.transaction('downloads', 'readonly')
  return (await requestToPromise(
    tx.objectStore('downloads').index('history_id').getAll(historyId),
  )) as DownloadRecord[]
}

export async function getHistoryItem(id: number): Promise<HistoryDetailResponse | null> {
  const db = await openDb()
  const tx = db.transaction(['history', 'downloads'], 'readonly')
  const record = (await requestToPromise(
    tx.objectStore('history').get(id),
  )) as HistoryRecord | undefined
  if (!record) return null
  const downloads = await downloadsOf(id)
  downloads.sort((a, b) => b.created_at - a.created_at || b.id - a.id)
  return { item: toHistoryItem(record), downloads: downloads.map(toDownload) }
}

export async function findHistoryIdByKey(key: string): Promise<number | null> {
  const db = await openDb()
  const tx = db.transaction('history', 'readonly')
  const record = (await requestToPromise(
    tx.objectStore('history').index('dedupe_key').get(key),
  )) as HistoryRecord | undefined
  return record ? record.id : null
}

export function findHistoryIdByResult(res: MediaResult): Promise<number | null> {
  return findHistoryIdByKey(dedupeKey(res))
}

export async function updateHistoryPayload(
  res: MediaResult,
  patch: Partial<MediaResult>,
): Promise<void> {
  const db = await openDb()
  const key = dedupeKey(res)
  const existing = (await requestToPromise(
    db.transaction('history', 'readonly').objectStore('history').index('dedupe_key').get(key),
  )) as HistoryRecord | undefined
  if (!existing) {
    if (!res.ok) return
    await upsertResult(plain({ ...res, ...patch }), Date.now() / 1000)
    return
  }
  const payload: MediaResult = { ...plain(existing.payload), ...plain(patch) }
  const tx = db.transaction('history', 'readwrite')
  tx.objectStore('history').put({ ...existing, payload })
  await transactionDone(tx)
}

export async function deleteHistoryItem(id: number): Promise<boolean> {
  const db = await openDb()
  const keys = (await requestToPromise(
    db.transaction('history', 'readonly').objectStore('history').getAllKeys(),
  )) as number[]
  if (!keys.includes(id)) return false
  const downloads = await downloadsOf(id)
  const tx = db.transaction(['history', 'downloads'], 'readwrite')
  tx.objectStore('history').delete(id)
  for (const download of downloads) tx.objectStore('downloads').delete(download.id)
  await transactionDone(tx)
  return true
}

export async function deleteHistoryMany(ids: number[]): Promise<number> {
  const unique = [...new Set(ids.map((value) => Number(value)).filter((value) => Number.isFinite(value)))]
  if (!unique.length) return 0
  const db = await openDb()
  const keys = (await requestToPromise(
    db.transaction('history', 'readonly').objectStore('history').getAllKeys(),
  )) as number[]
  const existing = unique.filter((id) => keys.includes(id))
  if (!existing.length) return 0
  const allDownloads = (await requestToPromise(
    db.transaction('downloads', 'readonly').objectStore('downloads').getAll(),
  )) as DownloadRecord[]
  const tx = db.transaction(['history', 'downloads'], 'readwrite')
  for (const id of existing) tx.objectStore('history').delete(id)
  for (const download of allDownloads) {
    if (download.history_id !== null && existing.includes(download.history_id)) {
      tx.objectStore('downloads').delete(download.id)
    }
  }
  await transactionDone(tx)
  return existing.length
}

async function deleteDownloadsByTask(taskId: string): Promise<void> {
  const db = await openDb()
  const keys = (await requestToPromise(
    db.transaction('downloads', 'readonly').objectStore('downloads').index('task_id').getAllKeys(taskId),
  )) as IDBValidKey[]
  if (!keys.length) return
  const tx = db.transaction('downloads', 'readwrite')
  for (const key of keys) tx.objectStore('downloads').delete(key)
  await transactionDone(tx)
}

export async function saveDownloadRecords(
  taskId: string,
  status: string,
  outDir: string,
  createdAt: number,
  rows: DownloadRowInput[],
  taskError?: string | null,
): Promise<void> {
  await deleteDownloadsByTask(taskId)
  const db = await openDb()
  for (const row of rows) {
    const tx = db.transaction('downloads', 'readwrite')
    tx.objectStore('downloads').add({
      task_id: taskId,
      history_id: row.history_id,
      created_at: createdAt,
      status,
      out_dir: outDir,
      title: row.title,
      error: taskError ?? null,
      files: plain(row.files),
    })
    await transactionDone(tx)
    const saved = row.files.some((file) => file.status === 'done')
    if (row.history_id && saved) {
      const historyTx = db.transaction('history', 'readwrite')
      const store = historyTx.objectStore('history')
      const req = store.get(row.history_id)
      req.onsuccess = () => {
        const item = req.result as HistoryRecord | undefined
        if (!item) return
        item.download_count = (item.download_count || 0) + 1
        item.last_download_at = createdAt
        store.put(item)
      }
      await transactionDone(historyTx)
    }
  }
}

export async function savePendingDownload(
  taskId: string,
  results: MediaResult[],
): Promise<void> {
  const good = results.filter(
    (res) =>
      res.ok &&
      ((res.video_streams?.length || 0) > 0 ||
        (res.image_details?.length || 0) > 0 ||
        Boolean(res.audio_url)),
  )
  const record: PendingDownload = {
    task_id: taskId,
    created_at: Date.now() / 1000,
    items: good.map((res) => ({
      key: dedupeKey(res),
      title: res.title || res.input_url,
    })),
  }
  const db = await openDb()
  const tx = db.transaction('pending_downloads', 'readwrite')
  tx.objectStore('pending_downloads').put(record)
  await transactionDone(tx)
}

async function getPendingDownload(taskId: string): Promise<PendingDownload | null> {
  const db = await openDb()
  const tx = db.transaction('pending_downloads', 'readonly')
  const record = (await requestToPromise(
    tx.objectStore('pending_downloads').get(taskId),
  )) as PendingDownload | undefined
  return record || null
}

async function deletePendingDownload(taskId: string): Promise<void> {
  const db = await openDb()
  const tx = db.transaction('pending_downloads', 'readwrite')
  tx.objectStore('pending_downloads').delete(taskId)
  await transactionDone(tx)
}

export async function finalizeDownloadTask(task: TaskSnapshot): Promise<boolean> {
  const pending = await getPendingDownload(task.id)
  if (!pending) return false
  const filesByIndex = new Map<number, HistoryFile[]>()
  for (const file of task.files) {
    if (file.status !== 'done' && file.status !== 'failed') continue
    const index = file.result_index || 0
    const list = filesByIndex.get(index) || []
    list.push({
      name: file.name,
      kind: file.kind,
      index: file.index ?? null,
      path: file.path ?? null,
      bytes: file.bytes || 0,
      status: file.status,
      error: file.error ?? null,
    })
    filesByIndex.set(index, list)
  }
  const rows: DownloadRowInput[] = []
  for (let i = 0; i < pending.items.length; i += 1) {
    const item = pending.items[i]
    const historyId = await findHistoryIdByKey(item.key)
    rows.push({
      history_id: historyId,
      title: item.title,
      files: filesByIndex.get(i + 1) || [],
    })
  }
  const outDir =
    typeof task.options?.out_dir === 'string' ? task.options.out_dir : ''
  const createdAt = task.ended_at || Date.now() / 1000
  await saveDownloadRecords(task.id, task.status, outDir, createdAt, rows, task.error ?? null)
  await deletePendingDownload(task.id)
  return true
}
