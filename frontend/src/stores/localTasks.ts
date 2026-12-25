/** 本机下载任务快照的本地持久化：刷新页面后仍能看到历史记录。 */

import type { TaskSnapshot } from '../api/types'

const KEY = 'bagaoji.localTasks.v1'
const MAX = 30

export function isLocalTask(task: TaskSnapshot | null | undefined): boolean {
  const options = task?.options as Record<string, unknown> | undefined
  return Boolean(options && options.local === true)
}

function read(): TaskSnapshot[] {
  try {
    const raw = localStorage.getItem(KEY)
    if (!raw) return []
    const data = JSON.parse(raw)
    return Array.isArray(data) ? (data as TaskSnapshot[]) : []
  } catch {
    return []
  }
}

function write(items: TaskSnapshot[]): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(items.slice(0, MAX)))
  } catch {
    /* 存储不可用时忽略 */
  }
}

export function loadLocalTaskSnapshots(activeIds: Set<string> = new Set()): TaskSnapshot[] {
  const items = read()
  const now = Date.now() / 1000
  let changed = false
  for (const task of items) {
    if ((task.status === 'queued' || task.status === 'running') && !activeIds.has(task.id)) {
      task.status = 'failed'
      task.error = '页面刷新或关闭，本机下载已中断'
      task.ended_at = now
      changed = true
    }
  }
  if (changed) write(items)
  return items
}

export function persistLocalTask(task: TaskSnapshot): void {
  const items = read()
  const snapshot = JSON.parse(JSON.stringify(task)) as TaskSnapshot
  const index = items.findIndex((item) => item.id === task.id)
  if (index >= 0) items[index] = snapshot
  else items.unshift(snapshot)
  items.sort((a, b) => b.created_at - a.created_at)
  write(items)
}

export function removeLocalTaskSnapshot(id: string): void {
  write(read().filter((item) => item.id !== id))
}
