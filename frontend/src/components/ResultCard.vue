<script setup lang="ts">
import { computed, ref } from 'vue'
import type { MediaResult } from '../api/types'
import AppIcon from './AppIcon.vue'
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
  copyText,
  downloadText,
  fmtDuration,
  humanBytes,
  kindLabel,
  safeName,
  streamLabel,
  toMarkdown,
} from '../utils/format'

const props = defineProps<{ result: MediaResult; index: number }>()
const emit = defineEmits<{ download: [MediaResult] }>()

type Tab = 'text' | 'media' | 'summary' | 'detail'

const streams = computed(() => props.result.video_streams || [])
const images = computed(() => props.result.image_details || [])
const audioUrl = computed(() => props.result.audio_url || '')
const audioError = ref(false)
const transcript = computed(() => props.result.transcript || '')
const stats = computed(() => Object.entries(props.result.stats || {}))
const title = computed(() => props.result.title || '未命名作品')
const duration = computed(() => fmtDuration(props.result.duration))
const hasMedia = computed(
  () => streams.value.length + images.value.length + (audioUrl.value ? 1 : 0) > 0,
)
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

function onTranscribe(): void {
  void startTranscribe(props.result)
}

const initialTab: Tab = transcript.value
  ? 'text'
  : hasMedia.value
    ? 'media'
    : 'detail'
const tab = ref<Tab>(initialTab)
const coverBroken = ref(false)
const brokenImages = ref<Record<number, boolean>>({})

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

