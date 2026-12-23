import { reactive } from 'vue'
import { api } from '../api/client'
import type {
  AdapterInfo,
  AsrInfo,
  Health,
  PlatformAuthInfo,
  PlatformAuthResponse,
  SummaryInfo,
} from '../api/types'

export const session = reactive({
  checked: false,
  refreshing: false,
  connected: false,
  error: '',
  version: '',
  python: '',
  dist: '',
  frontendBuilt: false,
  adapters: [] as AdapterInfo[],
  userAdapterDir: '',
  platforms: [] as PlatformAuthInfo[],
  storagePath: '',
  savedSessions: 0,
  loggedInPlatforms: 0,
  asr: {
    enabled: false,
    model: '',
    ffmpeg: null,
    key_set: false,
    reason: '正在检查语音转写配置…',
  } as AsrInfo,
  summary: {
    enabled: false,
    model: '',
    key_set: false,
    reason: '正在检查 AI 总结配置…',
  } as SummaryInfo,
})

function applyHealth(health: Health): void {
  session.version = health.version
  session.python = health.python
  session.dist = health.dist
  session.frontendBuilt = health.frontend_built
  if (health.asr) session.asr = health.asr
  if (health.summary) session.summary = health.summary
}

function applyAuth(auth: PlatformAuthResponse): void {
  session.platforms = auth.platforms
  session.storagePath = auth.storage_path
  session.savedSessions = auth.summary.saved
  session.loggedInPlatforms = auth.summary.logged_in
}

export async function refreshSession(): Promise<void> {
  if (session.refreshing) return
  session.refreshing = true
  try {
    const health = await api.health()
    const adapters = await api.adapters()
    const auth = await api.platformAuth()
    applyHealth(health)
    session.adapters = adapters.adapters
    session.userAdapterDir = adapters.user_adapter_dir
    applyAuth(auth)
    session.connected = true
    session.error = ''
  } catch (e) {
    session.connected = false
    session.error = e instanceof Error ? e.message : String(e)
  } finally {
    session.checked = true
    session.refreshing = false
  }
}

export async function refreshAuth(): Promise<void> {
  const auth = await api.platformAuth()
  applyAuth(auth)
}

export async function savePlatformCookie(
  platform: string,
  cookie: string,
  remember: boolean,
) {
  const result = await api.savePlatformCookie(platform, cookie, remember)
  await refreshAuth()
  return result
}

export async function verifyPlatform(platform: string) {
  const result = await api.verifyPlatform(platform)
  await refreshAuth()
  return result
}

export async function refreshAllPlatforms() {
  const result = await api.refreshPlatformAuth()
  applyAuth(result)
  return result
}

export async function logoutPlatform(platform: string) {
  const result = await api.logoutPlatform(platform)
  await refreshAuth()
  return result
}
