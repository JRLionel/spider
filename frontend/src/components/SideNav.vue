<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import AppIcon from './AppIcon.vue'
import { session } from '../stores/session'
import { taskState } from '../stores/tasks'

const route = useRoute()

const running = computed(
  () => taskState.items.filter((t) => t.status === 'running' || t.status === 'queued').length,
)

const items = [
  { to: '/', label: '工作台', icon: 'link' },
  { to: '/netease-liked', label: '网易云喜欢', icon: 'heart' },
  { to: '/history', label: '解析历史', icon: 'clock' },
  { to: '/tasks', label: '下载任务', icon: 'download' },
  { to: '/settings', label: '设置', icon: 'gear' },
]

const activeIndex = computed(() => {
  const found = items.findIndex((item) => item.to === route.path)
  return found < 0 ? 0 : found
})
</script>

<template>
  <aside class="side">
    <RouterLink to="/" class="brand">
      <span class="signal-mark" aria-hidden="true">
        <i></i><i></i><i></i><i></i>
      </span>
      <span class="brand-text">
        <strong>Thunder</strong>
        <small>视频 · 音乐 · 文案</small>
      </span>
    </RouterLink>

    <div class="nav-caption">工作区</div>
    <nav class="nav" aria-label="主导航">
      <RouterLink
        v-for="item in items"
        :key="item.to"
        :to="item.to"
        class="nav-link"
        :class="{ 'is-active': route.path === item.to }"
      >
        <AppIcon :name="item.icon" :size="17" />
        <span class="nav-label">{{ item.label }}</span>
        <span v-if="item.to === '/tasks' && running" class="nav-badge">{{ running }}</span>
      </RouterLink>
    </nav>

    <div class="side-foot">
      <div class="status" :class="{ 'is-ok': session.connected }">
        <span class="dot" aria-hidden="true"></span>
        <span>{{ session.connected ? '本地服务已连接' : '本地服务未连接' }}</span>
      </div>
      <div v-if="session.version" class="version mono">v{{ session.version }} · 127.0.0.1</div>
    </div>

    <span
      class="top-status"
      :class="{ 'is-ok': session.connected }"
      :title="session.connected ? '本地服务已连接' : '本地服务未连接'"
    >
      <span class="dot" aria-hidden="true"></span>
      {{ session.connected ? '在线' : '离线' }}
    </span>
  </aside>

  <nav class="tabbar" aria-label="主导航">
    <span class="tabbar-thumb" :style="{ '--i': activeIndex }" aria-hidden="true"></span>
    <RouterLink
      v-for="item in items"
      :key="item.to"
      :to="item.to"
      class="tab-item"
      :class="{ 'is-active': route.path === item.to }"
    >
      <span class="tab-ico">
        <AppIcon :name="item.icon" :size="20" />
        <span v-if="item.to === '/tasks' && running" class="tab-badge">{{ running }}</span>
      </span>
      <span class="tab-label">{{ item.label }}</span>
    </RouterLink>
  </nav>
</template>

<style scoped>
.side {
  position: sticky;
  top: 0;
  z-index: 20;
  display: flex;
  flex-direction: column;
  height: 100vh;
  height: 100dvh;
  padding: 20px 12px 16px;
  border-right: 1px solid var(--line);
  background: var(--nav-bg);
  -webkit-backdrop-filter: blur(var(--glass-blur)) saturate(var(--glass-saturate));
  backdrop-filter: blur(var(--glass-blur)) saturate(var(--glass-saturate));
  color: var(--nav-ink);
}

.brand {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 2px 8px 24px;
}

