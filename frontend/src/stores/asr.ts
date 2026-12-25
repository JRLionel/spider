import { reactive } from 'vue'
import { api, API_BASE } from '../api/client'
import type { AsrStage, AsrStatus, AsrTask, MediaResult } from '../api/types'
import { updateHistoryPayload } from '../storage/history'

export interface AsrEntry {
  status: 'idle' | AsrStatus
  stage: AsrStage
  transcript: string
  error: string
  model: string
  taskId: string
}

export const asrState = reactive<Record<string, AsrEntry>>({})

const streams = new Map<string, EventSource>()
const pollers = new Map<string, number>()
const refreshTimers = new Map<string, number>()
const results = new Map<string, MediaResult>()

const EVENT_TYPES = ['asr_status', 'asr_done', 'asr_error']

export function asrKey(res: MediaResult): string {
  return res.item_url || res.input_url
}

export function asrOf(res: MediaResult): AsrEntry {
  const key = asrKey(res)
  if (!asrState[key]) {
    asrState[key] = {
      status: 'idle',
      stage: 'queued',
      transcript: '',
      error: '',
      model: '',
      taskId: '',
    }
  }
  return asrState[key]
}

export function isAsrBusy(res: MediaResult): boolean {
  const entry = asrOf(res)
  return entry.status === 'queued' || entry.status === 'running'
}

function finished(status: AsrEntry['status']): boolean {
  return status === 'done' || status === 'failed'
}

function applyTask(res: MediaResult, task: AsrTask): void {
  const entry = asrOf(res)
  entry.status = task.status
  entry.stage = task.stage
  entry.error = task.error || ''
  if (task.model) entry.model = task.model
  if (task.transcript) {
    const changed = res.transcript !== task.transcript
    entry.transcript = task.transcript
    res.transcript = task.transcript
    const extra: Record<string, unknown> = { ...(res.extra || {}), text_source: 'asr' }
    delete extra.asr_required
    res.extra = extra
    if (changed) {
      void updateHistoryPayload(res, {
        transcript: task.transcript,
        extra,
      }).catch(() => undefined)
    }
  }
}

async function refresh(id: string): Promise<void> {
  try {
    const task = await api.asrTask(id)
    const res = results.get(id)
    if (res) applyTask(res, task)
    if (finished(task.status)) stopTracking(id)
  } catch {
    stopTracking(id)
  }
}

function scheduleRefresh(id: string): void {
  if (refreshTimers.has(id)) return
  const timer = window.setTimeout(() => {
    refreshTimers.delete(id)
    void refresh(id)
  }, 120)
  refreshTimers.set(id, timer)
}

function stopStream(id: string): void {
  const es = streams.get(id)
  if (es) {
    es.close()
    streams.delete(id)
  }
}

function startPolling(id: string): void {
  stopStream(id)
  if (pollers.has(id)) return
  const timer = window.setInterval(() => void refresh(id), 900)
  pollers.set(id, timer)
  void refresh(id)
}

function track(id: string): void {
  if (streams.has(id) || pollers.has(id)) return
  void refresh(id)

  const es = new EventSource(`${API_BASE}/api/transcribe/${id}/events`)
  streams.set(id, es)
  for (const name of EVENT_TYPES) {
    es.addEventListener(name, () => scheduleRefresh(id))
  }
  es.addEventListener('end', () => {
    stopTracking(id)
    void refresh(id)
  })
  es.onerror = () => startPolling(id)
}

function stopTracking(id: string): void {
  stopStream(id)
  const poller = pollers.get(id)
  if (poller) {
    window.clearInterval(poller)
    pollers.delete(id)
  }
  const timer = refreshTimers.get(id)
  if (timer) {
    window.clearTimeout(timer)
    refreshTimers.delete(id)
  }
}

export async function startTranscribe(res: MediaResult): Promise<void> {
  const entry = asrOf(res)
  if (entry.status === 'queued' || entry.status === 'running') return
  entry.status = 'queued'
  entry.stage = 'queued'
  entry.error = ''
  entry.transcript = ''
  try {
    const { task_id, task } = await api.transcribe(res)
    entry.taskId = task_id
    results.set(task_id, res)
    applyTask(res, task)
    track(task_id)
  } catch (e) {
    entry.status = 'failed'
    entry.stage = 'failed'
    entry.error = e instanceof Error ? e.message : String(e)
  }
}
