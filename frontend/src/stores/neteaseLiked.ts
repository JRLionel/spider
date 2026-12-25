import { reactive } from 'vue'
import { api, ApiError } from '../api/client'
import type { NeteaseLikedResponse, NeteaseLikedSong } from '../api/types'
import { loadNeteaseSession } from './session'

const FULL_LIMIT = 100000

export const neteaseLikedState = reactive({
  items: [] as NeteaseLikedSong[],
  account: null as NeteaseLikedResponse['account'] | null,
  playlist: null as NeteaseLikedResponse['playlist'] | null,
  likedTotal: 0,
  loading: false,
  loaded: false,
  error: '',
  needLogin: false,
  fetchedAt: 0,
})

let pending: Promise<void> | null = null
let loadedCookie = ''

function clearState(): void {
  neteaseLikedState.items = []
  neteaseLikedState.account = null
  neteaseLikedState.playlist = null
  neteaseLikedState.likedTotal = 0
  neteaseLikedState.loaded = false
  neteaseLikedState.error = ''
  neteaseLikedState.needLogin = false
  neteaseLikedState.fetchedAt = 0
  loadedCookie = ''
}

export async function loadNeteaseLiked(force = false): Promise<void> {
  if (pending) return pending
  if (neteaseLikedState.loaded && !force) return
  neteaseLikedState.loading = true
  neteaseLikedState.error = ''
  pending = (async () => {
    try {
      const { cookie } = await loadNeteaseSession()
      const res = await api.neteaseLiked({
        offset: 0,
        limit: FULL_LIMIT,
        cookie,
      })
      neteaseLikedState.items = res.items
      neteaseLikedState.account = res.account
      neteaseLikedState.playlist = res.playlist
      neteaseLikedState.likedTotal = res.liked_total
      neteaseLikedState.fetchedAt = res.fetched_at
      neteaseLikedState.loaded = true
      neteaseLikedState.needLogin = false
      loadedCookie = cookie || ''
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) {
        clearState()
        neteaseLikedState.needLogin = true
      } else {
        neteaseLikedState.error = e instanceof Error ? e.message : String(e)
      }
    } finally {
      neteaseLikedState.loading = false
      pending = null
    }
  })()
  return pending
}

/** 打开网站时预取一次；未登录或已加载则跳过。 */
export async function prefetchNeteaseLiked(): Promise<void> {
  if (neteaseLikedState.loading) return
  const { cookie } = await loadNeteaseSession()
  if (!cookie) return
  if (neteaseLikedState.loaded && loadedCookie === cookie) return
  await loadNeteaseLiked(true)
}

/** 进入「网易云喜欢」页时复用本次网站会话里已抓取的列表。 */
export async function ensureNeteaseLikedLoaded(): Promise<void> {
  if (neteaseLikedState.loading) return
  const { cookie } = await loadNeteaseSession()
  if (!cookie) {
    clearState()
    neteaseLikedState.needLogin = true
    return
  }
  if (neteaseLikedState.loaded && loadedCookie === cookie) return
  await loadNeteaseLiked(true)
}