async function copy(value: string, message = '已复制'): Promise<void> {
  const ok = await copyText(value)
  toast(ok ? message : '复制失败，请手动选择文本', ok ? 'info' : 'error')
}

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
            type="button"
            class="btn btn-sm btn-icon"
            title="导出 Markdown"
            @click="exportMarkdown"
          >
            <AppIcon name="clipboard" :size="15" />
          </button>
        </div>
      </header>

      <nav class="tabs" aria-label="结果视图">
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

      <div class="tab-body">
        <section v-if="tab === 'text'" class="pane">
          <template v-if="transcript">
            <div class="pane-tools">
              <span class="muted num">{{ transcript.length }} 字</span>
              <button type="button" class="btn btn-sm" @click="copy(transcript, '文案已复制')">
                <AppIcon name="copy" :size="14" />
                复制文案
              </button>
            </div>
            <pre class="transcript">{{ transcript }}</pre>
          </template>
          <div v-else-if="result.kind === 'video'" class="notice asr-panel">
            <AppIcon name="play" :size="18" />
            <div class="grow">
              <p>这是一条视频笔记，可以把视频里的口播内容转成文字。</p>
              <p v-if="!session.asr.enabled" class="asr-reason">
                {{ session.asr.reason || '语音转写未启用' }}
              </p>
              <div class="asr-actions">
                <button
                  type="button"
                  class="btn btn-sm btn-primary"
                  :disabled="!session.asr.enabled || asrBusy"
                  :title="session.asr.enabled ? '视频会先转成 MP3，再走语音识别' : session.asr.reason"
                  @click="onTranscribe"
                >
                  <AppIcon name="spark" :size="14" />
                  {{ asrLabel }}
                </button>
                <span v-if="asrBusy" class="asr-stage muted">{{ asrStage }}</span>
              </div>
              <p v-if="asr.status === 'failed'" class="asr-error">{{ asr.error }}</p>
              <p class="asr-hint">视频先提取音轨转成 MP3，再走语音识别；单次支持 5 分钟以内的视频。</p>
            </div>
          </div>
          <div v-else class="notice">
            <AppIcon name="clipboard" :size="18" />
            <p>这条笔记没有正文文本，可以看看其他页签里有没有媒体。</p>
          </div>
          <template v-if="result.desc && result.desc !== result.transcript">
            <div class="desc-label">简介</div>
            <p class="desc">{{ result.desc }}</p>
          </template>
        </section>

        <section v-else-if="tab === 'media'" class="pane">
          <div v-if="audioUrl" class="media-block">
            <div class="media-title">
              音频
              <span class="pill" :class="access?.mode === 'preview' ? 'pill-amber' : 'pill-jade'">
                {{ access?.mode === 'preview' ? '试听片段' : '公开音频' }}
              </span>
              <span v-if="duration" class="media-hint">时长 {{ duration }}</span>
            </div>
            <div class="audio-card">
              <audio
                :src="audioUrl"
                controls
                controlslist="nodownload"
                disablepictureinpicture
                preload="metadata"
                @error="audioError = true"
              ></audio>
              <p v-if="audioError" class="audio-error">
                播放器无法读取音频，可点击“打开”播放或重新解析获取新直链。
              </p>
              <p v-if="access?.message" class="audio-note">{{ access.message }}</p>
              <div class="stream-actions audio-actions">
                <button
                  type="button"
                  class="btn btn-sm"
                  @click="copy(audioUrl, '音频直链已复制')"
                >
                  <AppIcon name="copy" :size="14" />
                  复制直链
                </button>
                <a class="btn btn-sm" :href="audioUrl" target="_blank" rel="noopener">打开</a>
              </div>
            </div>
          </div>

          <div v-if="streams.length" class="media-block">
            <div class="media-title">
              视频直链
              <span class="pill pill-line">{{ streams.length }} 路</span>
              <span class="media-hint">直链有时效，建议直接下载</span>
            </div>
            <div v-for="(s, i) in streams" :key="i" class="stream-row">
              <span class="stream-index mono">{{ i + 1 }}</span>
              <div class="grow">
                <div class="stream-label">{{ streamLabel(s.codec, s.width, s.height, s.quality) }}</div>
                <div class="stream-meta mono">
                  {{ humanBytes(s.size) }}
                  <template v-if="s.duration"> · {{ fmtDuration(s.duration) }}</template>
                </div>
              </div>
              <div class="stream-actions">
                <button
                  type="button"
                  class="btn btn-sm btn-icon"
                  title="复制直链"
                  @click="copy(s.url, '视频直链已复制')"
                >
                  <AppIcon name="copy" :size="14" />
                </button>
                <a class="btn btn-sm" :href="s.url" target="_blank" rel="noopener">打开</a>
              </div>
            </div>
          </div>

          <div v-if="images.length" class="media-block">
            <div class="media-title">
              原图
              <span class="pill pill-line">{{ images.length }} 张</span>
              <span class="media-hint">点击图片预览原图</span>
            </div>
            <div class="image-grid">
              <figure v-for="(it, i) in images" :key="i" class="image-cell">
                <a class="image-frame" :href="it.url" target="_blank" rel="noopener">
                  <img
                    v-if="!brokenImages[i]"
                    :src="it.url"
                    :alt="`第 ${i + 1} 张原图`"
                    loading="lazy"
                    referrerpolicy="no-referrer"
                    @error="brokenImages[i] = true"
                  />
                  <span v-else class="image-broken">
                    <AppIcon name="image" :size="20" />
                    预览不可用
                  </span>
                  <span class="image-index mono">{{ i + 1 }}</span>
                </a>
                <figcaption class="image-meta">
                  <span class="mono faint">
                    {{ it.width && it.height ? `${it.width}×${it.height}` : '尺寸未知' }}
                  </span>
                  <button type="button" class="btn btn-quiet btn-sm" @click="copy(it.url, '图片直链已复制')">
                    复制链接
                  </button>
                </figcaption>
              </figure>
            </div>
          </div>

          <div v-if="!hasMedia" class="notice">
            <AppIcon name="image" :size="18" />
            <p>{{ access?.message || '这条作品没有解析到可下载媒体。' }}</p>
          </div>
        </section>

        <section v-else-if="tab === 'summary'" class="pane">
          <div v-if="summaryBusy" class="notice">
            <AppIcon name="spark" :size="18" />
            <p>正在总结文案，首次调用可能需要十几秒…</p>
          </div>

          <template v-else>
            <div v-if="summaryEntry.summary" class="pane-tools">
              <span class="muted">{{ summaryEntry.model || 'AI 总结' }}</span>
              <div class="row">
                <button
                  type="button"
                  class="btn btn-sm btn-icon"
                  title="复制总结"
                  @click="copy(summaryEntry.summary, '总结已复制')"
                >
                  <AppIcon name="copy" :size="14" />
                </button>
                <button
                  type="button"
                  class="btn btn-sm"
                  :disabled="!session.summary.enabled"
                  @click="onSummarize"
                >
                  <AppIcon name="refresh" :size="14" />
                  重新总结
                </button>
              </div>
            </div>
            <pre v-if="summaryEntry.summary" class="summary-text">{{ summaryEntry.summary }}</pre>

            <div v-else class="notice asr-panel">
              <AppIcon name="summary" :size="18" />
              <div class="grow">
                <p>用 AI 把这条内容的文案整理成要点总结，由你决定是否调用。</p>
                <p v-if="!session.summary.enabled" class="asr-reason">
                  {{ session.summary.reason || 'AI 总结未启用' }}
                </p>
                <p v-else-if="summaryEntry.error" class="asr-error">{{ summaryEntry.error }}</p>
                <p v-else-if="!summaryOk" class="asr-reason">{{ summaryTitle }}</p>
                <div class="asr-actions">
                  <button
                    type="button"
                    class="btn btn-sm btn-primary"
                    :disabled="!session.summary.enabled || !summaryOk"
                    :title="summaryTitle"
                    @click="onSummarize"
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

            <p v-if="summaryEntry.summary && summaryEntry.error" class="asr-error">
              {{ summaryEntry.error }}
            </p>
          </template>
        </section>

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
  padding: 22px 24px 18px;
}

