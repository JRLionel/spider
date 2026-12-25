import { reactive } from 'vue'
import { api } from '../api/client'
import type { MediaResult } from '../api/types'
import { updateHistoryPayload } from '../storage/history'
import { contentText } from '../utils/format'

export interface SummaryEntry {
  status: 'idle' | 'running' | 'done' | 'failed'
  summary: string
  error: string
  model: string
}

export const summaryState = reactive<Record<string, SummaryEntry>>({})

export function summaryKey(res: MediaResult): string {
  return res.item_url || res.input_url
}

/** 可用于总结的原文：字幕/转写稿、图文正文、简介或歌词。 */
export function summarySource(res: MediaResult): string {
  return contentText(res)
}

export function canSummarize(res: MediaResult): boolean {
  return res.ok && Boolean(summarySource(res))
}

export function summaryOf(res: MediaResult): SummaryEntry {
  const key = summaryKey(res)
  if (!summaryState[key]) {
    summaryState[key] = {
      status: res.summary ? 'done' : 'idle',
      summary: res.summary || '',
      error: '',
      model: '',
    }
  }
  const entry = summaryState[key]
  if (entry.status === 'idle' && res.summary) {
    entry.summary = res.summary
    entry.status = 'done'
  }
  return entry
}

export function isSummaryBusy(res: MediaResult): boolean {
  return summaryOf(res).status === 'running'
}

export async function startSummary(res: MediaResult): Promise<boolean> {
  const entry = summaryOf(res)
  if (entry.status === 'running') return false
  const text = summarySource(res)
  if (!text) {
    entry.status = 'failed'
    entry.error = res.kind === 'video' ? '请先提取视频文案再总结' : '这条内容没有可总结的文案'
    return false
  }
  const previous = entry.summary
  entry.status = 'running'
  entry.error = ''
  try {
    const data = await api.summarize(res)
    entry.summary = data.summary
    entry.model = data.model || ''
    entry.status = 'done'
    res.summary = data.summary
    try {
      await updateHistoryPayload(res, { summary: data.summary })
    } catch {
      /* 浏览器本地存储失败不影响当前展示 */
    }
    return true
  } catch (e) {
    entry.summary = previous
    entry.status = previous ? 'done' : 'failed'
    entry.error = e instanceof Error ? e.message : String(e)
    return false
  }
}
