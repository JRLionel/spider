<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import AppIcon from '../AppIcon.vue'
import { api } from '../../api/client'

const props = defineProps<{
  platform: string
  sessionId: string
  title: string
  message?: string
}>()
const emit = defineEmits<{ (e: 'close'): void }>()

const canvasRef = ref<HTMLCanvasElement | null>(null)
const connected = ref(false)
const loadFailed = ref(false)
const hasFrame = ref(false)
let source: EventSource | null = null
let moveAt = 0
let retryTimer = 0
let closed = false

function drawFrame(image: string): void {
  const canvas = canvasRef.value
  if (!canvas) return
  const img = new Image()
  img.onload = () => {
    const ctx = canvas.getContext('2d')
    if (!ctx) return
    ctx.drawImage(img, 0, 0, canvas.width, canvas.height)
    hasFrame.value = true
  }
  img.src = `data:image/jpeg;base64,${image}`
}

function openStream(): void {
  source?.close()
  const es = new EventSource(api.browserFramesUrl(props.platform, props.sessionId))
  source = es
  es.onopen = () => {
    connected.value = true
    loadFailed.value = false
  }
  es.onmessage = (ev) => {
    try {
      const frame = JSON.parse(ev.data) as { image?: string }
      if (frame.image) {
        connected.value = true
        loadFailed.value = false
        drawFrame(frame.image)
      }
    } catch {
      /* 忽略单帧解析失败 */
    }
  }
  es.addEventListener('end', () => {
    connected.value = false
    es.close()
  })
  es.onerror = () => {
    connected.value = false
    loadFailed.value = true
    if (closed) return
    window.clearTimeout(retryTimer)
    retryTimer = window.setTimeout(() => {
      if (!closed) openStream()
    }, 1500)
  }
}

function canvasPoint(e: MouseEvent): { x: number; y: number } {
  const canvas = canvasRef.value
  if (!canvas) return { x: 0, y: 0 }
  const rect = canvas.getBoundingClientRect()
  return {
    x: ((e.clientX - rect.left) / rect.width) * canvas.width,
    y: ((e.clientY - rect.top) / rect.height) * canvas.height,
  }
}

function send(event: Record<string, unknown>): void {
  void api.sendBrowserInput(props.platform, props.sessionId, event).catch(() => undefined)
}

function onClick(e: MouseEvent): void {
  canvasRef.value?.focus()
  const { x, y } = canvasPoint(e)
  send({ type: 'click', x, y })
}

function onMove(e: MouseEvent): void {
  const now = Date.now()
  if (now - moveAt < 90) return
  moveAt = now
  const { x, y } = canvasPoint(e)
  send({ type: 'move', x, y })
}

function onWheel(e: WheelEvent): void {
  const { x, y } = canvasPoint(e)
  send({ type: 'wheel', x, y, deltaY: e.deltaY })
}

function reloadPage(): void {
  send({ type: 'reload' })
}

const KEY_MAP: Record<
  string,
  { key: string; code: string; vk: number; text?: string }
> = {
  Enter: { key: 'Enter', code: 'Enter', vk: 13, text: '\r' },
  Backspace: { key: 'Backspace', code: 'Backspace', vk: 8 },
  Tab: { key: 'Tab', code: 'Tab', vk: 9 },
  Delete: { key: 'Delete', code: 'Delete', vk: 46 },
  ArrowLeft: { key: 'ArrowLeft', code: 'ArrowLeft', vk: 37 },
  ArrowUp: { key: 'ArrowUp', code: 'ArrowUp', vk: 38 },
  ArrowRight: { key: 'ArrowRight', code: 'ArrowRight', vk: 39 },
  ArrowDown: { key: 'ArrowDown', code: 'ArrowDown', vk: 40 },
  Home: { key: 'Home', code: 'Home', vk: 36 },
  End: { key: 'End', code: 'End', vk: 35 },
}

function onKeydown(e: KeyboardEvent): void {
  if (e.key === 'Escape') {
    e.preventDefault()
    e.stopPropagation()
    emit('close')
    return
  }
  if (e.isComposing) return
  if (e.ctrlKey || e.metaKey || e.altKey) return
  e.preventDefault()
  if (e.key.length === 1) {
    send({ type: 'text', text: e.key })
    return
  }
  const mapped = KEY_MAP[e.key]
  if (mapped) {
    send({
      type: 'key',
      key: mapped.key,
      code: mapped.code,
      windowsVirtualKeyCode: mapped.vk,
      text: mapped.text,
    })
  }
}

function onPaste(e: ClipboardEvent): void {
  const text = e.clipboardData?.getData('text') || ''
  if (!text) return
  e.preventDefault()
  send({ type: 'text', text })
}

