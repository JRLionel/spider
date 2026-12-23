<script setup lang="ts">
import { onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import QRCode from 'qrcode'
import AppIcon from './AppIcon.vue'
import { api } from '../api/client'
import type { PlatformAuthInfo } from '../api/types'
import {
  logoutPlatform,
  refreshAllPlatforms,
  refreshAuth,
  savePlatformCookie,
  session,
  verifyPlatform,
} from '../stores/session'
import { toast } from '../stores/toast'
import { fmtDateTime } from '../utils/format'

type QrState = 'loading' | 'waiting' | 'scanned' | 'confirmed' | 'expired' | 'error'
type BrowserState = 'opening' | 'waiting' | 'confirmed' | 'error' | 'cancelled'

const marks: Record<string, { mark: string; color: string }> = {
  bilibili: { mark: 'B', color: '#2798cf' },
  douyin: { mark: '抖', color: '#168f8b' },
  xhs: { mark: '小', color: '#e34b58' },
  netease: { mark: '云', color: '#d84242' },
  soda: { mark: '汽', color: '#21a999' },
}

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
let browserTimer = 0
let browserGeneration = 0

function visualOf(platform: PlatformAuthInfo) {
  return marks[platform.name] || { mark: platform.label.slice(0, 1), color: '#61706a' }
}

function statusTone(platform: PlatformAuthInfo): string {
  if (platform.status === 'logged_in') return 'pill-jade'
  if (platform.status === 'saved') return 'pill-line'
  if (platform.status === 'expired' || platform.status === 'error') return 'pill-amber'
  return 'pill-ash'
}

function requirementTone(platform: PlatformAuthInfo): string {
  if (platform.requirement === 'required') return 'is-required'
  if (platform.requirement === 'conditional') return 'is-conditional'
  return 'is-optional'
}

function accountText(platform: PlatformAuthInfo): string {
  if (!platform.login_available) {
    return platform.stored_session ? '旧会话已停用' : '客户端专用登录'
  }
  if (platform.account?.name) {
    return platform.account.level
      ? `${platform.account.name} · Lv.${platform.account.level}`
      : platform.account.name
  }
  return platform.session_saved ? platform.cookie_masked : '未保存平台会话'
}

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
  const generation = ++browserGeneration
  clearBrowserTimer()
  browserTarget.value = platform
  browserSessionId.value = ''
  browserState.value = 'opening'
  browserMessage.value = '正在打开本机登录窗口…'
  try {
    const started = await api.startBrowserLogin(platform.name, true)
    if (generation !== browserGeneration) return
    browserSessionId.value = started.session_id
    browserMessage.value = started.message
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
      await refreshAuth()
      toast(`${platform.label} 登录成功`)
      browserTimer = window.setTimeout(() => closeBrowserModal(false), 900)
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
    color: { dark: '#15201c', light: '#f9fbf8' },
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
      await refreshAuth()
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
  if (!window.confirm(`退出 ${platform.label} 登录并删除本机保存的会话？`)) return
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
  <section class="card card-pad login-center">
    <div class="login-head">
      <div>
        <h2 class="card-title">平台账号</h2>
        <p class="card-desc">
          B站、抖音、小红书和网易云支持官方网页登录，B站另支持扫码。汽水 VIP 需客户端专用鉴权，当前尚未接入。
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

    <div class="login-rule">
      <AppIcon name="alert" :size="15" />
      <span>必须登录：网易云音乐直链</span>
      <i></i>
      <span>按场景登录：B站高画质</span>
      <i></i>
      <span>可选登录：小红书风控、抖音受限作品</span>
    </div>

    <div class="platform-login-grid">
      <article
        v-for="platform in session.platforms"
        :key="platform.name"
        class="platform-login-card"
        :style="{ '--channel': visualOf(platform).color }"
      >
        <header class="platform-card-head">
          <span class="platform-mark">{{ visualOf(platform).mark }}</span>
          <div class="platform-title">
            <strong>{{ platform.label }}</strong>
            <small>{{ platform.group }}</small>
          </div>
          <span class="requirement-badge" :class="requirementTone(platform)">
            {{ platform.requirement_label }}
          </span>
        </header>

        <p class="platform-benefit">{{ platform.benefit }}</p>

        <div class="platform-session">
          <span class="pill" :class="statusTone(platform)">{{ platform.status_label }}</span>
          <img
            v-if="platform.account?.avatar"
            class="session-avatar"
            :src="platform.account.avatar"
            alt=""
            referrerpolicy="no-referrer"
          />
          <span v-else-if="platform.account?.name" class="session-avatar is-text">
            {{ platform.account.name.slice(0, 1) }}
          </span>
          <span class="session-name ellipsis" :title="accountText(platform)">
            {{ accountText(platform) }}
          </span>
        </div>

        <p v-if="platform.message" class="session-message">{{ platform.message }}</p>
        <p v-else-if="platform.verified_at" class="session-time">
          验证于 {{ fmtDateTime(platform.verified_at) }}
        </p>
        <p v-else-if="!platform.login_available" class="session-time">
          {{ platform.stored_session ? '旧会话已停用，可退出并清理' : '当前仅使用公开分享页' }}
        </p>
        <p v-else class="session-time">
          {{ platform.session_saved ? '本机已保存登录会话' : '尚未保存登录会话' }}
        </p>

        <footer class="platform-actions">
          <button
            v-if="platform.login_modes.includes('browser')"
            type="button"
            class="btn btn-sm btn-primary"
            @click="startBrowser(platform)"
          >
            <AppIcon name="globe" :size="14" />
            网页登录
          </button>
          <button
            v-if="platform.login_modes.includes('qr')"
            type="button"
            class="btn btn-sm"
            :class="{ 'btn-primary': !platform.login_modes.includes('browser') }"
            @click="startQr(platform)"
          >
            <AppIcon name="scan" :size="14" />
            扫码登录
          </button>
          <button
            v-if="platform.login_modes.includes('cookie')"
            type="button"
            class="btn btn-sm"
            @click="openCookieModal(platform)"
          >
            <AppIcon name="link" :size="14" />
            {{ platform.login_modes.includes('browser') ? '手动导入' : '导入 Cookie' }}
          </button>
          <button
            v-if="platform.verify_supported && platform.session_saved"
            type="button"
            class="btn btn-sm"
            :disabled="busy[platform.name] === 'verify'"
            @click="verifyOne(platform)"
          >
            {{ busy[platform.name] === 'verify' ? '验证中…' : '验证状态' }}
          </button>
          <a
            v-if="platform.login_url && !platform.login_modes.includes('browser')"
            class="btn btn-sm btn-ghost"
            :href="platform.login_url"
            target="_blank"
            rel="noopener"
          >
            账号登录页
          </a>
          <button
            v-if="platform.stored_session"
            type="button"
            class="btn btn-sm btn-quiet logout-button"
            :disabled="busy[platform.name] === 'logout'"
            @click="logout(platform)"
          >
            退出
          </button>
          <span v-if="!platform.login_available" class="unsupported-note">
            仅支持平台公开分享页
          </span>
        </footer>
      </article>
    </div>

    <p class="storage-note">
      登录会话仅保存在本机：<span class="mono">{{ session.storagePath || '~/.bagaoji/sessions.json' }}</span>
    </p>
  </section>

  <Teleport to="body">
    <Transition name="fade">
      <div
        v-if="browserTarget"
        class="login-overlay"
        role="dialog"
        aria-modal="true"
        :aria-label="`${browserTarget.label} 网页登录`"
        @click.self="closeBrowserModal()"
      >
        <div class="login-modal browser-modal">
          <header class="modal-head">
            <div>
              <span class="modal-eyebrow">官方网页登录</span>
              <h3>{{ browserTarget.label }}</h3>
            </div>
            <button
              type="button"
              class="btn btn-icon"
              title="关闭并取消登录"
              @click="closeBrowserModal()"
            >
              <AppIcon name="x" :size="16" />
            </button>
          </header>

          <div class="browser-stage" :class="`is-${browserState}`">
            <span class="browser-emblem">
              <AppIcon :name="browserState === 'confirmed' ? 'check' : 'globe'" :size="32" />
            </span>
            <strong class="browser-state">
              {{
                browserState === 'opening'
                  ? '正在准备登录窗口'
                  : browserState === 'waiting'
                    ? '请在弹出的窗口完成登录'
                    : browserState === 'confirmed'
                      ? '登录成功'
                      : browserState === 'cancelled'
                        ? '登录已取消'
                        : '登录窗口未能完成'
              }}
            </strong>
            <p>{{ browserMessage }}</p>
            <div class="browser-status-line">
              <span :class="{ 'is-live': browserState === 'waiting' }"></span>
              {{
                browserState === 'waiting'
                  ? '正在等待账号会话'
                  : browserState === 'confirmed'
                    ? '登录会话已保存'
                    : browserState === 'opening'
                      ? '首次启动会准备本机组件'
                      : '登录会话未保存'
              }}
            </div>
            <div
              v-if="browserState === 'error' || browserState === 'cancelled'"
              class="browser-actions"
            >
              <button type="button" class="btn btn-sm" @click="closeBrowserModal()">关闭</button>
              <button type="button" class="btn btn-primary btn-sm" @click="startBrowser()">
                <AppIcon name="refresh" :size="14" />
                重新打开
              </button>
            </div>
          </div>
        </div>
      </div>
    </Transition>

    <Transition name="fade">
      <div
        v-if="qrTarget"
        class="login-overlay"
        role="dialog"
        aria-modal="true"
        :aria-label="`${qrTarget.label} 扫码登录`"
        @click.self="closeQrModal"
      >
        <div class="login-modal qr-modal">
          <header class="modal-head">
            <div>
              <span class="modal-eyebrow">扫码登录</span>
              <h3>{{ qrTarget.label }}</h3>
            </div>
            <button type="button" class="btn btn-icon" title="关闭" @click="closeQrModal">
              <AppIcon name="x" :size="16" />
            </button>
          </header>

          <div class="qr-stage">
            <div class="qr-frame" :class="`is-${qrState}`">
              <img v-if="qrDataUrl" :src="qrDataUrl" :alt="`${qrTarget.label} 登录二维码`" />
              <span v-else class="qr-loading">生成二维码…</span>
              <span v-if="qrState === 'expired' || qrState === 'error'" class="qr-mask">
                {{ qrState === 'expired' ? '二维码已过期' : '加载失败' }}
              </span>
            </div>
            <strong class="qr-state">
              {{
                qrState === 'waiting'
                  ? '请使用官方 App 扫码'
                  : qrState === 'scanned'
                    ? '已扫码，请在手机上确认'
                    : qrState === 'confirmed'
                      ? '登录成功'
                      : qrState === 'expired'
                        ? '二维码已过期'
                        : qrState === 'error'
                          ? '暂时无法获取二维码'
                          : '正在准备登录'
              }}
            </strong>
            <p>{{ qrMessage }}</p>
            <button
              v-if="qrState === 'expired' || qrState === 'error'"
              type="button"
              class="btn btn-primary btn-sm"
              @click="startQr()"
            >
              <AppIcon name="refresh" :size="14" />
              重新生成
            </button>
          </div>
        </div>
      </div>
    </Transition>

    <Transition name="fade">
      <div
        v-if="cookieTarget"
        class="login-overlay"
        role="dialog"
        aria-modal="true"
        :aria-label="`${cookieTarget.label} 导入 Cookie`"
        @click.self="closeCookieModal"
      >
        <div class="login-modal cookie-modal">
          <header class="modal-head">
            <div>
              <span class="modal-eyebrow">导入登录会话</span>
              <h3>{{ cookieTarget.label }}</h3>
            </div>
            <button type="button" class="btn btn-icon" title="关闭" @click="closeCookieModal">
              <AppIcon name="x" :size="16" />
            </button>
          </header>

          <ol class="cookie-steps">
            <li>
              先打开
              <a :href="cookieTarget.login_url" target="_blank" rel="noopener">账号登录页</a>
              并完成登录。
            </li>
            <li>从浏览器开发者工具的请求标头中复制该平台 Cookie。</li>
          </ol>

          <label class="field">
            <span class="field-label">Cookie</span>
            <textarea
              v-model="cookieValue"
              class="textarea mono"
              rows="5"
              autocomplete="off"
              spellcheck="false"
              placeholder="a=1; b=2; …"
            ></textarea>
          </label>

          <label class="checkbox remember-row">
            <input v-model="cookieRemember" type="checkbox" />
            记住登录状态，供服务重启后继续使用
          </label>

          <p class="private-note">Cookie 只会发送到本机服务，并保存在本地会话文件中。</p>

          <footer class="modal-actions">
            <button type="button" class="btn btn-ghost" :disabled="savingCookie" @click="closeCookieModal">
              取消
            </button>
            <button type="button" class="btn btn-primary" :disabled="savingCookie" @click="submitCookie">
              {{ savingCookie ? '保存并验证…' : '保存登录状态' }}
            </button>
          </footer>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.login-center {
  grid-column: 1 / -1;
}

.login-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 18px;
}

.card-desc {
  max-width: 720px;
  margin-top: 5px;
  color: var(--muted);
  font-size: 12.5px;
  line-height: 1.7;
}

.login-head-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-shrink: 0;
}

