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
        <strong>文案捕手</strong>
        <small>CAPTURE DESK</small>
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
      <div v-if="session.version" class="version mono">v{{ session.version }} / 127.0.0.1</div>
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
  padding: 24px 16px 20px;
  border-right: 1px solid #293832;
  background: var(--nav-bg);
  color: var(--nav-ink);
}

.brand {
  display: flex;
  align-items: center;
  gap: 11px;
  padding: 2px 6px 24px;
}

.signal-mark {
  display: flex;
  align-items: flex-end;
  justify-content: center;
  gap: 3px;
  width: 40px;
  height: 40px;
  padding: 9px 8px;
  border-radius: 7px;
  background: var(--signal);
  box-shadow: 0 8px 20px -12px rgba(255, 90, 54, 0.9);
}

.signal-mark i {
  display: block;
  width: 3px;
  border-radius: 2px;
  background: #fff8f4;
}

.signal-mark i:nth-child(1) {
  height: 9px;
}

.signal-mark i:nth-child(2) {
  height: 18px;
}

.signal-mark i:nth-child(3) {
  height: 13px;
}

.signal-mark i:nth-child(4) {
  height: 21px;
}

.brand-text {
  display: flex;
  flex-direction: column;
  line-height: 1.2;
}

.brand-text strong {
  font-family: var(--font-display);
  font-size: 19px;
  font-weight: 800;
}

.brand-text small {
  margin-top: 3px;
  color: var(--signal);
  font-family: var(--font-mono);
  font-size: 9px;
  font-weight: 600;
}

.nav-caption {
  padding: 0 11px 8px;
  color: #74847d;
  font-family: var(--font-mono);
  font-size: 9.5px;
  font-weight: 600;
}

.nav {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.nav-link {
  position: relative;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 11px;
  border-radius: var(--radius-m);
  color: var(--nav-muted);
  font-size: 13.5px;
  font-weight: 500;
  transition: background 0.16s var(--ease), color 0.16s var(--ease);
}

.nav-link:hover {
  background: var(--nav-surface);
  color: var(--nav-ink);
}

.nav-link.is-active {
  background: var(--nav-ink);
  color: var(--nav-bg);
  font-weight: 700;
}

.nav-link.is-active::before {
  content: "";
  position: absolute;
  top: 8px;
  left: 0;
  width: 3px;
  height: calc(100% - 16px);
  border-radius: 0 2px 2px 0;
  background: var(--signal);
}

.nav-label {
  flex: 1;
}

.nav-badge {
  display: grid;
  place-items: center;
  min-width: 19px;
  height: 19px;
  padding: 0 5px;
  border-radius: 999px;
  background: var(--signal);
  color: #fff;
  font-family: var(--font-mono);
  font-size: 10px;
}

.side-foot {
  margin-top: auto;
  padding: 17px 8px 0;
  border-top: 1px solid #2d3c36;
}

.status {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--nav-muted);
  font-size: 11.5px;
}

.dot {
  width: 7px;
  height: 7px;
  flex-shrink: 0;
  border-radius: 50%;
  background: #697871;
}

.status.is-ok .dot,
.top-status.is-ok .dot {
  background: #39b79f;
  box-shadow: 0 0 0 3px rgba(57, 183, 159, 0.16);
}

.version {
  margin-top: 7px;
  color: #6f7f78;
  font-size: 9.5px;
}

.top-status {
  display: none;
  align-items: center;
  gap: 7px;
  color: var(--nav-muted);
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
  }

  .brand {
    padding: 0;
  }

  .signal-mark {
    width: 34px;
    height: 34px;
    padding: 7px;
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
    grid-template-columns: repeat(4, minmax(0, 1fr));
    padding: 6px 6px calc(4px + var(--safe-bottom));
    border-top: 1px solid var(--line-strong);
    background: var(--surface);
    box-shadow: 0 -12px 30px -24px rgba(21, 32, 28, 0.55);
  }

  .tabbar-thumb {
    position: absolute;
    top: 6px;
    left: 6px;
    width: calc((100% - 12px) / 4);
    height: 34px;
    border-radius: var(--radius-m);
    background: var(--signal-soft);
    box-shadow: inset 0 0 0 1px rgba(255, 90, 54, 0.2);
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
    font-weight: 700;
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
    border-radius: 999px;
    background: var(--signal);
    color: #fff;
    font-family: var(--font-mono);
    font-size: 9.5px;
  }
}
</style>
