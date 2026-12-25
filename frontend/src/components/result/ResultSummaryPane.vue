<script setup lang="ts">
import AppIcon from '../AppIcon.vue'
import { session } from '../../stores/session'
import { useCopy } from '../../composables/useCopy'

defineProps<{
  summary: string
  summaryError: string
  summaryModel: string
  summaryBusy: boolean
  summaryOk: boolean
  summaryTitle: string
}>()

const emit = defineEmits<{ summarize: [] }>()
const copy = useCopy()
</script>

<template>
  <section class="pane">
    <div v-if="summaryBusy" class="notice">
      <AppIcon name="spark" :size="18" />
      <p>正在总结文案，首次调用可能需要十几秒…</p>
    </div>

    <template v-else>
      <div v-if="summary" class="pane-tools">
        <span class="muted">{{ summaryModel || 'AI 总结' }}</span>
        <div class="row">
          <button
            type="button"
            class="btn btn-sm btn-icon"
            title="复制总结"
            @click="copy(summary, '总结已复制')"
          >
            <AppIcon name="copy" :size="14" />
          </button>
          <button
            type="button"
            class="btn btn-sm"
            :disabled="!session.summary.enabled"
            @click="emit('summarize')"
          >
            <AppIcon name="refresh" :size="14" />
            重新总结
          </button>
        </div>
      </div>
      <pre v-if="summary" class="ai-summary-text">{{ summary }}</pre>

      <div v-else class="notice asr-panel">
        <AppIcon name="summary" :size="18" />
        <div class="grow">
          <p>用 AI 把这条内容的文案整理成要点总结，由你决定是否调用。</p>
          <p v-if="!session.summary.enabled" class="asr-reason">
            {{ session.summary.reason || 'AI 总结未启用' }}
          </p>
          <p v-else-if="summaryError" class="asr-error">{{ summaryError }}</p>
          <p v-else-if="!summaryOk" class="asr-reason">{{ summaryTitle }}</p>
          <div class="asr-actions">
            <button
              type="button"
              class="btn btn-sm btn-primary"
              :disabled="!session.summary.enabled || !summaryOk"
              :title="summaryTitle"
              @click="emit('summarize')"
            >
              <AppIcon name="summary" :size="14" />
              生成总结
            </button>
          </div>
          <p class="asr-hint">
            仅在点击时调用 {{ session.summary.model || 'deepseek-v4.1-flash' }}，不会自动消耗额度。
          </p>
        </div>
      </div>

      <p v-if="summary && summaryError" class="asr-error">{{ summaryError }}</p>
    </template>
  </section>
</template>