.login-count {
  color: var(--muted);
  font-family: var(--font-mono);
  font-size: 10.5px;
}

.login-rule {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 10px;
  margin-top: 16px;
  padding: 9px 12px;
  border: 1px solid var(--line);
  border-radius: var(--radius-m);
  background: var(--surface-2);
  color: var(--muted);
  font-size: 11.5px;
}

.login-rule svg {
  color: var(--signal);
}

.login-rule i {
  width: 3px;
  height: 3px;
  border-radius: 50%;
  background: var(--line-strong);
}

.platform-login-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
  margin-top: 15px;
}

.platform-login-card {
  display: flex;
  flex-direction: column;
  min-width: 0;
  padding: 15px;
  border: 1px solid var(--line);
  border-top: 3px solid var(--channel);
  border-radius: var(--radius-l);
  background: var(--surface-2);
}

.platform-card-head {
  display: flex;
  align-items: center;
  gap: 9px;
}

.platform-mark {
  display: grid;
  place-items: center;
  flex-shrink: 0;
  width: 30px;
  height: 30px;
  border-radius: 6px;
  background: var(--channel);
  color: #fff;
  font-family: var(--font-display);
  font-size: 15px;
  font-weight: 800;
}

.platform-title {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 0;
  line-height: 1.25;
}

