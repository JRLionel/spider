import { reactive } from 'vue'
import { api } from '../api/client'
import type { TaskSnapshot } from '../api/types'

export const taskState = reactive({
  items: [] as TaskSnapshot[],
  loading: false,
  error: '',
  loaded: false,
})

const streams = new Map<string, EventSource>()
const pollers = new Map<string, number>()
const refreshTimers = new Map<string, number>()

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

export function upsertTask(task: TaskSnapshot): void {
  const index = taskState.items.findIndex((t) => t.id === task.id)
  if (index >= 0) {
    taskState.items[index] = task
  } else {
    taskState.items.unshift(task)
  }
  taskState.items.sort((a, b) => b.created_at - a.created_at)
}

export async function loadTasks(): Promise<void> {
  taskState.loading = true
  try {
    const { tasks } = await api.tasks()
    taskState.items = tasks
    taskState.error = ''
    for (const task of tasks) {
      if (!isFinished(task)) trackTask(task.id)
    }
  } catch (e) {
    taskState.error = e instanceof Error ? e.message : String(e)
  } finally {
    taskState.loading = false
    taskState.loaded = true
  }
}

export async function refreshTask(id: string): Promise<void> {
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

  const es = new EventSource(`/api/tasks/${id}/events`)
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
  await api.deleteTask(id)
  stopTracking(id)
  taskState.items = taskState.items.filter((t) => t.id !== id)
}
