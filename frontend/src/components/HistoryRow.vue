<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { HistoryDetailResponse, HistoryItem } from '../api/types'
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
  fmtDateTime,
  fmtDuration,
  humanBytes,
  kindLabel,
  streamLabel,
} from '../utils/format'

const props = defineProps<{
  item: HistoryItem
  expanded: boolean
  detail: HistoryDetailResponse | null
  detailLoading: boolean
}>()

const emit = defineEmits<{
  toggle: [HistoryItem]
  download: [HistoryItem]
  reparse: [HistoryItem]
  remove: [HistoryItem]
}>()

const streams = computed(() => props.item.payload?.video_streams || [])
const images = computed(() => props.item.payload?.image_details || [])
const audioUrl = computed(() => props.item.payload?.audio_url || '')
const audioError = ref(false)
const access = computed(() => accessOf(props.item.payload))
const accessText = computed(() => accessLabel(access.value))
const hasMedia = computed(
  () => streams.value.length + images.value.length + (audioUrl.value ? 1 : 0) > 0,
)
const transcript = computed(() => (props.item.payload?.transcript || '').trim())
const downloads = computed(() => props.detail?.downloads || [])
const title = computed(() => props.item.title || '未命名作品')
const itemLink = computed(() => props.item.item_url || props.item.input_url)
const duration = computed(() => fmtDuration(props.item.duration))
const metaLabel = computed(() => {
  if (!props.item.kind) return ''
  if (props.item.kind === 'audio') {
    if (access.value?.mode === 'preview') return '试听片段'
    return audioUrl.value ? '音频直链' : '仅元信息'
  }
  if (props.item.kind === 'note') {
    return props.item.image_count ? `${props.item.image_count} 张图` : '图文笔记'
  }
  const parts: string[] = []
  if (props.item.best_quality) parts.push(props.item.best_quality)
  if (props.item.video_count) parts.push(`${props.item.video_count} 路直链`)
  return parts.join(' · ') || '视频'
})

const asr = computed(() => asrOf(props.item.payload))
const asrBusy = computed(() => isAsrBusy(props.item.payload))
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
const asrLabel = computed(() => (asr.value.status === 'failed' ? '重新提取' : '提取文案'))

function onTranscribe(): void {
  void startTranscribe(props.item.payload)
}

const summaryEntry = computed(() => summaryOf(props.item.payload))
const summaryBusy = computed(() => isSummaryBusy(props.item.payload))
const summaryOk = computed(() => canSummarize(props.item.payload))
const summaryTitle = computed(() => {
  if (!session.summary.enabled) return session.summary.reason || 'AI 总结未启用'
  if (summaryBusy.value) return '正在总结…'
  if (!summaryOk.value) {
    return props.item.kind === 'video' ? '请先提取视频文案再总结' : '这条内容没有可总结的文案'
  }
  return `用 ${session.summary.model || 'AI'} 总结这条文案`
})

type Reading = 'text' | 'summary'

const reading = ref<Reading>(summaryEntry.value.summary ? 'summary' : 'text')

watch(
  () => summaryEntry.value.summary,
  (value) => {
    if (value) reading.value = 'summary'
  },
)

const copyTarget = computed(() => {
  if (reading.value === 'text') {
    return transcript.value
      ? { value: transcript.value, label: '复制文案', message: '文案已复制' }
      : null
  }
  return summaryEntry.value.summary
    ? { value: summaryEntry.value.summary, label: '复制总结', message: '总结已复制' }
    : null
})

async function onSummarize(): Promise<void> {
  if (!props.expanded) emit('toggle', props.item)
  reading.value = 'summary'
  const ok = await startSummary(props.item.payload)
  if (!ok && summaryEntry.value.error) toast(summaryEntry.value.error, 'error')
}

const coverBroken = ref(false)
const broken = ref<Record<string, boolean>>({})

async function copy(value: string, message: string): Promise<void> {
  const ok = await copyText(value)
  toast(ok ? message : '复制失败', ok ? 'info' : 'error')
}
</script>