.platform-title strong {
  font-size: 14px;
}

.platform-title small {
  color: var(--faint);
  font-size: 10px;
}

.requirement-badge {
  padding: 2px 7px;
  border-radius: 4px;
  font-family: var(--font-mono);
  font-size: 9.5px;
  white-space: nowrap;
}

.requirement-badge.is-required {
  background: var(--signal-soft);
  color: var(--signal-deep);
}

.requirement-badge.is-conditional {
  background: var(--amber-soft);
  color: var(--amber);
}

.requirement-badge.is-optional {
  background: var(--ash-soft);
  color: var(--ash);
}

.platform-benefit {
  min-height: 42px;
  margin-top: 10px;
  color: var(--ink-soft);
  font-size: 12px;
  line-height: 1.7;
}

.platform-session {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 11px;
  padding-top: 10px;
  border-top: 1px dashed var(--line);
}

.session-name {
  flex: 1;
  color: var(--ink-soft);
  font-size: 11.5px;
}

.session-avatar {
  width: 20px;
  height: 20px;
  flex-shrink: 0;
  border-radius: 50%;
  object-fit: cover;
  background: var(--paper-deep);
}

.session-avatar.is-text {
  display: grid;
  place-items: center;
  color: var(--ink-soft);
  font-size: 10px;
  font-weight: 700;
}