.cover {
  position: relative;
  flex-shrink: 0;
  width: 148px;
  height: 110px;
  overflow: hidden;
  border: 1px solid var(--line);
  border-radius: var(--radius-m);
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
  font-size: 40px;
  color: var(--signal-deep);
}

.cover-index {
  position: absolute;
  right: 7px;
  bottom: 5px;
  padding: 0 5px;
  border-radius: 4px;
  background: rgba(33, 28, 21, 0.55);
  color: #fff9f2;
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
  font-size: 21px;
  line-height: 1.4;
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
  display: flex;
  gap: 4px;
  padding: 0 24px;
  border-bottom: 1px solid var(--line);
}

.tab {
  position: relative;
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 10px 14px 11px;
  border: 0;
  background: transparent;
  color: var(--muted);
  font-size: 13.5px;
  cursor: pointer;
  transition: color 0.15s var(--ease);
}

.tab:hover {
  color: var(--ink);
}

.tab.is-active {
  color: var(--ink);
  font-weight: 600;
}

.tab.is-active::after {
  content: "";
  position: absolute;
  left: 10px;
  right: 10px;
  bottom: -1px;
  height: 2px;
  border-radius: 2px;
  background: var(--seal);
}

.tab-count {
  font-size: 10.5px;
  font-weight: 400;
  color: var(--faint);
}

.tab-body {
  padding: 18px 24px 24px;
}

.pane-tools {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 10px;
  font-size: 12.5px;
}

.transcript {
  max-height: 460px;
  margin: 0;
  padding: 18px 20px;
  overflow: auto;
  border: 1px solid var(--line);
  border-radius: var(--radius-m);
  background: var(--surface-2);
  font-family: var(--font-body);
  font-size: 14.5px;
  line-height: 1.95;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.summary-text {
  margin: 0;
  padding: 18px 20px;
  border: 1px solid var(--line);
  border-left: 3px solid var(--seal);
  border-radius: var(--radius-m);
  background: linear-gradient(180deg, var(--seal-soft), var(--surface-2));
  font-family: var(--font-body);
  font-size: 14.5px;
  line-height: 1.95;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.desc-label {
  margin: 18px 0 6px;
  font-family: var(--font-mono);
  font-size: 11px;
  letter-spacing: 0;
  color: var(--faint);
  text-transform: uppercase;
}

.desc {
  color: var(--ink-soft);
  font-size: 14px;
  line-height: 1.85;
  white-space: pre-wrap;
}

.notice {
  display: flex;
  align-items: flex-start;
  gap: 11px;
  padding: 16px 18px;
  border: 1px dashed var(--line-strong);
  border-radius: var(--radius-m);
  background: var(--surface-2);
  color: var(--muted);
  font-size: 13.5px;
}

.notice svg {
  flex-shrink: 0;
  margin-top: 2px;
  color: var(--seal);
}

.asr-panel .grow {
  min-width: 0;
}

.asr-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 12px;
}

.asr-stage {
  font-size: 12px;
}

.asr-hint {
  margin-top: 8px;
  color: var(--faint);
  font-size: 11.5px;
}

.asr-reason {
  margin-top: 6px;
  color: var(--amber);
  font-size: 12px;
}

.asr-error {
  margin-top: 8px;
  color: var(--seal-deep);
  font-size: 12.5px;
  overflow-wrap: anywhere;
}

.media-block + .media-block {
  margin-top: 24px;
}

.audio-card {
  padding: 14px;
  border: 1px solid var(--line);
  border-radius: var(--radius-m);
  background: var(--surface-2);
}

.audio-card audio {
  display: block;
  width: 100%;
  min-height: 42px;
}

.audio-note {
  margin-top: 8px;
  color: var(--muted);
  font-size: 12px;
  line-height: 1.6;
}

.audio-error {
  margin-top: 8px;
  color: var(--signal-deep);
  font-size: 12px;
  line-height: 1.6;
}

.audio-actions {
  margin-top: 10px;
}

.media-title {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 9px;
  margin-bottom: 10px;
  font-size: 14px;
  font-weight: 600;
}

.media-hint {
  color: var(--faint);
  font-size: 11.5px;
  font-weight: 400;
}

.stream-row {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 12px;
  border: 1px solid var(--line);
  border-radius: var(--radius-m);
  background: var(--surface-2);
}

.stream-row + .stream-row {
  margin-top: 7px;
}

.stream-index {
  display: grid;
  place-items: center;
  width: 24px;
  height: 24px;
  border-radius: 7px;
  background: var(--paper-deep);
  color: var(--muted);
  font-size: 11px;
}

.stream-label {
  font-size: 13.5px;
}

.stream-meta {
  margin-top: 1px;
  color: var(--faint);
  font-size: 11.5px;
}

.stream-actions {
  display: flex;
  align-items: center;
  gap: 5px;
}

.image-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(132px, 1fr));
  gap: 12px;
}

