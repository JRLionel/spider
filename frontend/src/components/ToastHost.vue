<script setup lang="ts">
import { toastState, dismiss } from '../stores/toast'
</script>

<template>
  <Teleport to="body">
    <div class="toast-host" aria-live="polite">
      <TransitionGroup name="toast">
        <button
          v-for="item in toastState.items"
          :key="item.id"
          type="button"
          class="toast"
          :class="{ 'is-error': item.kind === 'error' }"
          @click="dismiss(item.id)"
        >
          {{ item.message }}
        </button>
      </TransitionGroup>
    </div>
  </Teleport>
</template>

<style scoped>
.toast-host {
  position: fixed;
  right: 22px;
  bottom: 22px;
  z-index: 90;
  display: flex;
  flex-direction: column;
  gap: 10px;
  pointer-events: none;
}

.toast {
  pointer-events: auto;
  max-width: 380px;
  padding: 12px 18px;
  border: 1px solid var(--glass-edge);
  border-left: 3px solid var(--apple-green);
  border-radius: var(--radius-md);
  background: var(--glass-bg-strong);
  -webkit-backdrop-filter: blur(var(--glass-blur)) saturate(var(--glass-saturate));
  backdrop-filter: blur(var(--glass-blur)) saturate(var(--glass-saturate));
  color: var(--ink);
  font-size: 14px;
  font-weight: 500;
  text-align: left;
  box-shadow: var(--shadow-float);
  cursor: pointer;
}

.toast.is-error {
  border-left-color: var(--apple-red);
}

.toast-enter-active {
  transition:
    opacity 0.2s var(--ease),
    transform 0.34s var(--ease-spring);
}

.toast-leave-active {
  transition: opacity 0.2s var(--ease), transform 0.2s var(--ease);
}

.toast-enter-from,
.toast-leave-to {
  opacity: 0;
  transform: translateY(10px) scale(0.96);
}

@media (max-width: 960px) {
  .toast-host {
    left: 16px;
    right: 16px;
    bottom: calc(var(--tabbar-h) + var(--safe-bottom) + 12px);
  }

  .toast {
    max-width: none;
  }
}
</style>