.session-message,
.session-time {
  min-height: 18px;
  margin-top: 5px;
  color: var(--faint);
  font-size: 10.5px;
  line-height: 1.55;
}

.session-message {
  color: var(--amber);
}

.platform-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: auto;
  padding-top: 12px;
}

.platform-actions .logout-button {
  margin-left: auto;
  color: var(--signal-deep);
}

.unsupported-note {
  color: var(--faint);
  font-size: 10.5px;
}

.storage-note {
  margin-top: 13px;
  color: var(--faint);
  font-size: 10.5px;
  overflow-wrap: anywhere;
}

.login-overlay {
  position: fixed;
  inset: 0;
  z-index: 90;
  display: grid;
  place-items: center;
  padding: 20px;
  background: rgba(11, 18, 15, 0.58);
}

.login-modal {
  width: min(440px, 100%);
  max-height: 90vh;
  max-height: 90dvh;
  overflow: auto;
  padding: 20px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-xl);
  background: var(--surface);
  box-shadow: var(--shadow-float);
}

.modal-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 14px;
}

.modal-eyebrow {
  color: var(--signal-deep);
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 600;
}

.modal-head h3 {
  margin-top: 3px;
  font-size: 20px;
}

.browser-stage {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 24px 10px 8px;
  text-align: center;
}

