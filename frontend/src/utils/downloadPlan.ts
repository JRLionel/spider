/** 根据解析结果推导本机下载文件清单（与后端 downloader 的命名/筛选规则保持一致）。 */

import type { MediaResult } from '../api/types'
import type { OnlyMode } from '../stores/settings'
import { accessOf, mediaBaseName } from './format'

export interface PlannedMediaFile {
  key: string
  resultIndex: number
  resultTitle: string
  kind: 'video' | 'audio' | 'image'
  index: number
  total: number
  name: string
  url: string
  candidates: string[]
  referer: string
  extract?: 'audio'
  audioExt?: string
}

export interface DownloadPlan {
  files: PlannedMediaFile[]
  emptyResults: Array<{ resultIndex: number; title: string }>
}

const VIDEO_EXT = ['.mp4', '.m4v', '.mov', '.webm', '.mkv', '.flv']
const IMAGE_EXT = ['.jpg', '.jpeg', '.png', '.webp', '.heic', '.gif']

export function guessExt(url: string, fallback = '.mp4'): string {
  let path = ''
  try {
    path = new URL(url).pathname.toLowerCase()
  } catch {
    path = String(url || '').toLowerCase().split('?')[0]
  }
  for (const ext of VIDEO_EXT) {
    if (path.endsWith(ext)) return ext
  }
  for (const ext of IMAGE_EXT) {
    if (path.endsWith(ext)) return ext === '.jpeg' ? '.jpg' : ext
  }
  if (path.endsWith('.mp3')) return '.mp3'
  return fallback
}

export function buildDownloadPlan(
  results: MediaResult[],
  only: OnlyMode,
  allVideos: boolean,
): DownloadPlan {
  const files: PlannedMediaFile[] = []
  const emptyResults: Array<{ resultIndex: number; title: string }> = []
  const wantVideo = only === 'all' || only === 'video'
  const wantAudio = only === 'all' || only === 'audio'
  const wantImage = only === 'all' || only === 'image'

  results.forEach((res, offset) => {
    const resultIndex = offset + 1
    const resultTitle = res.title || res.input_url || '未命名媒体'
    const base = mediaBaseName(res) || 'media'
    const referer = res.input_url || ''
    const before = files.length
    const access = accessOf(res)
    const preview = access?.mode === 'preview'

    const allStreams = res.video_streams || []
    const streams = (allVideos ? allStreams : allStreams.slice(0, 1)).slice(0, 4)
    const audioFromVideo =
      wantAudio &&
      ((Boolean(res.audio_url) && Boolean(res.extra?.audio_from_video)) ||
        (only === 'audio' && !res.audio_url && streams.length > 0))
    const audios = wantAudio && res.audio_url && !audioFromVideo ? [res.audio_url] : []
    const images = wantImage ? res.image_details || [] : []

    if (wantVideo) {
      streams.forEach((stream, idx) => {
        const i = idx + 1
        const ext = guessExt(stream.url, '.mp4')
        const name = i === 1 ? `${base}${ext}` : `${base}_${i}${ext}`
        files.push({
          key: `${resultIndex}-video-${i}`,
          resultIndex,
          resultTitle,
          kind: 'video',
          index: i,
          total: streams.length,
          name,
          url: stream.url,
          candidates: [stream.url, ...(stream.backups || []).filter(Boolean)],
          referer,
        })
      })
    }

    if (audioFromVideo) {
      const rawExt = typeof res.extra?.audio_ext === 'string' ? res.extra.audio_ext : ''
      const ext = rawExt || '.m4a'
      const suffix = preview ? '试听片段' : '音频'
      const first = streams[0]
      const url = first?.url || res.audio_url || ''
      const candidates = first
        ? [first.url, ...(first.backups || []).filter(Boolean)]
        : res.audio_url
          ? [res.audio_url]
          : []
      files.push({
        key: `${resultIndex}-audio-1`,
        resultIndex,
        resultTitle,
        kind: 'audio',
        index: 1,
        total: 1,
        name: `${base}_${suffix}${ext}`,
        url,
        candidates,
        referer,
        extract: 'audio',
        audioExt: ext,
      })
    }

    audios.forEach((url, idx) => {
      const i = idx + 1
      const ext = guessExt(url, '.mp3')
      const suffix = preview ? '试听片段' : '音频'
      const name = i === 1 ? `${base}_${suffix}${ext}` : `${base}_${suffix}${i}${ext}`
      files.push({
        key: `${resultIndex}-audio-${i}`,
        resultIndex,
        resultTitle,
        kind: 'audio',
        index: i,
        total: audios.length,
        name,
        url,
        candidates: [url],
        referer,
      })
    })

    if (images.length) {
      const width = Math.max(2, String(images.length).length)
      images.forEach((item, idx) => {
        const i = idx + 1
        const ext = guessExt(item.url, '.jpg')
        const padded = String(i).padStart(width, '0')
        files.push({
          key: `${resultIndex}-image-${i}`,
          resultIndex,
          resultTitle,
          kind: 'image',
          index: i,
          total: images.length,
          name: `${base}_图${padded}${ext}`,
          url: item.url,
          candidates: [item.url],
          referer,
        })
      })
    }

    if (files.length === before) {
      emptyResults.push({ resultIndex, title: resultTitle })
    }
  })

  return { files, emptyResults }
}