<template>
  <article class="history-card card rise" :class="{ 'is-open': expanded, 'is-failed': !item.ok }">
    <div class="history-main">
      <button
        type="button"
        class="cover"
        :title="expanded ? '收起详情' : '展开详情'"
        @click="emit('toggle', item)"
      >
        <img
          v-if="item.cover && !coverBroken"
          :src="item.cover"
          :alt="title"
          loading="lazy"
          referrerpolicy="no-referrer"
          @error="coverBroken = true"
        />
        <span v-else class="cover-fallback" aria-hidden="true">
          {{ item.kind === 'video' ? '片' : item.kind === 'audio' ? '音' : '稿' }}
        </span>
      </button>

      <div class="info">
        <div class="row wrap meta">
          <span class="pill pill-seal">{{ item.platform_label || item.platform || '未知来源' }}</span>
          <span v-if="item.kind" class="pill pill-line">{{ kindLabel(item.kind) }}</span>
          <span v-if="metaLabel" class="pill pill-line">{{ metaLabel }}</span>
          <span
            v-if="access"
            class="pill"
            :class="access.mode === 'full' ? 'pill-jade' : access.mode === 'preview' ? 'pill-amber' : 'pill-ash'"
          >
            {{ accessText }}
          </span>
          <span v-if="duration" class="pill pill-line num">{{ duration }}</span>
          <span v-if="transcript" class="pill pill-jade">{{ transcript.length }} 字文案</span>
          <span v-if="!item.ok" class="pill pill-ash">解析失败</span>
        </div>

        <button type="button" class="title" :title="title" @click="emit('toggle', item)">
          {{ title }}
        </button>

        <div class="sub muted">
          <span v-if="item.author">@{{ item.author }}</span>
          <span class="mono faint">{{ fmtDateTime(item.parsed_at) }}</span>
          <span v-if="item.download_count" class="saved mono">
            下载 {{ item.download_count }} 次
          </span>
        </div>
      </div>

      <div class="actions">
        <button type="button" class="btn btn-sm" @click="emit('toggle', item)">
          <AppIcon :name="expanded ? 'check' : 'arrow'" :size="14" />
          {{ expanded ? '收起' : '详情' }}
        </button>
        <button
          type="button"
          class="btn btn-sm"
          :disabled="!session.summary.enabled || summaryBusy || !summaryOk"
          :title="summaryTitle"
          @click="onSummarize"
        >
          <AppIcon name="summary" :size="14" />
          {{ summaryBusy ? '总结中…' : summaryEntry.summary ? '看总结' : '总结' }}
        </button>
        <button
          type="button"
          class="btn btn-sm btn-primary"
          :disabled="!item.payload?.ok || !hasMedia"
          @click="emit('download', item)"
        >
          <AppIcon name="download" :size="14" />
          再次下载
        </button>
      </div>
    </div>

    <div v-if="expanded" class="detail">
      <div v-if="detailLoading && !detail" class="detail-loading">
        <span class="skeleton" style="width: 100%; height: 34px"></span>
        <span class="skeleton" style="width: 72%; height: 14px"></span>
      </div>

      <template v-else>
        <div class="hint">
          <AppIcon name="alert" :size="15" />
          <span>媒体直链有时效，历史结果仅供查看；下载前建议重新解析一次。</span>
        </div>

        <div class="detail-actions">
          <button type="button" class="btn btn-sm" @click="emit('reparse', item)">
            <AppIcon name="refresh" :size="14" />
            重新解析
          </button>
          <button type="button" class="btn btn-sm" @click="copy(itemLink, '作品链接已复制')">
            <AppIcon name="link" :size="14" />
            复制链接
          </button>
          <button type="button" class="btn btn-sm btn-quiet danger" @click="emit('remove', item)">
            删除记录
          </button>
        </div>

        <div class="block reading">
          <div class="reading-head">
            <div class="segmented" role="group" aria-label="内容视图">
              <button
                type="button"
                :class="{ 'is-active': reading === 'text' }"
                @click="reading = 'text'"
              >
                口播文案
                <span v-if="transcript" class="switch-count mono">{{ transcript.length }} 字</span>
              </button>
              <button
                type="button"
                :class="{ 'is-active': reading === 'summary' }"
                @click="reading = 'summary'"
              >
                总结
                <span v-if="summaryEntry.summary" class="switch-count">AI</span>
              </button>
            </div>
            <button
              v-if="copyTarget"
              type="button"
              class="btn btn-quiet btn-sm"
              @click="copy(copyTarget.value, copyTarget.message)"
            >
              <AppIcon name="copy" :size="13" />
              {{ copyTarget.label }}
            </button>
          </div>

          <Transition name="fade" mode="out-in">
            <div v-if="reading === 'text'" key="text" class="reading-body">
              <pre v-if="transcript" class="transcript">{{ transcript }}</pre>
              <div v-else-if="item.kind === 'video'" class="extract">
                <span class="row wrap extract-text">
                  <AppIcon name="spark" :size="16" />
                  <span>还没有提取文案，可以对着这条存档视频直接转写。</span>
                </span>
                <button
                  type="button"
                  class="btn btn-sm btn-primary"
                  :disabled="!session.asr.enabled || asrBusy"
                  :title="session.asr.enabled ? '视频会先转成 MP3，再走语音识别' : session.asr.reason"
                  @click="onTranscribe"
                >
                  <AppIcon name="spark" :size="14" />
                  {{ asrBusy ? asrStage : asrLabel }}
                </button>
                <span v-if="!session.asr.enabled" class="muted small">
                  {{ session.asr.reason || '语音转写未启用' }}
                </span>
                <span v-else-if="asrBusy" class="muted small">{{ asrStage }}</span>
                <span v-if="asr.status === 'failed'" class="download-error">{{ asr.error }}</span>
              </div>
              <p v-else class="muted small">这条存档里没有正文文本。</p>
            </div>

            <div v-else key="summary" class="reading-body">
              <div v-if="summaryBusy" class="extract">
                <span class="row wrap extract-text">
                  <AppIcon name="spark" :size="16" />
                  <span>正在总结文案…</span>
                </span>
              </div>
              <pre v-else-if="summaryEntry.summary" class="summary">{{ summaryEntry.summary }}</pre>
              <div v-else class="extract">
                <span class="row wrap extract-text">
                  <AppIcon name="summary" :size="16" />
                  <span>{{ summaryOk ? '用 AI 把这条文案整理成要点总结，由你决定是否调用。' : summaryTitle }}</span>
                </span>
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
                <span v-if="!session.summary.enabled" class="muted small">
                  {{ session.summary.reason || 'AI 总结未启用' }}
                </span>
              </div>
              <p v-if="summaryEntry.error" class="download-error">{{ summaryEntry.error }}</p>
            </div>
          </Transition>
        </div>

        <div v-if="audioUrl" class="block">
          <div class="block-title">
            音频
            <span class="pill" :class="access?.mode === 'preview' ? 'pill-amber' : 'pill-jade'">
              {{ access?.mode === 'preview' ? '试听片段' : '公开音频' }}
            </span>
            <span v-if="duration" class="pill pill-line num">{{ duration }}</span>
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
              播放器无法读取音频，可重新解析获取新的直链。
            </p>
            <p v-if="access?.message" class="audio-note">{{ access.message }}</p>
            <div class="audio-actions">
              <button
                type="button"
                class="btn btn-quiet btn-sm"
                @click="copy(audioUrl, '音频直链已复制')"
              >
                <AppIcon name="copy" :size="13" />
                复制直链
              </button>
              <a class="btn btn-sm" :href="audioUrl" target="_blank" rel="noopener">打开</a>
            </div>
          </div>
        </div>

        <div v-if="streams.length" class="block">
          <div class="block-title">
            视频直链 <span class="pill pill-line">{{ streams.length }} 路</span>
          </div>
          <div v-for="(s, i) in streams" :key="i" class="stream">
            <span class="stream-index mono">{{ i + 1 }}</span>
            <div class="grow">
              <div class="stream-label">{{ streamLabel(s.codec, s.width, s.height, s.quality) }}</div>
              <div class="stream-meta mono">
                {{ humanBytes(s.size) }}
                <template v-if="s.duration"> · {{ fmtDuration(s.duration) }}</template>
              </div>
            </div>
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

        <div v-if="images.length" class="block">
          <div class="block-title">
            原图 <span class="pill pill-line">{{ images.length }} 张</span>
          </div>
          <div class="image-grid">
            <a
              v-for="(it, i) in images"
              :key="i"
              class="thumb"
              :href="it.url"
              target="_blank"
              rel="noopener"
            >
              <img
                v-if="!broken[it.url]"
                :src="it.url"
                :alt="`第 ${i + 1} 张原图`"
                loading="lazy"
                referrerpolicy="no-referrer"
                @error="broken[it.url] = true"
              />
              <span v-else class="thumb-broken">
                <AppIcon name="image" :size="18" />
              </span>
              <span class="thumb-index mono">{{ i + 1 }}</span>
            </a>
          </div>
        </div>

        <div v-if="item.payload?.desc" class="block">
          <div class="block-title">简介</div>
          <p class="desc">{{ item.payload.desc }}</p>
        </div>

        <div class="block">
          <div class="block-title">
            下载记录
            <span v-if="downloads.length" class="pill pill-line">{{ downloads.length }} 次</span>
          </div>
          <p v-if="!downloads.length" class="muted small">这条内容还没有下载过。</p>
          <div v-for="d in downloads" :key="d.id" class="download">
            <div class="download-head">
              <span class="pill" :class="d.status === 'done' ? 'pill-jade' : 'pill-ash'">
                {{ d.status === 'done' ? '已完成' : '失败' }}
              </span>
              <span class="mono faint small">{{ fmtDateTime(d.created_at) }}</span>
              <span v-if="d.out_dir" class="mono faint small ellipsis grow" :title="d.out_dir">
                {{ d.out_dir }}
              </span>
              <button
                v-if="d.out_dir"
                type="button"
                class="btn btn-quiet btn-sm"
                @click="copy(d.out_dir || '', '保存目录已复制')"
              >
                复制目录
              </button>
            </div>
            <ul v-if="d.files.length" class="file-list">
              <li v-for="(f, i) in d.files" :key="i" class="file-row">
                <span class="file-dot" :class="`is-${f.status}`" aria-hidden="true"></span>
                <div class="grow">
                  <div class="file-name ellipsis" :title="f.path || f.name">{{ f.name }}</div>
                  <div class="file-meta mono">{{ humanBytes(f.bytes) }}</div>
                </div>
                <button
                  v-if="f.path"
                  type="button"
                  class="btn btn-quiet btn-sm"
                  title="复制文件路径"
                  @click="copy(f.path || '', '文件路径已复制')"
                >
                  <AppIcon name="copy" :size="13" />
                </button>
                <span v-else class="pill pill-ash">未落盘</span>
              </li>
            </ul>
            <p v-if="d.error" class="download-error">{{ d.error }}</p>
          </div>
        </div>
      </template>
    </div>
  </article>