.browser-emblem {
  display: grid;
  place-items: center;
  width: 74px;
  height: 74px;
  border: 1px solid var(--line-strong);
  border-radius: 18px;
  background: var(--surface-2);
  color: var(--signal-deep);
}

.browser-stage.is-confirmed .browser-emblem {
  border-color: color-mix(in srgb, var(--jade) 38%, var(--line));
  background: var(--jade-soft);
  color: var(--jade);
}

.browser-stage.is-error .browser-emblem,
.browser-stage.is-cancelled .browser-emblem {
  color: var(--amber);
}

.browser-state {
  margin-top: 16px;
  font-size: 16px;
}

.browser-stage p {
  min-height: 20px;
  margin-top: 5px;
  color: var(--muted);
  font-size: 12px;
  line-height: 1.6;
}

.browser-status-line {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  margin-top: 12px;
  padding: 6px 10px;
  border: 1px solid var(--line);
  border-radius: 6px;
  background: var(--surface-2);
  color: var(--faint);
  font-family: var(--font-mono);
  font-size: 10px;
}

.browser-status-line > span {
  width: 6px;
  height: 6px;
  flex-shrink: 0;
  border-radius: 50%;
  background: var(--line-strong);
}

.browser-status-line > span.is-live {
  background: var(--jade);
  animation: browser-pulse 1.5s ease-in-out infinite;
}

.browser-actions {
  display: flex;
  gap: 8px;
  margin-top: 16px;
}

@keyframes browser-pulse {
  50% {
    opacity: 0.35;
  }
}

.qr-stage {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 20px 6px 6px;
  text-align: center;
}

.qr-frame {
  position: relative;
  display: grid;
  place-items: center;
  width: 244px;
  height: 244px;
  padding: 4px;
  overflow: hidden;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-l);
  background: var(--surface-2);
}

.qr-frame img {
  width: 100%;
  height: 100%;
}

.qr-loading {
  color: var(--faint);
  font-size: 12px;
}

.qr-mask {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
  background: rgba(249, 251, 248, 0.9);
  color: var(--signal-deep);
  font-size: 13px;
  font-weight: 700;
}

.qr-state {
  margin-top: 14px;
  font-size: 15px;
}

.qr-stage p {
  min-height: 20px;
  margin-top: 4px;
  color: var(--muted);
  font-size: 12px;
}

.qr-stage .btn {
  margin-top: 10px;
}

.cookie-steps {
  margin-top: 16px;
  padding-left: 20px;
  color: var(--muted);
  font-size: 12.5px;
  line-height: 1.8;
  list-style: decimal;
}

.cookie-steps a {
  color: var(--signal-deep);
  text-decoration: underline;
  text-underline-offset: 3px;
}

.cookie-modal .field {
  margin-top: 14px;
}

.remember-row {
  margin-top: 12px;
}

.private-note {
  margin-top: 8px;
  color: var(--faint);
  font-size: 11px;
}

.modal-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 18px;
}

@media (max-width: 760px) {
  .login-head {
    flex-direction: column;
  }

  .login-head-actions {
    width: 100%;
    justify-content: space-between;
  }

  .platform-login-grid {
    grid-template-columns: 1fr;
  }

  .login-rule i {
    display: none;
  }
}
</style>
