<script setup lang="ts">
import { computed, ref } from 'vue'
import type { HistoryDetailResponse, HistoryItem } from '../api/types'
import AppIcon from './AppIcon.vue'
import HistoryDetail from './history/HistoryDetail.vue'
import { toast } from '../stores/toast'
import { session } from '../stores/session'
import {
  canSummarize,
  isSummaryBusy,
  startSummary,
  summaryOf,
} from '../stores/summary'
import {
  accessLabel,
  accessOf,
  fmtDateTime,
  fmtDuration,
  kindLabel,
  textSourceLabel,
} from '../utils/format'

const props = defineProps<{
  item: HistoryItem
  expanded: boolean
  detail: HistoryDetailResponse | null
  detailLoading: boolean
  selectable?: boolean
  selected?: boolean
  reparseBusy?: boolean
}>()

const emit = defineEmits<{
  toggle: [HistoryItem]
  download: [HistoryItem]
  extractAudio: [HistoryItem]
  reparse: [HistoryItem]
  remove: [HistoryItem]
  select: [HistoryItem]
}>()

const streams = computed(() => props.item.payload?.video_streams || [])
const images = computed(() => props.item.payload?.image_details || [])
const audioUrl = computed(() => props.item.payload?.audio_url || '')
const access = computed(() => accessOf(props.item.payload))
const isMusic = computed(() => props.item.kind === 'audio')
const accessText = computed(() => accessLabel(access.value))
const hasMedia = computed(
  () => streams.value.length + images.value.length + (audioUrl.value ? 1 : 0) > 0,
)
const canExtractAudio = computed(
  () => props.item.kind === 'video' && !audioUrl.value && streams.value.length > 0,
)
const transcript = computed(() => (props.item.payload?.transcript || '').trim())
const sourceLabel = computed(() => textSourceLabel(props.item.payload))
const title = computed(() => props.item.title || '未命名作品')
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

async function onSummarize(): Promise<void> {
  if (!props.expanded) emit('toggle', props.item)
  const ok = await startSummary(props.item.payload)
  if (!ok && summaryEntry.value.error) toast(summaryEntry.value.error, 'error')
}

const coverBroken = ref(false)
</script>

<template>
  <article
    class="history-card card rise"
    :class="{ 'is-open': expanded, 'is-failed': !item.ok, 'is-selected': selectable && selected }"
  >
    <div class="history-main">
      <label v-if="selectable" class="select-box" title="选择这条记录" @click.stop>
        <input
          type="checkbox"
          :checked="selected"
          :aria-label="`选择 ${title}`"
          @change="emit('select', item)"
        />
      </label>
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
          <span v-if="transcript" class="pill pill-jade">
            {{ transcript.length }} 字文案<template v-if="sourceLabel"> · {{ sourceLabel }}</template>
          </span>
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
          v-if="!isMusic"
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
          v-if="canExtractAudio"
          type="button"
          class="btn btn-sm"
          :disabled="!item.payload?.ok"
          title="从视频中提取原始音轨（只做流复制，不转码）"
          @click="emit('extractAudio', item)"
        >
          <AppIcon name="music" :size="14" />
          提取音频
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

    <HistoryDetail
      v-if="expanded"
      :item="item"
      :detail="detail"
      :detail-loading="detailLoading"
      :reparse-busy="reparseBusy"
      @reparse="(it) => emit('reparse', it)"
      @remove="(it) => emit('remove', it)"
    />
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
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.04), 0 16px 40px -20px rgba(0, 0, 0, 0.18);
}

.history-card.is-failed {
  background: color-mix(in srgb, var(--apple-red) 4%, var(--surface));
}

.history-card.is-selected {
  border-color: var(--seal);
  box-shadow: inset 3px 0 0 var(--seal);
}

.select-box {
  display: grid;
  place-items: center;
  flex-shrink: 0;
  padding: 4px;
  cursor: pointer;
}

.select-box input {
  width: 16px;
  height: 16px;
  accent-color: var(--seal);
  cursor: pointer;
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
  color: var(--faint);
  font-family: var(--font-display);
  font-size: 28px;
  font-weight: 600;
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

  .actions {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(104px, 1fr));
    width: 100%;
    gap: 8px;
  }
}
</style>
