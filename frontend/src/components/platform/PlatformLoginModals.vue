<script setup lang="ts">
import type { PlatformAuthInfo } from '../../api/types'
import AppIcon from '../AppIcon.vue'

type QrState = 'loading' | 'waiting' | 'scanned' | 'confirmed' | 'expired' | 'error'
type BrowserState = 'opening' | 'waiting' | 'confirmed' | 'error' | 'cancelled'

defineProps<{
  browserTarget: PlatformAuthInfo | null
  browserState: BrowserState
  browserMessage: string
  qrTarget: PlatformAuthInfo | null
  qrDataUrl: string
  qrState: QrState
  qrMessage: string
  cookieTarget: PlatformAuthInfo | null
  cookieValue: string
  cookieRemember: boolean
  savingCookie: boolean
}>()

const emit = defineEmits<{
  closeBrowser: []
  retryBrowser: []
  closeQr: []
  retryQr: []
  closeCookie: []
  'update:cookieValue': [string]
  'update:cookieRemember': [boolean]
  submitCookie: []
}>()
</script>

<template>
  <Teleport to="body">
    <Transition name="fade">
      <div
        v-if="browserTarget"
        class="login-overlay"
        role="dialog"
        aria-modal="true"
        :aria-label="`${browserTarget.label} 网页登录`"
        @click.self="emit('closeBrowser')"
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
              @click="emit('closeBrowser')"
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
              <button type="button" class="btn btn-sm" @click="emit('closeBrowser')">关闭</button>
              <button type="button" class="btn btn-primary btn-sm" @click="emit('retryBrowser')">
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
        @click.self="emit('closeQr')"
      >
        <div class="login-modal qr-modal">
          <header class="modal-head">
            <div>
              <span class="modal-eyebrow">扫码登录</span>
              <h3>{{ qrTarget.label }}</h3>
            </div>
            <button type="button" class="btn btn-icon" title="关闭" @click="emit('closeQr')">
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
              @click="emit('retryQr')"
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
        @click.self="emit('closeCookie')"
      >
        <div class="login-modal cookie-modal">
          <header class="modal-head">
            <div>
              <span class="modal-eyebrow">导入登录会话</span>
              <h3>{{ cookieTarget.label }}</h3>
            </div>
            <button type="button" class="btn btn-icon" title="关闭" @click="emit('closeCookie')">
              <AppIcon name="x" :size="16" />
            </button>
          </header>

          <ol class="cookie-steps">
            <li>
              先在新标签页打开
              <a :href="cookieTarget.login_url" target="_blank" rel="noopener">官方登录页</a>
              并完成登录。
            </li>
            <li>
              按 F12 打开开发者工具 → Application（应用）→ Storage → Cookies，选择该平台域名，
              复制登录相关 Cookie；或在 Network（网络）里复制请求标头的 Cookie。
            </li>
            <li>粘贴到下方并保存，登录态只保存在当前浏览器。</li>
          </ol>

          <label class="field">
            <span class="field-label">Cookie</span>
            <textarea
              :value="cookieValue"
              class="textarea mono"
              rows="5"
              autocomplete="off"
              spellcheck="false"
              placeholder="a=1; b=2; …"
              @input="emit('update:cookieValue', ($event.target as HTMLTextAreaElement).value)"
            ></textarea>
          </label>

          <label class="checkbox remember-row">
            <input
              :checked="cookieRemember"
              type="checkbox"
              @change="emit('update:cookieRemember', ($event.target as HTMLInputElement).checked)"
            />
            记住登录状态，供服务重启后继续使用
          </label>

          <p class="private-note">Cookie 只保存在当前浏览器本地，并在需要时随请求发送给后端服务。</p>

          <footer class="modal-actions">
            <button
              type="button"
              class="btn btn-ghost"
              :disabled="savingCookie"
              @click="emit('closeCookie')"
            >
              取消
            </button>
            <button
              type="button"
              class="btn btn-primary"
              :disabled="savingCookie"
              @click="emit('submitCookie')"
            >
              {{ savingCookie ? '保存并验证…' : '保存登录状态' }}
            </button>
          </footer>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.login-overlay {
  position: fixed;
  inset: 0;
  z-index: 90;
  display: grid;
  place-items: center;
  padding: 20px;
  background: rgba(0, 0, 0, 0.4);
  -webkit-backdrop-filter: blur(12px);
  backdrop-filter: blur(12px);
}

.login-modal {
  width: min(440px, 100%);
  max-height: 90vh;
  max-height: 90dvh;
  overflow: auto;
  padding: 20px;
  border: 1px solid var(--line);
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
  background: color-mix(in srgb, var(--bg-primary) 92%, transparent);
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
</style>
