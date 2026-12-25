<script setup lang="ts">
import type { PlatformAuthInfo } from '../../api/types'
import AppIcon from '../AppIcon.vue'
import { fmtDateTime } from '../../utils/format'
import {
  accountText,
  requirementTone,
  statusTone,
  visualOf,
} from '../../utils/platformAuth'

defineProps<{
  platform: PlatformAuthInfo
  busy: string
  nativeBrowserLogin: boolean
}>()

const emit = defineEmits<{
  browser: [PlatformAuthInfo]
  qr: [PlatformAuthInfo]
  cookie: [PlatformAuthInfo]
  verify: [PlatformAuthInfo]
  logout: [PlatformAuthInfo]
}>()
</script>

<template>
  <article class="platform-row" :style="{ '--channel': visualOf(platform).color }">
    <div class="platform-main">
      <span class="platform-mark">{{ visualOf(platform).mark }}</span>
      <div class="platform-title">
        <div class="title-line">
          <strong>{{ platform.label }}</strong>
          <span class="requirement-badge" :class="requirementTone(platform)">
            {{ platform.requirement_label }}
          </span>
        </div>
        <p class="platform-benefit">{{ platform.benefit }}</p>
      </div>
    </div>

    <div class="platform-status">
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
        {{ platform.session_saved ? '浏览器已保存登录会话' : '尚未保存登录会话' }}
      </p>
    </div>

    <footer class="platform-actions">
      <button
        v-if="platform.login_modes.includes('browser') && nativeBrowserLogin"
        type="button"
        class="btn btn-sm btn-primary"
        @click="emit('browser', platform)"
      >
        <AppIcon name="globe" :size="14" />
        网页登录
      </button>
      <button
        v-if="platform.login_modes.includes('qr')"
        type="button"
        class="btn btn-sm"
        :class="{
          'btn-primary':
            !platform.login_modes.includes('browser') || !nativeBrowserLogin,
        }"
        @click="emit('qr', platform)"
      >
        <AppIcon name="scan" :size="14" />
        扫码登录
      </button>
      <button
        v-if="platform.login_modes.includes('cookie')"
        type="button"
        class="btn btn-sm"
        :class="{
          'btn-primary':
            !platform.login_modes.includes('qr') &&
            (!platform.login_modes.includes('browser') || !nativeBrowserLogin),
        }"
        @click="emit('cookie', platform)"
      >
        <AppIcon name="link" :size="14" />
        {{ platform.login_modes.includes('browser') && nativeBrowserLogin ? '手动导入' : '导入 Cookie' }}
      </button>
      <button
        v-if="platform.verify_supported && platform.session_saved"
        type="button"
        class="btn btn-sm"
        :disabled="busy === 'verify'"
        @click="emit('verify', platform)"
      >
        {{ busy === 'verify' ? '验证中…' : '验证状态' }}
      </button>
      <a
        v-if="platform.login_url && (!nativeBrowserLogin || !platform.login_modes.includes('browser'))"
        class="btn btn-sm btn-ghost"
        :href="platform.login_url"
        target="_blank"
        rel="noopener"
      >
        打开登录页
      </a>
      <button
        v-if="platform.stored_session"
        type="button"
        class="btn btn-sm btn-quiet logout-button"
        :disabled="busy === 'logout'"
        @click="emit('logout', platform)"
      >
        退出
      </button>
      <span v-if="!platform.login_available" class="unsupported-note">
        仅支持平台公开分享页
      </span>
      <span
        v-else-if="platform.login_modes.includes('browser') && !nativeBrowserLogin"
        class="unsupported-note"
      >
        当前服务所在电脑无法打开网页登录窗口，请使用扫码或导入 Cookie
      </span>
    </footer>
  </article>
</template>

<style scoped>
.platform-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  grid-template-areas:
    "main status"
    "actions actions";
  align-items: center;
  gap: 12px 20px;
  padding: 16px 20px;
}

.platform-row + .platform-row {
  border-top: 1px solid var(--line);
}

.platform-main {
  grid-area: main;
  display: flex;
  align-items: flex-start;
  gap: 12px;
  min-width: 0;
}

.platform-mark {
  display: grid;
  place-items: center;
  flex-shrink: 0;
  width: 36px;
  height: 36px;
  border-radius: 10px;
  background: var(--channel);
  color: #ffffff;
  font-family: var(--font-display);
  font-size: 16px;
  font-weight: 700;
}

.platform-title {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}

.title-line {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  line-height: 1.25;
}

.title-line strong {
  font-size: 15px;
  font-weight: 600;
}

.requirement-badge {
  padding: 2px 8px;
  border-radius: var(--radius-full);
  font-size: 11px;
  font-weight: 500;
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
  color: var(--muted);
  font-size: 13px;
  line-height: 1.5;
}

.platform-status {
  grid-area: status;
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 4px;
  min-width: 0;
}

.platform-session {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  min-width: 0;
  max-width: 100%;
}

.session-name {
  flex: 1;
  min-width: 0;
  color: var(--ink-soft);
  font-size: 13px;
}

.session-avatar {
  width: 22px;
  height: 22px;
  flex-shrink: 0;
  border-radius: 50%;
  object-fit: cover;
  background: var(--paper-deep);
}

.session-avatar.is-text {
  display: grid;
  place-items: center;
  color: var(--ink-soft);
  font-size: 11px;
  font-weight: 600;
}

.session-message,
.session-time {
  margin: 0;
  color: var(--faint);
  font-size: 12px;
  line-height: 1.45;
  text-align: right;
}

.session-message {
  color: var(--amber);
}

.platform-actions {
  grid-area: actions;
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  padding-left: 48px;
}

.platform-actions .logout-button {
  color: var(--danger-deep);
}

.platform-actions .logout-button:hover {
  background: var(--danger-soft);
  color: var(--danger-deep);
}

.unsupported-note {
  color: var(--faint);
  font-size: 12px;
}

@media (max-width: 680px) {
  .platform-row {
    grid-template-columns: minmax(0, 1fr);
    grid-template-areas:
      "main"
      "status"
      "actions";
    gap: 10px;
    padding: 14px 16px;
  }

  .platform-status {
    align-items: flex-start;
    padding-left: 48px;
  }

  .platform-session {
    justify-content: flex-start;
  }

  .session-message,
  .session-time {
    text-align: left;
  }

  .platform-actions {
    padding-left: 0;
  }
}
</style>
