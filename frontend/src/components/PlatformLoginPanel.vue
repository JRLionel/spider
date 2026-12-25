<script setup lang="ts">
import { onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import QRCode from 'qrcode'
import AppIcon from './AppIcon.vue'
import PlatformLoginCard from './platform/PlatformLoginCard.vue'
import PlatformLoginModals from './platform/PlatformLoginModals.vue'
import PlatformBrowserWindow from './platform/PlatformBrowserWindow.vue'
import { api } from '../api/client'
import type { PlatformAuthInfo } from '../api/types'
import {
  adoptPlatformRecord,
  logoutPlatform,
  refreshAllPlatforms,
  savePlatformCookie,
  session,
  verifyPlatform,
} from '../stores/session'
import { toast } from '../stores/toast'

type QrState = 'loading' | 'waiting' | 'scanned' | 'confirmed' | 'expired' | 'error'
type BrowserState = 'opening' | 'waiting' | 'confirmed' | 'error' | 'cancelled'

const busy = reactive<Record<string, string>>({})
const refreshing = ref(false)

const cookieTarget = ref<PlatformAuthInfo | null>(null)
const cookieValue = ref('')
const cookieRemember = ref(true)
const savingCookie = ref(false)

const qrTarget = ref<PlatformAuthInfo | null>(null)
const qrDataUrl = ref('')
const qrState = ref<QrState>('loading')
const qrMessage = ref('')
const qrSessionId = ref('')
let qrTimer = 0
let qrGeneration = 0

const browserTarget = ref<PlatformAuthInfo | null>(null)
const browserState = ref<BrowserState>('opening')
const browserMessage = ref('')
const browserSessionId = ref('')
const embedded = ref<{ platform: PlatformAuthInfo; sessionId: string } | null>(null)
let browserTimer = 0
let browserGeneration = 0

function openCookieModal(platform: PlatformAuthInfo): void {
  cookieTarget.value = platform
  cookieValue.value = ''
  cookieRemember.value = true
}

function closeCookieModal(): void {
  if (savingCookie.value) return
  cookieTarget.value = null
  cookieValue.value = ''
}

async function submitCookie(): Promise<void> {
  const platform = cookieTarget.value
  if (!platform) return
  const value = cookieValue.value.trim()
  if (!value) {
    toast('请输入 Cookie', 'error')
    return
  }
  savingCookie.value = true
  try {
    const result = await savePlatformCookie(platform.name, value, cookieRemember.value)
    const row = result.platform
    toast(
      row.logged_in
        ? `${row.label} 登录成功`
        : row.status === 'expired'
          ? `${row.label} 登录态未通过验证`
          : `${row.label} 登录态已保存`,
      row.status === 'expired' ? 'error' : 'info',
    )
    cookieTarget.value = null
  } catch (e) {
    toast(e instanceof Error ? e.message : String(e), 'error')
  } finally {
    savingCookie.value = false
  }
}

function clearQrTimer(): void {
  if (qrTimer) {
    window.clearTimeout(qrTimer)
    qrTimer = 0
  }
}

function clearBrowserTimer(): void {
  if (browserTimer) {
    window.clearTimeout(browserTimer)
    browserTimer = 0
  }
}

function closeBrowserModal(cancelRemote = true): void {
  browserGeneration += 1
  clearBrowserTimer()
  const platform = browserTarget.value?.name
  const sessionId = browserSessionId.value
  if (
    cancelRemote &&
    platform &&
    sessionId &&
    browserState.value !== 'confirmed' &&
    browserState.value !== 'error' &&
    browserState.value !== 'cancelled'
  ) {
    void api.cancelBrowserLogin(platform, sessionId).catch(() => undefined)
  }
  browserTarget.value = null
  browserState.value = 'opening'
  browserMessage.value = ''
  browserSessionId.value = ''
  embedded.value = null
}

function closeQrModal(): void {
  qrGeneration += 1
  clearQrTimer()
  qrTarget.value = null
  qrDataUrl.value = ''
  qrSessionId.value = ''
  qrMessage.value = ''
}

async function startBrowser(platform = browserTarget.value): Promise<void> {
  if (!platform) return
  if (!session.nativeBrowserLogin && !session.embeddedBrowserLogin) {
    openCookieModal(platform)
    if (platform.login_url) window.open(platform.login_url, '_blank', 'noopener')
    return
  }
  const generation = ++browserGeneration
  clearBrowserTimer()
  browserTarget.value = platform
  browserSessionId.value = ''
  browserState.value = 'opening'
  browserMessage.value = session.nativeBrowserLogin
    ? '正在打开本机登录窗口…'
    : '正在打开内嵌登录窗口…'
  embedded.value = null
  try {
    const started = await api.startBrowserLogin(platform.name, true)
    if (generation !== browserGeneration) return
    browserSessionId.value = started.session_id
    browserMessage.value = started.message
    if (session.embeddedBrowserLogin && !session.nativeBrowserLogin) {
      embedded.value = { platform, sessionId: started.session_id }
      browserMessage.value = '请在内嵌窗口中完成登录'
    }
    scheduleBrowserPoll(generation)
  } catch (e) {
    if (generation !== browserGeneration) return
    browserState.value = 'error'
    browserMessage.value = e instanceof Error ? e.message : String(e)
  }
}

function scheduleBrowserPoll(generation: number): void {
  clearBrowserTimer()
  browserTimer = window.setTimeout(() => void pollBrowser(generation), 700)
}

async function pollBrowser(generation: number): Promise<void> {
  const platform = browserTarget.value
  const sessionId = browserSessionId.value
  if (!platform || !sessionId || generation !== browserGeneration) return
  try {
    const result = await api.pollBrowserLogin(platform.name, sessionId)
    if (generation !== browserGeneration) return
    browserState.value = result.status
    browserMessage.value = result.message
    if (result.status === 'confirmed') {
      await adoptPlatformRecord(platform.name, result.record)
      toast(`${platform.label} 登录成功`)
      if (embedded.value) {
        closeBrowserModal(false)
      } else {
        browserTimer = window.setTimeout(() => closeBrowserModal(false), 900)
      }
      return
    }
    if (embedded.value && (result.status === 'error' || result.status === 'cancelled')) {
      if (result.status === 'error') {
        toast(browserMessage.value || `${platform.label} 网页登录失败`, 'error')
      }
      closeBrowserModal(false)
      return
    }
    if (result.status === 'error' || result.status === 'cancelled') return
    scheduleBrowserPoll(generation)
  } catch (e) {
    if (generation !== browserGeneration) return
    browserState.value = 'error'
    browserMessage.value = e instanceof Error ? e.message : String(e)
  }
}

async function renderQr(url: string): Promise<void> {
  qrDataUrl.value = await QRCode.toDataURL(url, {
    width: 236,
    margin: 1,
    errorCorrectionLevel: 'M',
    color: { dark: '#1d1d1f', light: '#ffffff' },
  })
}

async function startQr(platform = qrTarget.value): Promise<void> {
  if (!platform) return
  const generation = ++qrGeneration
  clearQrTimer()
  qrTarget.value = platform
  qrDataUrl.value = ''
  qrSessionId.value = ''
  qrState.value = 'loading'
  qrMessage.value = '正在生成登录二维码…'
  try {
    const started = await api.startQrLogin(platform.name, true)
    if (generation !== qrGeneration) return
    qrSessionId.value = started.session_id
    qrMessage.value = started.message
    await renderQr(started.qr_url)
    qrState.value = 'waiting'
    scheduleQrPoll(generation)
  } catch (e) {
    if (generation !== qrGeneration) return
    qrState.value = 'error'
    qrMessage.value = e instanceof Error ? e.message : String(e)
  }
}

function scheduleQrPoll(generation: number): void {
  clearQrTimer()
  qrTimer = window.setTimeout(() => void pollQr(generation), 1800)
}

async function pollQr(generation: number): Promise<void> {
  const platform = qrTarget.value
  const sessionId = qrSessionId.value
  if (!platform || !sessionId || generation !== qrGeneration) return
  try {
    const result = await api.pollQrLogin(platform.name, sessionId)
    if (generation !== qrGeneration) return
    qrMessage.value = result.message
    if (result.status === 'confirmed') {
      qrState.value = 'confirmed'
      await adoptPlatformRecord(platform.name, result.record)
      toast(`${platform.label} 登录成功`)
      qrTimer = window.setTimeout(closeQrModal, 900)
      return
    }
    if (result.status === 'expired' || result.status === 'error') {
      qrState.value = result.status
      return
    }
    qrState.value = result.status
    scheduleQrPoll(generation)
  } catch (e) {
    if (generation !== qrGeneration) return
    qrState.value = 'error'
    qrMessage.value = e instanceof Error ? e.message : String(e)
  }
}

async function verifyOne(platform: PlatformAuthInfo): Promise<void> {
  busy[platform.name] = 'verify'
  try {
    const result = await verifyPlatform(platform.name)
    toast(
      result.platform.logged_in
        ? `${platform.label} 登录有效`
        : result.platform.message || `${platform.label} 登录状态需要更新`,
      result.platform.logged_in ? 'info' : 'error',
    )
  } catch (e) {
    toast(e instanceof Error ? e.message : String(e), 'error')
  } finally {
    busy[platform.name] = ''
  }
}

async function refreshAll(): Promise<void> {
  refreshing.value = true
  try {
    await refreshAllPlatforms()
    toast('登录状态已刷新')
  } catch (e) {
    toast(e instanceof Error ? e.message : String(e), 'error')
  } finally {
    refreshing.value = false
  }
}

async function logout(platform: PlatformAuthInfo): Promise<void> {
  if (!window.confirm(`退出 ${platform.label} 登录并删除浏览器中保存的会话？`)) return
  busy[platform.name] = 'logout'
  try {
    await logoutPlatform(platform.name)
    toast(`已退出 ${platform.label}`)
  } catch (e) {
    toast(e instanceof Error ? e.message : String(e), 'error')
  } finally {
    busy[platform.name] = ''
  }
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key !== 'Escape') return
  if (browserTarget.value) closeBrowserModal()
  else if (qrTarget.value) closeQrModal()
  else if (cookieTarget.value) closeCookieModal()
}

