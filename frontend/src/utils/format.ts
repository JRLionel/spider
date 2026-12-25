import type { AccessInfo, MediaResult } from '../api/types'

const URL_RE = /https?:\/\/[^\s\u4e00-\u9fff（）()【】[\]，,。、；;"'<>]+/g

export function extractUrls(text: string): string[] {
  const found = text.match(URL_RE) || []
  return found.map((u) => u.replace(/[.,;:)]+$/, ''))
}

export function humanBytes(n?: number | null): string {
  const value = Number(n || 0)
  if (!value) return '—'
  const units = ['B', 'KB', 'MB', 'GB']
  let v = value
  for (const unit of units) {
    if (v < 1024 || unit === 'GB') {
      return unit === 'B' ? `${Math.round(v)}B` : `${v.toFixed(1)}${unit}`
    }
    v /= 1024
  }
  return '—'
}

export function fmtDuration(sec?: number | null): string {
  if (!sec) return ''
  const total = Math.round(Number(sec))
  if (!Number.isFinite(total)) return ''
  const h = Math.floor(total / 3600)
  const m = Math.floor((total % 3600) / 60)
  const s = total % 60
  const pad = (x: number) => String(x).padStart(2, '0')
  return h ? `${h}:${pad(m)}:${pad(s)}` : `${m}:${pad(s)}`
}

