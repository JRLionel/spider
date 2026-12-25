<script setup lang="ts">
import { computed, ref } from 'vue'
import type { MediaResult } from '../api/types'
import AppIcon from './AppIcon.vue'
import ResultMediaPane from './result/ResultMediaPane.vue'
import ResultSummaryPane from './result/ResultSummaryPane.vue'
import ResultTextPane from './result/ResultTextPane.vue'
import { useCopy } from '../composables/useCopy'
import { toast } from '../stores/toast'
import { session } from '../stores/session'
import { asrOf, isAsrBusy, startTranscribe } from '../stores/asr'
import {
  canSummarize,
  isSummaryBusy,
  startSummary,
  summaryOf,
} from '../stores/summary'
import {
  accessLabel,
  accessOf,
  downloadText,
  fmtDuration,
  kindLabel,
  safeName,
  textSourceLabel,
  toMarkdown,
} from '../utils/format'


const props = defineProps<{ result: MediaResult; index: number }>()
const emit = defineEmits<{ download: [MediaResult]; extractAudio: [MediaResult] }>()

type Tab = 'text' | 'media' | 'summary' | 'detail'

const copy = useCopy()
const streams = computed(() => props.result.video_streams || [])
const images = computed(() => props.result.image_details || [])
const audioUrl = computed(() => props.result.audio_url || '')
const transcript = computed(() => props.result.transcript || '')
const sourceLabel = computed(() => textSourceLabel(props.result))
const stats = computed(() => Object.entries(props.result.stats || {}))
const title = computed(() => props.result.title || '未命名作品')
const duration = computed(() => fmtDuration(props.result.duration))
const hasMedia = computed(
  () => streams.value.length + images.value.length + (audioUrl.value ? 1 : 0) > 0,
)
// 音乐来源只展示媒体，不提供文案、总结与详情
const isMusic = computed(() => props.result.kind === 'audio')
const access = computed(() => accessOf(props.result))
const accessText = computed(() => accessLabel(access.value))
const itemLink = computed(() => props.result.item_url || props.result.input_url)
const pretty = computed(() => JSON.stringify(props.result, null, 2))

const summaryEntry = computed(() => summaryOf(props.result))
const summaryBusy = computed(() => isSummaryBusy(props.result))
const summaryOk = computed(() => canSummarize(props.result))
const summaryTitle = computed(() => {
  if (!session.summary.enabled) return session.summary.reason || 'AI 总结未启用'
  if (summaryBusy.value) return '正在总结…'
  if (!summaryOk.value) {
    return props.result.kind === 'video' ? '请先提取视频文案再总结' : '这条内容没有可总结的文案'
  }
  return `用 ${session.summary.model || 'AI'} 总结这条文案`
})

async function onSummarize(): Promise<void> {
  tab.value = 'summary'
  const ok = await startSummary(props.result)
  if (!ok && summaryEntry.value.error) toast(summaryEntry.value.error, 'error')
}

const asr = computed(() => asrOf(props.result))
const asrBusy = computed(() => isAsrBusy(props.result))
const asrStage = computed(() => {
  switch (asr.value.stage) {
    case 'queued':
      return '排队中…'
    case 'preparing':
      return '正在提取音轨…'
    case 'transcribing':
      return '正在识别语音…'
    case 'done':
      return '识别完成'
    default:
      return ''
  }
})
const asrLabel = computed(() => {
  if (asrBusy.value) return asrStage.value || '转写中…'
  return asr.value.status === 'failed' ? '重新提取' : '提取视频文案'
})
const showAsrAction = computed(() => props.result.kind === 'video' && !transcript.value)
const canExtractAudio = computed(
  () => props.result.kind === 'video' && !audioUrl.value && streams.value.length > 0,
)

function onTranscribe(): void {
  void startTranscribe(props.result)
}

const initialTab: Tab = isMusic.value
  ? 'media'
  : transcript.value
    ? 'text'
    : hasMedia.value
      ? 'media'
      : 'detail'
const tab = ref<Tab>(initialTab)
const coverBroken = ref(false)

const tabs = computed(() => [
  { key: 'text' as Tab, label: '文案', count: transcript.value ? `${transcript.value.length} 字` : '' },
  {
    key: 'media' as Tab,
    label: '媒体',
    count: streams.value.length + images.value.length + (audioUrl.value ? 1 : 0)
      ? `${streams.value.length ? `${streams.value.length} 路视频` : ''}${
          streams.value.length && (images.value.length || audioUrl.value) ? ' · ' : ''
        }${audioUrl.value ? '音频' : ''}${
          audioUrl.value && images.value.length ? ' · ' : ''
        }${images.value.length ? `${images.value.length} 张图` : ''}`
      : '',
  },
  { key: 'summary' as Tab, label: '总结', count: summaryEntry.value.summary ? 'AI' : '' },
  { key: 'detail' as Tab, label: '详情', count: '' },
])

function exportMarkdown(): void {
  downloadText(`${safeName(title.value)}.md`, toMarkdown(props.result))
  toast('已导出 Markdown')
}
</script>