onMounted(() => document.addEventListener('keydown', onKeydown))
onBeforeUnmount(() => {
  document.removeEventListener('keydown', onKeydown)
  clearQrTimer()
  clearBrowserTimer()
  if (browserTarget.value && browserSessionId.value) {
    void api
      .cancelBrowserLogin(browserTarget.value.name, browserSessionId.value)
      .catch(() => undefined)
  }
})
</script>

<template>
  <section class="settings-group login-center">
    <div class="group-head">
      <div>
        <h2 class="group-title">平台账号</h2>
        <p class="group-desc">
          B站、网易云支持扫码登录；所有平台都支持在新标签页完成官方登录后导入 Cookie。
          「网页登录」会在 macOS 或装有 Edge / Chrome 的 Windows 上弹出本机窗口；
          部署在远程服务器时则在内嵌窗口中打开登录页（可点击/输入），均可在任意系统浏览器中使用。
        </p>
      </div>
      <div class="login-head-actions">
        <span class="login-count">
          {{ session.loggedInPlatforms }} 已登录 · {{ session.savedSessions }} 已保存
        </span>
        <button
          type="button"
          class="btn btn-sm"
          :disabled="refreshing"
          @click="refreshAll"
        >
          <AppIcon name="refresh" :size="14" />
          {{ refreshing ? '刷新中…' : '刷新状态' }}
        </button>
      </div>
    </div>

    <div class="group-card">
      <div class="login-rule">
        <AppIcon name="alert" :size="15" />
        <span>必须登录：网易云音乐直链</span>
        <i></i>
        <span>按场景登录：B站高画质</span>
        <i></i>
        <span>可选登录：小红书风控、抖音受限作品</span>
      </div>

      <PlatformLoginCard
        v-for="platform in session.platforms"
        :key="platform.name"
        :platform="platform"
        :busy="busy[platform.name] || ''"
        :native-browser-login="session.nativeBrowserLogin || session.embeddedBrowserLogin"
        @browser="startBrowser(platform)"
        @qr="startQr(platform)"
        @cookie="openCookieModal"
        @verify="verifyOne"
        @logout="logout"
      />
    </div>

    <p class="storage-note">
      登录会话仅保存在当前浏览器本地（IndexedDB），清空站点数据或更换浏览器后会丢失。
    </p>
  </section>

  <PlatformBrowserWindow
    v-if="embedded"
    :platform="embedded.platform.name"
    :session-id="embedded.sessionId"
    :title="`登录${embedded.platform.label}`"
    :message="browserMessage"
    @close="closeBrowserModal()"
  />

  <PlatformLoginModals
    :browser-target="embedded ? null : browserTarget"
    :browser-state="browserState"
    :browser-message="browserMessage"
    :qr-target="qrTarget"
    :qr-data-url="qrDataUrl"
    :qr-state="qrState"
    :qr-message="qrMessage"
    :cookie-target="cookieTarget"
    :cookie-value="cookieValue"
    :cookie-remember="cookieRemember"
    :saving-cookie="savingCookie"
    @close-browser="closeBrowserModal()"
    @retry-browser="startBrowser()"
    @close-qr="closeQrModal"
    @retry-qr="startQr()"
    @close-cookie="closeCookieModal"
    @update:cookie-value="cookieValue = $event"
    @update:cookie-remember="cookieRemember = $event"
    @submit-cookie="submitCookie"
  />
</template>

<style scoped>
.login-head-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-shrink: 0;
}

.login-count {
  color: var(--muted);
  font-size: 13px;
  white-space: nowrap;
}

.login-rule {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px 10px;
  padding: 12px 20px;
  border-bottom: 1px solid var(--line);
  background: var(--fill-tertiary);
  color: var(--muted);
  font-size: 13px;
  line-height: 1.5;
}

.login-rule svg {
  flex-shrink: 0;
  color: var(--signal);
}

.login-rule i {
  width: 3px;
  height: 3px;
  border-radius: 50%;
  background: var(--line-strong);
}

.storage-note {
  margin-top: 8px;
  padding: 0 4px;
  color: var(--faint);
  font-size: 12px;
  overflow-wrap: anywhere;
}

@media (max-width: 760px) {
  .login-head-actions {
    width: 100%;
    justify-content: space-between;
  }

  .login-rule {
    padding: 12px 16px;
  }

  .login-rule i {
    display: none;
  }
}
</style>
