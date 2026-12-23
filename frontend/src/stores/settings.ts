import { reactive, watch } from 'vue'

export type OnlyMode = 'all' | 'video' | 'image' | 'audio'
export type ImgMode = 'jpg' | 'raw' | 'webp'

export interface Settings {
  outDir: string
  imgMode: ImgMode
  only: OnlyMode
  workers: number
  timeout: number
  allVideos: boolean
}

const KEY = 'bagaoji.settings.v1'

const defaults: Settings = {
  outDir: '~/Desktop/扒稿',
  imgMode: 'jpg',
  only: 'all',
  workers: 4,
  timeout: 120,
  allVideos: false,
}

function load(): Partial<Settings> {
  try {
    const raw = localStorage.getItem(KEY)
    if (!raw) return {}
    const data = JSON.parse(raw)
    return data && typeof data === 'object' ? data : {}
  } catch {
    return {}
  }
}

export const settings = reactive<Settings>({ ...defaults, ...load() })

watch(
  settings,
  (value) => {
    try {
      localStorage.setItem(KEY, JSON.stringify(value))
    } catch {
      /* 隐私模式下可能不可写，忽略 */
    }
  },
  { deep: true },
)

export function resetSettings(): void {
  Object.assign(settings, defaults)
}