</template>

<style scoped>
.history-card {
  overflow: hidden;
  transition: border-color 0.16s var(--ease), box-shadow 0.16s var(--ease);
}

.history-card + .history-card {
  margin-top: 12px;
}

.history-card.is-open {
  border-color: var(--line-strong);
  box-shadow: 0 1px 0 rgba(33, 28, 21, 0.03), 0 26px 60px -44px rgba(33, 28, 21, 0.6);
}

.history-card.is-failed {
  background: linear-gradient(0deg, rgba(244, 222, 215, 0.22), rgba(255, 253, 248, 0.9));
}

.history-main {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 14px 18px;
}

.cover {
  flex-shrink: 0;
  width: 98px;
  height: 74px;
  padding: 0;
  overflow: hidden;
  border: 1px solid var(--line);
  border-radius: var(--radius-m);
  background: var(--paper-deep);
  cursor: pointer;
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
  color: var(--signal-deep);
  font-family: var(--font-display);
  font-size: 28px;
}

.info {
  flex: 1;
  min-width: 0;
}

.meta {
  gap: 6px;
  font-size: 11px;
}

.title {
  display: block;
  max-width: 100%;
  margin-top: 6px;
  padding: 0;
  overflow: hidden;
  border: 0;
  background: transparent;
  color: var(--ink);
  font-family: var(--font-body);
  font-size: 16px;
  font-weight: 600;
  line-height: 1.5;
  text-align: left;
  text-overflow: ellipsis;
  white-space: nowrap;
  cursor: pointer;
}