onMounted(() => {
  openStream()
  window.setTimeout(() => canvasRef.value?.focus(), 120)
})

onBeforeUnmount(() => {
  closed = true
  window.clearTimeout(retryTimer)
  source?.close()
  source = null
})
</script>

<template>
  <div class="browser-modal" role="dialog" aria-modal="true" :aria-label="title">
    <div class="browser-card">
      <header class="browser-head">
        <div class="browser-head-copy">
          <span class="browser-eyebrow">网页登录</span>
          <div class="browser-title">{{ title }}</div>
        </div>
        <button type="button" class="icon-btn" aria-label="关闭" @click="emit('close')">
          <AppIcon name="x" :size="16" />
        </button>
      </header>

      <div class="browser-stage" @paste="onPaste">
        <div class="browser-screen">
          <canvas
            ref="canvasRef"
            class="browser-canvas"
            width="480"
            height="740"
            tabindex="0"
            @click="onClick"
            @mousemove="onMove"
            @wheel.prevent="onWheel"
            @keydown="onKeydown"
          />
          <div v-if="!hasFrame" class="browser-loading">
            <span class="browser-spinner" aria-hidden="true"></span>
            <span>
              {{ loadFailed ? '登录窗口连接中断，正在重试…' : '正在打开官方登录页…' }}
            </span>
          </div>
        </div>
      </div>

      <footer class="browser-foot">
        <span class="browser-tip">
          {{ message || '点击、滚轮、键盘输入与粘贴都会同步到登录窗口，登录成功后自动关闭。' }}
        </span>
        <div class="browser-actions">
          <button
            type="button"
            class="btn btn-sm btn-quiet"
            :disabled="!connected"
            @click="reloadPage"
          >
            <AppIcon name="refresh" :size="14" />
            刷新页面
          </button>
          <button type="button" class="btn btn-sm" @click="emit('close')">取消登录</button>
        </div>
      </footer>
    </div>
  </div>
</template>

<style scoped>
.browser-modal {
  position: fixed;
  inset: 0;
  z-index: 70;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
  background: rgba(15, 18, 24, 0.62);
  backdrop-filter: blur(6px);
}

.browser-card {
  width: min(520px, 100%);
  max-height: calc(100vh - 32px);
  display: flex;
  flex-direction: column;
  overflow: hidden;
  border: 1px solid var(--line);
  border-radius: 20px;
  background: var(--surface);
  box-shadow: 0 24px 70px rgba(0, 0, 0, 0.32);
}

.browser-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 14px 18px 12px;
}

.browser-head-copy {
  min-width: 0;
}

.browser-eyebrow {
  display: inline-block;
  margin-bottom: 3px;
  color: var(--accent-ink, #e5484d);
  font-size: 10px;
  font-weight: 650;
  letter-spacing: 0.1em;
  text-transform: uppercase;
}

.browser-title {
  font-size: 15px;
  font-weight: 650;
  color: var(--ink);
  line-height: 1.35;
}

.browser-stage {
  display: flex;
  justify-content: center;
  padding: 0 16px;
  background: linear-gradient(180deg, rgba(0, 0, 0, 0.02), rgba(0, 0, 0, 0.05));
  border-top: 1px solid var(--line);
}

.browser-screen {
  position: relative;
  width: min(100%, calc(min(66vh, 700px) * 480 / 740));
  aspect-ratio: 480 / 740;
  margin: 14px auto 16px;
  border-radius: 14px;
  overflow: hidden;
  background: #ffffff;
  box-shadow:
    0 0 0 1px rgba(0, 0, 0, 0.08),
    0 10px 26px rgba(0, 0, 0, 0.12);
}

.browser-canvas {
  display: block;
  width: 100%;
  height: 100%;
  background: #ffffff;
  outline: none;
  cursor: default;
  touch-action: manipulation;
}

.browser-loading {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 10px;
  padding: 20px;
  color: var(--muted);
  font-size: 12.5px;
  text-align: center;
  background: rgba(255, 255, 255, 0.9);
}

.browser-spinner {
  width: 22px;
  height: 22px;
  border: 2px solid rgba(0, 0, 0, 0.12);
  border-top-color: #e5484d;
  border-radius: 50%;
  animation: browser-spin 0.8s linear infinite;
}

@keyframes browser-spin {
  to {
    transform: rotate(360deg);
  }
}

.browser-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 16px 12px;
  border-top: 1px solid var(--line);
  background: var(--surface);
}

.browser-tip {
  flex: 1;
  min-width: 0;
  color: var(--faint);
  font-size: 11.5px;
  line-height: 1.5;
}

.browser-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}
</style>
