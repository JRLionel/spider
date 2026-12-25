/** 本机下载：由浏览器逐块取回字节，直接写入用户选择的电脑文件夹。 */

import type { MediaResult, TaskFile, TaskSnapshot } from '../api/types'
import { API_BASE } from '../api/client'
import { savePendingDownload } from '../storage/history'
import {
  downloadResponseToBrowser,
  writeResponseToDirectory,
  type DirHandle,
} from '../utils/fsAccess'
import { buildDownloadPlan, type PlannedMediaFile } from '../utils/downloadPlan'
import type { OnlyMode } from './settings'
import { upsertTask } from './tasks'

export interface LocalDownloadOptions {
  only: OnlyMode
  workers: number
  allVideos: boolean
  timeout: number
}

function newTaskId(): string {
  return `local-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => window.setTimeout(resolve, ms))
}

function computePercent(task: TaskSnapshot): number {
  if (task.status === 'done') return 100
  if (task.total_bytes > 0) {
    return Math.min(99, Math.floor((task.downloaded_bytes * 100) / task.total_bytes))
  }
  if (task.planned_files > 0) {
    return Math.min(99, Math.floor((task.done_files * 100) / task.planned_files))
  }
  return 0
}

function sortFiles(task: TaskSnapshot): void {
  task.files.sort(
    (a, b) =>
      (a.result_index || 0) - (b.result_index || 0) ||
      String(a.kind || '').localeCompare(String(b.kind || '')) ||
      (a.index || 0) - (b.index || 0),
  )
}

function recompute(task: TaskSnapshot): void {
  task.downloaded_bytes = task.files.reduce(
    (sum, f) => sum + (f.status === 'failed' ? 0 : f.bytes || 0),
    0,
  )
  task.total_bytes = task.files.reduce((sum, f) => sum + (f.total_bytes || 0), 0)
  task.percent = computePercent(task)
}

async function fetchStream(
  url: string,
  file: PlannedMediaFile,
  timeout: number,
): Promise<Response> {
  const body: Record<string, unknown> = {
    url,
    referer: file.referer || null,
    timeout,
  }
  if (file.extract) {
    body.extract = file.extract
    body.audio_ext = file.audioExt || '.m4a'
  }
  let res: Response
  try {
    res = await fetch(`${API_BASE}/api/media/fetch`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
  } catch {
    throw new Error('无法连接本地服务，请确认服务正在运行')
  }
  if (!res.ok) {
    let message = `请求失败（HTTP ${res.status}）`
    try {
      const data = (await res.json()) as { error?: unknown }
      if (data && typeof data === 'object' && typeof data.error === 'string') {
        message = data.error
      }
    } catch {
      /* 保留默认错误信息 */
    }
    throw new Error(message)
  }
  return res
}

async function runLocalDownload(
  task: TaskSnapshot,
  files: PlannedMediaFile[],
  options: LocalDownloadOptions,
  dir: DirHandle | null,
): Promise<void> {
  let lastFlush = 0
  const flush = (force = false): void => {
    const now = Date.now()
    if (!force && now - lastFlush < 120) return
    lastFlush = now
    recompute(task)
    upsertTask({ ...task, files: task.files.map((f) => ({ ...f })) })
  }
  const onProgress = (file: TaskFile, loaded: number, total: number): void => {
    file.bytes = loaded
    if (total > 0) file.total_bytes = total
    flush()
  }

  const runFile = async (planned: PlannedMediaFile): Promise<void> => {
    const file: TaskFile = {
      key: planned.key,
      result_index: planned.resultIndex,
      kind: planned.kind,
      index: planned.index,
      total: planned.total,
      name: planned.name,
      url: planned.url,
      status: 'running',
      bytes: 0,
      total_bytes: 0,
      path: null,
      error: null,
    }
    task.files.push(file)
    sortFiles(task)
    flush(true)

    let lastError = ''
    for (const candidate of planned.candidates.length ? planned.candidates : [planned.url]) {
      if (!candidate) continue
      for (let attempt = 0; attempt < 2; attempt += 1) {
        try {
          const res = await fetchStream(candidate, planned, options.timeout)
          const written = dir
            ? await writeResponseToDirectory(dir, planned.name, res, (loaded, total) =>
                onProgress(file, loaded, total),
              )
            : await downloadResponseToBrowser(planned.name, res, (loaded, total) =>
                onProgress(file, loaded, total),
              )
          file.status = 'done'
          file.name = written.name
          file.bytes = written.bytes
          if (!file.total_bytes) file.total_bytes = written.bytes
          file.path = dir ? `${dir.name}/${written.name}` : `浏览器下载/${written.name}`
          file.error = null
          task.done_files += 1
          flush(true)
          return
        } catch (e) {
          lastError = e instanceof Error ? e.message : String(e)
          if (attempt === 0) await sleep(800)
        }
      }
    }
    file.status = 'failed'
    file.error = lastError || '下载失败'
    file.bytes = 0
    file.path = null
    task.done_files += 1
    flush(true)
  }

  task.status = 'running'
  flush(true)
  try {
    const serial = files.filter((f) => f.kind !== 'image')
    const images = files.filter((f) => f.kind === 'image')
    for (const planned of serial) {
      await runFile(planned)
    }
    if (images.length) {
      const limit = Math.max(1, Math.min(options.workers || 4, images.length))
      let cursor = 0
      const workers = Array.from({ length: limit }, async () => {
        while (cursor < images.length) {
          const current = images[cursor]
          cursor += 1
          await runFile(current)
        }
      })
      await Promise.all(workers)
    }
    task.status = 'done'
  } catch (e) {
    task.status = 'failed'
    task.error = e instanceof Error ? e.message : String(e)
  } finally {
    task.ended_at = Date.now() / 1000
    recompute(task)
    flush(true)
  }
}

export async function startLocalDownload(
  results: MediaResult[],
  options: LocalDownloadOptions,
  dir: DirHandle | null,
): Promise<string> {
  const plan = buildDownloadPlan(results, options.only, options.allVideos)
  const dirLabel = dir ? `本机文件夹：${dir.name}` : '浏览器默认下载目录'
  const task: TaskSnapshot = {
    id: newTaskId(),
    status: 'queued',
    created_at: Date.now() / 1000,
    ended_at: null,
    titles: results.map((r) => r.title || r.input_url),
    planned_files: plan.files.length,
    done_files: 0,
    percent: 0,
    downloaded_bytes: 0,
    total_bytes: 0,
    files: [],
    notes: plan.emptyResults.map(
      (item) => `《${item.title}》没有可下载的媒体（可能是纯文字笔记）`,
    ),
    error: null,
    options: {
      local: true,
      out_dir: dirLabel,
      media_dir: dirLabel,
      only: options.only,
      workers: options.workers,
      all_videos: options.allVideos,
      timeout: options.timeout,
    },
  }
  upsertTask(task)
  try {
    await savePendingDownload(task.id, results)
  } catch {
    /* 浏览器本地存储失败不影响下载任务 */
  }
  void runLocalDownload(task, plan.files, options, dir)
  return task.id
}
