import { reactive } from 'vue'
import { api, API_BASE } from '../api/client'
import type { TaskSnapshot } from '../api/types'
import { finalizeDownloadTask } from '../storage/history'
import {
  isLocalTask,
  loadLocalTaskSnapshots,
  persistLocalTask,
  removeLocalTaskSnapshot,
} from './localTasks'

export const taskState = reactive({
  items: [] as TaskSnapshot[],
  loading: false,
  error: '',
  loaded: false,
})

const streams = new Map<string, EventSource>()
const pollers = new Map<string, number>()
const refreshTimers = new Map<string, number>()
const finalizedTasks = new Set<string>()

const EVENT_TYPES = [
  'result_start',
  'result_done',
  'file_start',
  'file_progress',
  'file_done',
  'notice',
  'task_done',
]

function isFinished(task: TaskSnapshot): boolean {
  return task.status === 'done' || task.status === 'failed'
}

async function recordTaskDownload(task: TaskSnapshot): Promise<void> {
  if (finalizedTasks.has(task.id)) return
  finalizedTasks.add(task.id)
  try {
    await finalizeDownloadTask(task)
  } catch {
    finalizedTasks.delete(task.id)
  }
}

export function upsertTask(task: TaskSnapshot): void {
  const index = taskState.items.findIndex((t) => t.id === task.id)
  if (index >= 0) {
    taskState.items[index] = task
  } else {
    taskState.items.unshift(task)
  }
  taskState.items.sort((a, b) => b.created_at - a.created_at)
  if (isLocalTask(task)) {
    persistLocalTask(task)
    if (isFinished(task)) void recordTaskDownload(task)
    return
  }
  if (isFinished(task)) void recordTaskDownload(task)
}

export async function loadTasks(): Promise<void> {
  taskState.loading = true
  try {
    const { tasks } = await api.tasks()
    const activeIds = new Set(
      taskState.items
        .filter((task) => isLocalTask(task) && !isFinished(task))
        .map((task) => task.id),
    )
    const local = loadLocalTaskSnapshots(activeIds).map((snapshot) => {
      if (!activeIds.has(snapshot.id)) return snapshot
      return taskState.items.find((item) => item.id === snapshot.id) || snapshot
    })
    taskState.items = [...local, ...tasks].sort((a, b) => b.created_at - a.created_at)
    taskState.error = ''
    for (const task of taskState.items) {
      if (isLocalTask(task)) continue
      if (!isFinished(task)) trackTask(task.id)
      else void recordTaskDownload(task)
    }
  } catch (e) {
    taskState.error = e instanceof Error ? e.message : String(e)
  } finally {
    taskState.loading = false
    taskState.loaded = true
  }
}

export async function refreshTask(id: string): Promise<void> {
  if (isLocalTask(taskState.items.find((t) => t.id === id))) return
  try {
    const task = await api.task(id)
    upsertTask(task)
    if (isFinished(task)) stopTracking(id)
  } catch {
    // 任务可能已被清理，下次列表刷新会同步
    stopTracking(id)
  }
}

function scheduleRefresh(id: string): void {
  if (refreshTimers.has(id)) return
  const timer = window.setTimeout(() => {
    refreshTimers.delete(id)
    void refreshTask(id)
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
  const timer = window.setInterval(() => {
    void refreshTask(id)
  }, 900)
  pollers.set(id, timer)
  void refreshTask(id)
}

export function trackTask(id: string): void {
  if (streams.has(id) || pollers.has(id)) return
  void refreshTask(id)

  const es = new EventSource(`${API_BASE}/api/tasks/${id}/events`)
  streams.set(id, es)
  for (const name of EVENT_TYPES) {
    es.addEventListener(name, () => scheduleRefresh(id))
  }
  es.addEventListener('end', () => {
    stopTracking(id)
    void refreshTask(id)
  })
  es.onerror = () => {
    // SSE 不稳定时降级为轮询
    startPolling(id)
  }
}

export function stopTracking(id: string): void {
  stopStream(id)
  const poller = pollers.get(id)
  if (poller) {
    window.clearInterval(poller)
    pollers.delete(id)
  }
  const refresh = refreshTimers.get(id)
  if (refresh) {
    window.clearTimeout(refresh)
    refreshTimers.delete(id)
  }
}

export async function removeTask(id: string): Promise<void> {
  const task = taskState.items.find((t) => t.id === id)
  if (isLocalTask(task)) {
    if (task && !isFinished(task)) throw new Error('任务仍在运行，不能清除')
    stopTracking(id)
    removeLocalTaskSnapshot(id)
    taskState.items = taskState.items.filter((t) => t.id !== id)
    return
  }
  await api.deleteTask(id)
  stopTracking(id)
  taskState.items = taskState.items.filter((t) => t.id !== id)
}