export function fmtDateTime(ts?: number | null): string {
  if (!ts) return '—'
  const d = new Date(ts * 1000)
  const pad = (x: number) => String(x).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(
    d.getHours(),
  )}:${pad(d.getMinutes())}`
}

export function fmtClock(ts?: number | null): string {
  if (!ts) return ''
  const d = new Date(ts * 1000)
  const pad = (x: number) => String(x).padStart(2, '0')
  return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
}

export function safeName(s?: string | null, limit = 60): string {
  const cleaned = (s || '')
    .replace(/[\\/:*?"<>|\r\n\t]+/g, '_')
    .replace(/\s+/g, ' ')
    .replace(/^[ ._]+|[ ._]+$/g, '')
  return cleaned.slice(0, limit) || 'result'
}

export function mediaBaseName(res: MediaResult, limit = 80): string {
  const title = safeName(res.title || res.item_id || res.input_url || 'media', 60)
  const author = safeName(res.author || '', 36)
  if ((res.kind === 'audio' || res.kind === 'video') && res.author) {
    return safeName(`${title} - ${author}`, limit)
  }
  return safeName(title, limit)
}

export function kindLabel(kind?: string | null): string {
  if (kind === 'video') return '视频'
  if (kind === 'audio') return '音频'
  if (kind === 'note') return '图文笔记'
  return kind || '未知类型'
}

export function accessOf(res: MediaResult): AccessInfo | null {
  const raw = res.extra?.access
  if (!raw || typeof raw !== 'object') return null
  const value = raw as Partial<AccessInfo>
  if (value.mode !== 'full' && value.mode !== 'preview' && value.mode !== 'metadata_only') {
    return null
  }
  return {
    mode: value.mode,
    login_required: Boolean(value.login_required),
    membership_required: Boolean(value.membership_required),
    message: typeof value.message === 'string' ? value.message : null,
  }
}

export function accessLabel(access?: AccessInfo | null): string {
  if (!access) return ''
  if (access.mode === 'preview') return '试听片段'
  if (access.mode === 'metadata_only') return '仅元信息'
  return '完整可用'
}

export type TextSource = '' | 'desc' | 'subtitle' | 'lyric' | 'asr'

const TEXT_SOURCE_LABELS: Record<string, string> = {
  desc: '正文',
  subtitle: '字幕',
  lyric: '歌词',
  asr: '语音转写',
}

const LRC_TIME_RE = /\[\d{1,2}:\d{1,2}(?:[.:]\d{1,3})?\]/g
const LRC_META_RE = /^\[(?:ar|ti|al|by|offset|length|re|ve):.*\]$/i

export function lyricOf(res: MediaResult): string {
  const raw = res.extra?.lyric
  return typeof raw === 'string' ? raw.trim() : ''
}

export function lrcToText(lyric?: string | null): string {
  return (lyric || '')
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter((line) => line && !LRC_META_RE.test(line))
    .map((line) => line.replace(LRC_TIME_RE, '').trim())
    .filter(Boolean)
    .join('\n')
}

export function textSourceOf(res: MediaResult): TextSource {
  const raw = res.extra?.text_source
  if (typeof raw === 'string' && raw in TEXT_SOURCE_LABELS) return raw as TextSource
  if (!res.transcript && lyricOf(res)) return 'lyric'
  return ''
}

export function textSourceLabel(res: MediaResult): string {
  return TEXT_SOURCE_LABELS[textSourceOf(res)] || ''
}

/** 可用于总结的原文：口播文案/字幕 > 简介 > 歌词。 */
export function contentText(res: MediaResult): string {
  return ((res.transcript || '').trim()
    || (res.desc || '').trim()
    || lrcToText(lyricOf(res)))
}

export function streamLabel(codec?: string | null, w?: number | null, h?: number | null, quality?: string | null): string {
  const parts: string[] = []
  if (codec) parts.push(String(codec))
  if (w && h) parts.push(`${w}×${h}`)
  if (quality) parts.push(String(quality))
  return parts.join(' · ') || '未知规格'
}

export async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text)
    return true
  } catch {
    try {
      const el = document.createElement('textarea')
      el.value = text
      el.style.position = 'fixed'
      el.style.opacity = '0'
      document.body.appendChild(el)
      el.select()
      const ok = document.execCommand('copy')
      document.body.removeChild(el)
      return ok
    } catch {
      return false
    }
  }
}

export function downloadText(filename: string, text: string, mime = 'text/markdown;charset=utf-8'): void {
  const blob = new Blob([text], { type: mime })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export function toMarkdown(res: MediaResult): string {
  const lines: string[] = []
  lines.push(`# ${res.title || res.input_url}`)
  lines.push('')

  const meta: Array<[string, string]> = []
  if (res.platform_label || res.platform) meta.push(['平台', res.platform_label || res.platform])
  if (res.author) meta.push(['作者', res.author])
  if (res.kind) meta.push(['类型', kindLabel(res.kind)])
  if (res.duration) meta.push(['时长', fmtDuration(res.duration)])
  if (res.source) meta.push(['来源', res.source])
  if (meta.length) {
    lines.push('| 字段 | 值 |')
    lines.push('|---|---|')
    for (const [k, v] of meta) lines.push(`| ${k} | ${v} |`)
    lines.push('')
  }

  const stats = Object.entries(res.stats || {})
  if (stats.length) {
    lines.push(`**互动**：${stats.map(([k, v]) => `${k} ${v}`).join('、')}`)
    lines.push('')
  }

  const access = accessOf(res)
  if (access?.message) {
    lines.push(`**可访问性**：${access.message}`)
    lines.push('')
  }

  if (res.summary) {
    lines.push('## AI 总结')
    lines.push('')
    lines.push(res.summary)
    lines.push('')
  }
  if (res.transcript) {
    lines.push(`## 文案（${res.transcript.length} 字）`)
    lines.push('')
    lines.push(res.transcript)
  }
  if (res.desc && res.desc !== res.transcript) {
    lines.push('')
    lines.push('## 简介')
    lines.push('')
    lines.push(res.desc)
  }

  if (res.video_streams?.length) {
    lines.push('')
    lines.push('## 视频直链（有时效，勿缓存）')
    lines.push('')
    res.video_streams.forEach((s, i) => {
      const size = s.size ? ` / ${humanBytes(s.size)}` : ''
      lines.push(`${i + 1}. \`${streamLabel(s.codec, s.width, s.height, s.quality)}\`${size}`)
      lines.push(`   ${s.url}`)
    })
  }

  if (res.audio_url) {
    lines.push('')
    if (res.extra?.audio_from_video) {
      const label = access?.mode === 'preview' ? '试听片段' : '音频'
      lines.push(`## ${label}（从视频提取，下载时落盘）`)
      lines.push('')
      lines.push('音频在下载时由视频提取，只做流复制，不转码。')
    } else {
      lines.push(access?.mode === 'preview' ? '## 试听片段（有时效，勿缓存）' : '## 音频直链（有时效，勿缓存）')
      lines.push('')
      lines.push(res.audio_url)
    }
  }

  if (res.image_details?.length) {
    lines.push('')
    lines.push(`## 原图 ${res.image_details.length} 张`)
    lines.push('')
    res.image_details.forEach((it, i) => {
      const size = it.width && it.height ? `${it.width}×${it.height}` : '尺寸未知'
      lines.push(`${i + 1}. [${size}] ${it.url}`)
    })
  }

  lines.push('')
  lines.push('> 由 bagaoji 生成。直链有时效，请勿长期分发；商用请自行确认版权与平台规则。')
  return lines.join('\n')
}