<template>
  <article class="result-card card rise" :class="{ 'is-failed': !result.ok }">
    <div v-if="!result.ok" class="failed">
      <span class="failed-mark">!</span>
      <div class="grow">
        <div class="failed-title">第 {{ index }} 条没有解析成功</div>
        <div class="failed-url mono ellipsis">{{ result.input_url }}</div>
        <p class="failed-error">{{ result.error || '未知错误' }}</p>
      </div>
    </div>

    <template v-else>
      <header class="result-head">
        <div class="cover">
          <img
            v-if="result.cover && !coverBroken"
            :src="result.cover"
            :alt="title"
            loading="lazy"
            referrerpolicy="no-referrer"
            @error="coverBroken = true"
          />
          <div v-else class="cover-fallback" aria-hidden="true">
            <span>{{ result.kind === 'video' ? '片' : result.kind === 'audio' ? '音' : '稿' }}</span>
          </div>
          <span class="cover-index mono">{{ String(index).padStart(2, '0') }}</span>
        </div>

        <div class="result-info">
          <div class="row wrap meta-pills">
            <span class="pill pill-seal">{{ result.platform_label || result.platform || '未知来源' }}</span>
            <span class="pill pill-line">{{ kindLabel(result.kind) }}</span>
            <span v-if="duration" class="pill pill-line num">{{ duration }}</span>
            <span
              v-if="access"
              class="pill"
              :class="access.mode === 'full' ? 'pill-jade' : access.mode === 'preview' ? 'pill-amber' : 'pill-ash'"
              :title="access.message || undefined"
            >
              {{ accessText }}
            </span>
            <span v-if="sourceLabel && transcript" class="pill pill-jade">{{ sourceLabel }}</span>
            <span v-if="result.author" class="author">@{{ result.author }}</span>
          </div>
          <h2 class="result-title">{{ title }}</h2>
          <div v-if="stats.length" class="stats">
            <span v-for="[key, value] in stats" :key="key" class="stat">
              <b class="num">{{ value }}</b> {{ key }}
            </span>
          </div>
        </div>

        <div class="head-actions">
          <button
            v-if="showAsrAction"
            type="button"
            class="btn btn-sm"
            :disabled="!session.asr.enabled || asrBusy"
            :title="session.asr.enabled ? '提取视频语音文案' : session.asr.reason"
            @click="onTranscribe"
          >
            <AppIcon name="spark" :size="15" />
            {{ asrBusy ? asrStage : '提取文案' }}
          </button>
          <button
            v-if="canExtractAudio"
            type="button"
            class="btn btn-sm"
            title="从视频中提取原始音轨（只做流复制，不转码）"
            @click="emit('extractAudio', result)"
          >
            <AppIcon name="music" :size="15" />
            提取音频
          </button>
          <button
            v-if="!isMusic"
            type="button"
            class="btn btn-sm"
            :disabled="!session.summary.enabled || summaryBusy || !summaryOk"
            :title="summaryTitle"
            @click="onSummarize"
          >
            <AppIcon name="summary" :size="15" />
            {{ summaryBusy ? '总结中…' : summaryEntry.summary ? '重新总结' : '总结' }}
          </button>
          <button
            type="button"
            class="btn btn-sm btn-primary"
            :disabled="!hasMedia"
            :title="hasMedia ? (access?.mode === 'preview' ? '下载公开试听片段' : '下载这条作品的媒体') : '这条作品没有可下载的媒体'"
            @click="emit('download', result)"
          >
            <AppIcon name="download" :size="15" />
            下载
          </button>
          <button
            type="button"
            class="btn btn-sm btn-icon"
            title="复制作品链接"
            @click="copy(itemLink, '作品链接已复制')"
          >
            <AppIcon name="link" :size="15" />
          </button>
          <button
            v-if="!isMusic"
            type="button"
            class="btn btn-sm btn-icon"
            title="导出 Markdown"
            @click="exportMarkdown"
          >
            <AppIcon name="clipboard" :size="15" />
          </button>
        </div>
      </header>

      <nav v-if="!isMusic" class="tabs" aria-label="结果视图">
        <button
          v-for="item in tabs"
          :key="item.key"
          type="button"
          class="tab"
          :class="{ 'is-active': tab === item.key }"
          @click="tab = item.key"
        >
          {{ item.label }}
          <span v-if="item.count" class="tab-count mono">{{ item.count }}</span>
        </button>
      </nav>

      <div class="tab-body" :class="{ 'is-music': isMusic }">
        <ResultMediaPane v-if="isMusic || tab === 'media'" :result="result" />

        <ResultTextPane
          v-else-if="tab === 'text'"
          :result="result"
          :transcript="transcript"
          :source-label="sourceLabel"
          :asr-status="asr.status"
          :asr-error="asr.error"
          :asr-busy="asrBusy"
          :asr-stage="asrStage"
          :asr-label="asrLabel"
          @transcribe="onTranscribe"
        />

        <ResultSummaryPane
          v-else-if="tab === 'summary'"
          :summary="summaryEntry.summary"
          :summary-error="summaryEntry.error"
          :summary-model="summaryEntry.model"
          :summary-busy="summaryBusy"
          :summary-ok="summaryOk"
          :summary-title="summaryTitle"
          @summarize="onSummarize"
        />

        <section v-else class="pane">
          <div class="pane-tools">
            <span class="muted">接口返回的原始结构，方便排错。</span>
            <button type="button" class="btn btn-sm" @click="copy(pretty, 'JSON 已复制')">
              <AppIcon name="copy" :size="14" />
              复制 JSON
            </button>
          </div>
          <pre class="json">{{ pretty }}</pre>
        </section>
      </div>
    </template>
  </article>
