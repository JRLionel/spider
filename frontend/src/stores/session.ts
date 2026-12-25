import { reactive } from 'vue'
import { api } from '../api/client'
import type {
  AdapterInfo,
  AsrInfo,
  Health,
  PlatformAuthInfo,
  PlatformAuthResponse,
  PlatformSessionRecord,
  SummaryInfo,
} from '../api/types'
import {
  loadPlatformSessions,
  persistPlatformRecord,
  platformRecords,
  removePlatformRecord,
} from '../storage/platformSessions'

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
  nativeBrowserLogin: true,
  embeddedBrowserLogin: false,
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
  session.nativeBrowserLogin = auth.native_browser_login !== false
  session.embeddedBrowserLogin = auth.embedded_browser_login === true
}

export async function refreshSession(): Promise<void> {
  if (session.refreshing) return
  session.refreshing = true
  try {
    const health = await api.health()
    const adapters = await api.adapters()
    await loadPlatformSessions()
    const auth = await api.platformAuth(platformRecords())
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
  await loadPlatformSessions()
  const auth = await api.platformAuth(platformRecords())
  applyAuth(auth)
}

export async function savePlatformCookie(
  platform: string,
  cookie: string,
  remember: boolean,
) {
  const result = await api.savePlatformCookie(platform, cookie, remember)
  await persistPlatformRecord(platform, result.record)
  await refreshAuth()
  return result
}

export async function verifyPlatform(platform: string) {
  const record = platformRecords()[platform]
  if (!record?.cookie) throw new Error('未找到该平台的登录态')
  const result = await api.verifyPlatform(platform, record)
  await persistPlatformRecord(platform, result.record)
  await refreshAuth()
  return result
}

export async function refreshAllPlatforms() {
  await loadPlatformSessions()
  const result = await api.refreshPlatformAuth(platformRecords())
  for (const [platform, record] of Object.entries(result.records || {})) {
    await persistPlatformRecord(platform, record)
  }
  applyAuth(result)
  return result
}

export async function logoutPlatform(platform: string) {
  const result = await api.logoutPlatform(platform)
  await removePlatformRecord(platform)
  await refreshAuth()
  return result
}

export async function adoptPlatformRecord(
  platform: string,
  record: PlatformSessionRecord | null | undefined,
): Promise<void> {
  if (!record?.cookie) {
    await refreshAuth()
    return
  }
  await persistPlatformRecord(platform, record)
  await refreshAuth()
}

export async function loadCookieMap(): Promise<Record<string, string>> {
  const records = await loadPlatformSessions()
  const out: Record<string, string> = {}
  for (const [name, record] of Object.entries(records)) {
    if (record.cookie && record.status !== 'expired') out[name] = record.cookie
  }
  return out
}

export async function loadNeteaseSession(): Promise<{ cookie: string; uid: string }> {
  const records = await loadPlatformSessions()
  const record = records.netease
  if (!record || !record.cookie || record.status === 'expired') {
    return { cookie: '', uid: '' }
  }
  return {
    cookie: record.cookie,
    uid: record.account?.id ? String(record.account.id) : '',
  }
}
