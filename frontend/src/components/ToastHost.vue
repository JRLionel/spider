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
  padding: 11px 16px;
  border: 1px solid rgba(255, 249, 242, 0.14);
  border-left: 3px solid var(--jade);
  border-radius: 12px;
  background: rgba(33, 28, 21, 0.8);
  -webkit-backdrop-filter: blur(16px) saturate(1.4);
  backdrop-filter: blur(16px) saturate(1.4);
  color: var(--paper);
  font-size: 13.5px;
  text-align: left;
  box-shadow: 0 18px 40px -20px rgba(0, 0, 0, 0.6);
  cursor: pointer;
}

.toast.is-error {
  border-left-color: #e0603f;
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