.signal-mark {
  display: flex;
  align-items: flex-end;
  justify-content: center;
  gap: 2.5px;
  width: 36px;
  height: 36px;
  padding: 8px 7px;
  border-radius: 10px;
  background: linear-gradient(180deg, #2f9bff 0%, #0071e3 100%);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.28),
    0 4px 12px -4px rgba(0, 113, 227, 0.55);
}

.signal-mark i {
  display: block;
  width: 2.5px;
  border-radius: 2px;
  background: #ffffff;
}

.signal-mark i:nth-child(1) {
  height: 8px;
}

.signal-mark i:nth-child(2) {
  height: 16px;
}

.signal-mark i:nth-child(3) {
  height: 11px;
}

.signal-mark i:nth-child(4) {
  height: 19px;
}

.brand-text {
  display: flex;
  flex-direction: column;
  line-height: 1.2;
}

.brand-text strong {
  font-family: var(--font-display);
  font-size: 17px;
  font-weight: 700;
  letter-spacing: -0.02em;
}

.brand-text small {
  margin-top: 2px;
  color: var(--muted);
  font-size: 11px;
  font-weight: 500;
  letter-spacing: 0.01em;
}

.nav-caption {
  padding: 0 12px 8px;
  color: var(--faint);
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.04em;
  text-transform: uppercase;
}

.nav {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.nav-link {
  display: flex;
  align-items: center;
  gap: 12px;
  height: 44px;
  padding: 0 12px;
  border-radius: 10px;
  color: var(--ink-soft);
  font-size: 15px;
  font-weight: 500;
  transition:
    background var(--dur-fast) var(--ease),
    color var(--dur-fast) var(--ease);
}

.nav-link:hover {
  background: var(--nav-surface);
  color: var(--ink);
}

.nav-link.is-active {
  background: var(--signal-soft);
  color: var(--signal);
  font-weight: 600;
}

.nav-label {
  flex: 1;
}

.nav-badge {
  display: grid;
  place-items: center;
  min-width: 20px;
  height: 20px;
  padding: 0 6px;
  border-radius: var(--radius-full);
  background: var(--apple-blue);
  color: #ffffff;
  font-family: var(--font-mono);
  font-size: 11px;
  font-weight: 600;
}

.side-foot {
  margin-top: auto;
  padding: 16px 12px 0;
  border-top: 1px solid var(--line);
}

.status {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--muted);
  font-size: 12px;
  white-space: nowrap;
}

.status span {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
}

.dot {
  width: 7px;
  height: 7px;
  flex-shrink: 0;
  border-radius: 50%;
  background: var(--ash);
}

.status.is-ok .dot,
.top-status.is-ok .dot {
  background: var(--apple-green);
  box-shadow: 0 0 0 3px var(--jade-soft);
}

.version {
  margin-top: 6px;
  overflow: hidden;
  color: var(--faint);
  font-size: 11px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.top-status {
  display: none;
  align-items: center;
  gap: 7px;
  color: var(--muted);
  font-size: 11px;
}

.tabbar {
  display: none;
}

@media (max-width: 960px) {
  .side {
    position: sticky;
    top: 0;
    flex-direction: row;
    align-items: center;
    justify-content: space-between;
    width: 100%;
    height: auto;
    padding: 10px 16px;
    border-right: 0;
    border-bottom: 1px solid var(--line);
  }

  .brand {
    padding: 0;
  }

  .signal-mark {
    width: 32px;
    height: 32px;
    padding: 7px;
    border-radius: 9px;
  }

  .brand-text strong {
    font-size: 16px;
  }

  .brand-text small,
  .nav-caption,
  .nav,
  .side-foot {
    display: none;
  }

  .top-status {
    display: inline-flex;
  }

  .tabbar {
    position: fixed;
    right: 0;
    bottom: 0;
    left: 0;
    z-index: 40;
    display: grid;
    grid-template-columns: repeat(5, minmax(0, 1fr));
    padding: 6px 6px calc(4px + var(--safe-bottom));
    border-top: 1px solid var(--line);
    background: var(--tab-bg);
    -webkit-backdrop-filter: blur(var(--glass-blur)) saturate(var(--glass-saturate));
    backdrop-filter: blur(var(--glass-blur)) saturate(var(--glass-saturate));
  }

  .tabbar-thumb {
    position: absolute;
    top: 6px;
    left: 6px;
    width: calc((100% - 12px) / 5);
    height: 34px;
    border-radius: 10px;
    background: var(--signal-soft);
    transform: translateX(calc(var(--i) * 100%));
    transition: transform 0.36s var(--ease-spring);
  }

  .tab-item {
    position: relative;
    z-index: 1;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 2px;
    padding-bottom: 2px;
    color: var(--muted);
    font-size: 10px;
    line-height: 1.25;
    transition: color 0.2s var(--ease);
  }

  .tab-ico {
    position: relative;
    display: grid;
    place-items: center;
    width: 44px;
    height: 34px;
  }

  .tab-item.is-active {
    color: var(--signal-deep);
    font-weight: 600;
  }

  .tab-badge {
    position: absolute;
    top: 2px;
    right: 2px;
    display: grid;
    place-items: center;
    min-width: 16px;
    height: 16px;
    padding: 0 4px;
    border-radius: 980px;
    background: var(--signal);
    color: #ffffff;
    font-family: var(--font-mono);
    font-size: 9.5px;
  }
}
</style>
