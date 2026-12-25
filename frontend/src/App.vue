<script setup lang="ts">
import { onBeforeUnmount, onMounted } from 'vue'
import SideNav from './components/SideNav.vue'
import ToastHost from './components/ToastHost.vue'
import DownloadDialog from './components/DownloadDialog.vue'
import { session, refreshSession } from './stores/session'
import { prefetchNeteaseLiked } from './stores/neteaseLiked'

let timer = 0

onMounted(() => {
  void refreshSession().then(() => prefetchNeteaseLiked())
  timer = window.setInterval(() => void refreshSession(), 30000)
})

onBeforeUnmount(() => {
  window.clearInterval(timer)
})
</script>

<template>
  <div class="app-shell">
    <SideNav />
    <main class="app-main">
      <div v-if="session.checked && !session.connected" class="offline">
        <strong>本地服务未连接</strong>
        <span>{{ session.error || '请在终端运行 python3 -m bagaoji.server' }}</span>
        <button class="btn btn-sm" type="button" @click="refreshSession">重试</button>
      </div>
      <RouterView v-slot="{ Component }">
        <Transition name="page" mode="out-in">
          <component :is="Component" />
        </Transition>
      </RouterView>
    </main>
    <DownloadDialog />
    <ToastHost />
  </div>
</template>

<style scoped>
.offline {
  display: flex;
  align-items: center;
  gap: 12px;
  margin: 20px 48px 0;
  padding: 10px 16px;
  border: 1px solid transparent;
  border-radius: var(--radius-md);
  background: var(--danger-soft);
  color: var(--danger-deep);
  font-size: 14px;
}

.offline strong {
  font-weight: 600;
}

.offline span {
  flex: 1;
  min-width: 0;
}

@media (max-width: 960px) {
  .offline {
    margin: 12px 16px 0;
    flex-wrap: wrap;
  }
}
</style>