.title:hover {
  color: var(--seal-deep);
}

.sub {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 5px 14px;
  margin-top: 4px;
  font-size: 12px;
}

.saved {
  color: var(--jade);
  font-size: 11px;
}

.actions {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}

.detail {
  padding: 16px 18px 18px;
  border-top: 1px dashed var(--line);
  background: var(--surface-2);
}

.detail-loading {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.hint {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  border: 1px solid rgba(168, 116, 26, 0.24);
  border-radius: var(--radius-m);
  background: var(--amber-soft);
  color: var(--amber);
  font-size: 12px;
}

.hint svg {
  flex-shrink: 0;
}

.detail-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 12px;
}

.danger {
  margin-left: auto;
  color: var(--seal);
}

.block {
  margin-top: 18px;
}

.block-title {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 9px;
  font-size: 13.5px;
  font-weight: 600;
}

.reading-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 10px;
}

.segmented {
  display: inline-flex;
  gap: 2px;
  padding: 3px;
  border-radius: 999px;
  background: var(--paper-deep);
}

.segmented button {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 14px;
  border: 0;
  border-radius: 999px;
  background: transparent;
  color: var(--muted);
  font-size: 13px;
  cursor: pointer;
  transition: background 0.18s var(--ease), color 0.18s var(--ease);
}

.segmented button.is-active {
  background: var(--surface);
  color: var(--ink);
  box-shadow: 0 1px 3px rgba(33, 28, 21, 0.1);
}

.switch-count {
  font-size: 10.5px;
  color: var(--faint);
}

.segmented button.is-active .switch-count {
  color: var(--seal);
}

