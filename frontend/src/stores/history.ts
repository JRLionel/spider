import { reactive } from 'vue'
import type { HistoryDetailResponse, HistoryItem, HistoryStats } from '../api/types'
import {
  deleteHistoryItem,
  deleteHistoryMany,
  getHistoryItem,
  listHistory,
} from '../storage/history'

export type HistoryKind = '' | 'video' | 'audio' | 'note'

const PAGE = 20

const emptyStats = (): HistoryStats => ({
  all: 0,
  video: 0,
  audio: 0,
  note: 0,
  week: 0,
  platforms: [],
})

export const historyState = reactive({
  items: [] as HistoryItem[],
  total: 0,
  stats: emptyStats(),
  loading: false,
  loadingMore: false,
  error: '',
  loaded: false,
  filters: { keyword: '', platform: '', kind: '' as HistoryKind },
  expandedId: null as number | null,
  detail: null as HistoryDetailResponse | null,
  detailLoading: false,
})

function message(e: unknown): string {
  return e instanceof Error ? e.message : String(e)
}

export async function loadHistory(): Promise<void> {
  historyState.loading = true
  try {
    const data = await listHistory({
      limit: PAGE,
      offset: 0,
      ...historyState.filters,
    })
    historyState.items = data.items
    historyState.total = data.total
    historyState.stats = data.stats
    historyState.error = ''
    if (
      historyState.expandedId !== null &&
      !data.items.some((item) => item.id === historyState.expandedId)
    ) {
      historyState.expandedId = null
      historyState.detail = null
    }
  } catch (e) {
    historyState.error = message(e)
  } finally {
    historyState.loading = false
    historyState.loaded = true
  }
}

export async function loadMore(): Promise<void> {
  if (historyState.loadingMore || historyState.items.length >= historyState.total) return
  historyState.loadingMore = true
  try {
    const data = await listHistory({
      limit: PAGE,
      offset: historyState.items.length,
      ...historyState.filters,
    })
    const seen = new Set(historyState.items.map((item) => item.id))
    historyState.items = [
      ...historyState.items,
      ...data.items.filter((item) => !seen.has(item.id)),
    ]
    historyState.total = data.total
  } catch (e) {
    historyState.error = message(e)
  } finally {
    historyState.loadingMore = false
  }
}

export function setFilter(
  patch: Partial<{ keyword: string; platform: string; kind: HistoryKind }>,
): void {
  Object.assign(historyState.filters, patch)
  historyState.expandedId = null
  historyState.detail = null
}

export async function toggleExpand(item: HistoryItem): Promise<void> {
  if (historyState.expandedId === item.id) {
    historyState.expandedId = null
    historyState.detail = null
    return
  }
  historyState.expandedId = item.id
  historyState.detail = null
  historyState.detailLoading = true
  try {
    historyState.detail = await getHistoryItem(item.id)
  } catch (e) {
    historyState.error = message(e)
    historyState.expandedId = null
  } finally {
    historyState.detailLoading = false
  }
}

export async function removeHistory(id: number): Promise<void> {
  const deleted = await deleteHistoryItem(id)
  if (!deleted) throw new Error('历史记录不存在')
  if (historyState.expandedId === id) {
    historyState.expandedId = null
    historyState.detail = null
  }
  await loadHistory()
}

export async function removeHistoryBatch(ids: number[]): Promise<{ deleted: number }> {
  const deleted = await deleteHistoryMany(ids)
  if (historyState.expandedId !== null && ids.includes(historyState.expandedId)) {
    historyState.expandedId = null
    historyState.detail = null
  }
  await loadHistory()
  return { deleted }
}