</template>

<style scoped>
.result-card {
  overflow: hidden;
}

.result-card + .result-card {
  margin-top: 18px;
}

.result-head {
  display: flex;
  gap: 20px;
  padding: 24px 28px 20px;
}

.cover {
  position: relative;
  flex-shrink: 0;
  width: 148px;
  height: 110px;
  overflow: hidden;
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  background: var(--paper-deep);
}

.cover img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.cover-fallback {
  display: grid;
  place-items: center;
  width: 100%;
  height: 100%;
  background: var(--paper-deep);
}

.cover-fallback span {
  font-family: var(--font-display);
  font-size: 36px;
  font-weight: 600;
  color: var(--faint);
}

.cover-index {
  position: absolute;
  right: 7px;
  bottom: 6px;
  padding: 1px 6px;
  border-radius: 6px;
  background: rgba(0, 0, 0, 0.55);
  -webkit-backdrop-filter: blur(8px);
  backdrop-filter: blur(8px);
  color: #ffffff;
  font-size: 10px;
  letter-spacing: 0;
}

.result-info {
  flex: 1;
  min-width: 0;
}

.meta-pills {
  gap: 7px;
}

.author {
  color: var(--muted);
  font-size: 12.5px;
}

.result-title {
  margin-top: 9px;
  font-size: 20px;
  font-weight: 600;
  letter-spacing: -0.015em;
  line-height: 1.35;
  overflow-wrap: anywhere;
}

.stats {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 16px;
  margin-top: 10px;
  color: var(--muted);
  font-size: 12px;
}

.stat b {
  margin-right: 3px;
  color: var(--ink-soft);
  font-weight: 600;
}

.head-actions {
  display: flex;
  align-items: flex-start;
  gap: 7px;
  flex-shrink: 0;
}

.tabs {
  display: inline-flex;
  gap: 2px;
  width: fit-content;
  margin: 0 28px;
  padding: 2px;
  border-radius: 10px;
  background: var(--fill-secondary);
}

.tab {
  position: relative;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 32px;
  padding: 0 14px;
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--muted);
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition:
    background var(--dur-fast) var(--ease),
    color var(--dur-fast) var(--ease),
    box-shadow var(--dur-fast) var(--ease);
}

.tab:hover {
  color: var(--ink);
}

.tab.is-active {
  background: var(--segment-active-bg);
  color: var(--ink);
  font-weight: 600;
  box-shadow: var(--shadow-card);
}

.tab-count {
  font-size: 11px;
  font-weight: 400;
  color: var(--faint);
}

.tab-body {
  padding: 20px 28px 28px;
}

.tab-body.is-music {
  border-top: 1px solid var(--line);
}

.is-failed {
  border-color: rgba(255, 59, 48, 0.25);
}

.failed {
  display: flex;
  gap: 14px;
  padding: 20px 26px;
}

.failed-mark {
  display: grid;
  place-items: center;
  flex-shrink: 0;
  width: 34px;
  height: 34px;
  border-radius: 50%;
  background: var(--danger-soft);
  color: var(--danger-deep);
  font-family: var(--font-display);
  font-size: 20px;
  font-weight: 600;
}

.failed-title {
  font-size: 15px;
  font-weight: 600;
}

.failed-url {
  margin-top: 2px;
  color: var(--faint);
  font-size: 11.5px;
}

.failed-error {
  margin-top: 8px;
  color: var(--danger-deep);
  font-size: 13px;
  line-height: 1.7;
  white-space: pre-wrap;
}

@media (max-width: 760px) {
  .result-head {
    flex-wrap: wrap;
    gap: 14px;
    padding: 16px 16px 12px;
  }

  .cover {
    width: 96px;
    height: 72px;
  }

  .head-actions {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(104px, 1fr));
    width: 100%;
    gap: 8px;
  }

  .head-actions .btn-icon {
    min-width: 0;
  }

  .tabs {
    display: flex;
    max-width: calc(100% - 32px);
    margin: 0 16px;
    overflow-x: auto;
    scrollbar-width: none;
  }

  .tabs::-webkit-scrollbar {
    display: none;
  }

  .tab {
    flex-shrink: 0;
    padding: 6px 12px;
    white-space: nowrap;
  }

  .tab-body {
    padding: 14px 16px 18px;
  }

  .result-title {
    font-size: 18px;
  }

  .failed {
    padding: 16px;
  }
}
</style>