.stream {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 10px;
  border: 1px solid var(--line);
  border-radius: var(--radius-m);
  background: var(--surface);
}

.audio-card {
  padding: 11px 12px;
  border: 1px solid var(--line);
  border-radius: var(--radius-m);
  background: var(--surface);
}

.audio-card audio {
  display: block;
  width: 100%;
  min-height: 40px;
}

.audio-note {
  margin-top: 7px;
  color: var(--muted);
  font-size: 11.5px;
  line-height: 1.6;
}

.audio-error {
  margin-top: 7px;
  color: var(--signal-deep);
  font-size: 11.5px;
  line-height: 1.6;
}

.audio-actions {
  display: flex;
  gap: 6px;
  margin-top: 8px;
}

.stream + .stream {
  margin-top: 6px;
}

.stream-index {
  display: grid;
  place-items: center;
  width: 22px;
  height: 22px;
  border-radius: 6px;
  background: var(--paper-deep);
  color: var(--muted);
  font-size: 10.5px;
}

.stream-label {
  font-size: 13px;
}

.stream-meta {
  margin-top: 1px;
  color: var(--faint);
  font-size: 11px;
}

.image-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(92px, 1fr));
  gap: 8px;
}

.thumb {
  position: relative;
  display: block;
  aspect-ratio: 1 / 1;
  overflow: hidden;
  border: 1px solid var(--line);
  border-radius: var(--radius-m);
  background: var(--paper-deep);
}

.thumb img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  transition: transform 0.3s var(--ease);
}

.thumb:hover img {
  transform: scale(1.04);
}

.thumb-broken {
  display: grid;
  place-items: center;
  width: 100%;
  height: 100%;
  color: var(--faint);
}

.thumb-index {
  position: absolute;
  top: 5px;
  left: 5px;
  padding: 0 4px;
  border-radius: 4px;
  background: rgba(33, 28, 21, 0.55);
  color: #fff9f2;
  font-size: 9.5px;
}

.extract {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  padding: 12px 14px;
  border: 1px dashed var(--line-strong);
  border-radius: var(--radius-m);
  background: var(--surface);
  color: var(--muted);
  font-size: 12.5px;
}

.extract-text {
  flex: 1;
  min-width: 220px;
}

.extract-text svg {
  flex-shrink: 0;
  color: var(--seal);
}

.transcript {
  max-height: 320px;
  margin: 0;
  padding: 14px 16px;
  overflow: auto;
  border: 1px solid var(--line);
  border-radius: var(--radius-m);
  background: var(--surface);
  font-family: var(--font-body);
  font-size: 13.5px;
  line-height: 1.9;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.summary {
  margin: 0;
  padding: 14px 16px;
  border: 1px solid var(--line);
  border-left: 3px solid var(--seal);
  border-radius: var(--radius-m);
  background: linear-gradient(180deg, var(--seal-soft), var(--surface));
  font-family: var(--font-body);
  font-size: 13.5px;
  line-height: 1.9;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.desc {
  color: var(--ink-soft);
  font-size: 13px;
  line-height: 1.8;
  white-space: pre-wrap;
}

.small {
  font-size: 12px;
}

.download + .download {
  margin-top: 10px;
}

.download-head {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 6px;
}

.file-list {
  overflow: hidden;
  border: 1px solid var(--line);
  border-radius: var(--radius-m);
  background: var(--surface);
}

.file-row {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 7px 11px;
}

.file-row + .file-row {
  border-top: 1px solid rgba(120, 100, 70, 0.08);
}

.file-dot {
  width: 7px;
  height: 7px;
  flex-shrink: 0;
  border-radius: 50%;
  background: var(--line-strong);
}

.file-dot.is-done {
  background: var(--jade);
}

.file-dot.is-failed {
  background: var(--ash);
}

.file-name {
  font-size: 12.5px;
}

.file-meta {
  color: var(--faint);
  font-size: 10.5px;
}

.download-error {
  margin-top: 5px;
  color: var(--seal);
  font-size: 12px;
}

@media (max-width: 760px) {
  .history-main {
    flex-wrap: wrap;
    gap: 12px;
    padding: 12px 14px;
  }

  .cover {
    width: 76px;
    height: 58px;
  }

  .actions,
  .detail-actions {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(104px, 1fr));
    width: 100%;
    gap: 8px;
  }

  .detail {
    padding: 14px;
  }

  .danger {
    margin-left: 0;
  }

  .transcript,
  .summary {
    max-height: 46vh;
    padding: 12px 14px;
  }

  .segmented button {
    padding: 8px 14px;
  }

  .download-head {
    flex-wrap: wrap;
  }
}
</style>