.image-cell {
  margin: 0;
  overflow: hidden;
  border: 1px solid var(--line);
  border-radius: var(--radius-m);
  background: var(--surface);
}

.image-frame {
  position: relative;
  display: block;
  aspect-ratio: 1 / 1;
  overflow: hidden;
  background: var(--paper-deep);
}

.image-frame img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  transition: transform 0.35s var(--ease);
}

.image-frame:hover img {
  transform: scale(1.035);
}

.image-broken {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 5px;
  width: 100%;
  height: 100%;
  color: var(--faint);
  font-size: 11.5px;
}

.image-index {
  position: absolute;
  top: 6px;
  left: 6px;
  padding: 0 5px;
  border-radius: 4px;
  background: rgba(33, 28, 21, 0.55);
  color: #fff9f2;
  font-size: 10px;
}

.image-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 4px;
  padding: 4px 7px 4px 9px;
  font-size: 11px;
}

.json {
  max-height: 420px;
  margin: 0;
  padding: 16px 18px;
  overflow: auto;
  border: 1px solid var(--line);
  border-radius: var(--radius-m);
  background: var(--surface-2);
  font-size: 12px;
  line-height: 1.7;
}

.is-failed {
  border-color: rgba(184, 64, 42, 0.3);
  background: linear-gradient(0deg, rgba(244, 222, 215, 0.35), rgba(255, 253, 248, 0.9));
}

.failed {
  display: flex;
  gap: 14px;
  padding: 20px 24px;
}

.failed-mark {
  display: grid;
  place-items: center;
  flex-shrink: 0;
  width: 34px;
  height: 34px;
  border-radius: 50%;
  background: var(--seal-soft);
  color: var(--seal);
  font-family: var(--font-display);
  font-size: 20px;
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
  color: var(--seal-deep);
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
    gap: 0;
    padding: 0 8px;
    overflow-x: auto;
    scrollbar-width: none;
  }

  .tabs::-webkit-scrollbar {
    display: none;
  }

  .tab {
    flex-shrink: 0;
    padding: 10px 12px 11px;
    white-space: nowrap;
  }

  .tab-body {
    padding: 14px 16px 18px;
  }

  .result-title {
    font-size: 18px;
  }

  .transcript,
  .summary-text {
    max-height: 56vh;
    padding: 14px 14px;
    font-size: 14px;
  }

  .json {
    max-height: 56vh;
    padding: 12px;
    font-size: 11px;
  }

  .stream-row {
    flex-wrap: wrap;
  }

  .stream-actions {
    width: 100%;
    justify-content: flex-end;
  }

  .image-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 10px;
  }

  .image-meta .btn {
    min-height: 32px;
    padding: 4px 8px;
  }

  .failed {
    padding: 16px;
  }
}
</style>
