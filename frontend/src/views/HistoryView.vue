<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import AppIcon from '../components/AppIcon.vue'
import HistoryRow from '../components/HistoryRow.vue'
import EmptyState from '../components/EmptyState.vue'
import type { HistoryItem } from '../api/types'
import {
  historyState,
  loadHistory,
  loadMore,
  removeHistory,
  setFilter,
  toggleExpand,
  type HistoryKind,
} from '../stores/history'
import { openDownload } from '../stores/downloadDialog'
import { toast } from '../stores/toast'
import { workspaceState } from '../stores/workspace'

const router = useRouter()

const keyword = ref(historyState.filters.keyword)
let keywordTimer = 0

watch(keyword, (value) => {
  window.clearTimeout(keywordTimer)
  const next = value.trim()
  if (next === historyState.filters.keyword) return
  keywordTimer = window.setTimeout(() => {
    setFilter({ keyword: next })
    void loadHistory()
  }, 320)
})

const stats = computed(() => historyState.stats)
const filtersActive = computed(() =>
  Boolean(
    historyState.filters.keyword || historyState.filters.platform || historyState.filters.kind,
  ),
)

const kindOptions: Array<{ value: HistoryKind; label: string }> = [
  { value: '', label: '全部' },
  { value: 'video', label: '视频' },
  { value: 'audio', label: '音频' },
  { value: 'note', label: '图文' },
]

function applyKind(value: HistoryKind): void {
  if (historyState.filters.kind === value) return
  setFilter({ kind: value })
  void loadHistory()
}

function applyAll(): void {
  if (!filtersActive.value && !keyword.value) return
  setFilter({ keyword: '', platform: '', kind: '' })
  keyword.value = ''
  void loadHistory()
}

function applyPlatform(value: string): void {
  if (historyState.filters.platform === value) return
  setFilter({ platform: value })
  void loadHistory()
}

function clearFilters(): void {
  setFilter({ keyword: '', platform: '', kind: '' })
  keyword.value = ''
  void loadHistory()
}

async function onToggle(item: HistoryItem): Promise<void> {
  await toggleExpand(item)
}

function onDownload(item: HistoryItem): void {
  openDownload([item.payload])
}

function onReparse(item: HistoryItem): void {
  workspaceState.draft = item.input_url
  toast('链接已带到工作台')
  void router.push('/')
}

async function onRemove(item: HistoryItem): Promise<void> {
  if (!window.confirm(`删除这条解析记录？\n${item.title || item.input_url}`)) return
  try {
    await removeHistory(item.id)
    toast('记录已删除')
  } catch (e) {
    toast(e instanceof Error ? e.message : String(e), 'error')
  }
}

onMounted(() => void loadHistory())
</script>

<template>
  <div class="view">
    <header class="page-head">
      <div>
        <span class="eyebrow">解析 · 归档 · 复用</span>
        <h1 class="page-title">解析历史</h1>
        <p class="page-sub">每次解析自动存档，重启服务也不会丢；点开一条可以查看结果、再次下载。</p>
      </div>
      <div class="page-head-actions">
        <button
          type="button"
          class="btn"
          :disabled="historyState.loading"
          @click="loadHistory()"
        >
          <AppIcon name="refresh" :size="16" />
          {{ historyState.loading ? '刷新中…' : '刷新' }}
        </button>
      </div>
    </header>

    <div class="stat-strip">
      <button
        type="button"
        class="stat-item"
        :class="{ 'is-active': !historyState.filters.kind && !historyState.filters.platform }"
        @click="applyAll"
      >
        <b class="num">{{ stats.all }}</b>
        <em>全部</em>
      </button>
      <button
        type="button"
        class="stat-item"
        :class="{ 'is-active': historyState.filters.kind === 'video' }"
        @click="applyKind('video')"
      >
        <b class="num">{{ stats.video }}</b>
        <em>视频</em>
      </button>
      <button
        type="button"
        class="stat-item"
        :class="{ 'is-active': historyState.filters.kind === 'audio' }"
        @click="applyKind('audio')"
      >
        <b class="num">{{ stats.audio }}</b>
        <em>音频</em>
      </button>
      <button
        type="button"
        class="stat-item"
        :class="{ 'is-active': historyState.filters.kind === 'note' }"
        @click="applyKind('note')"
      >
        <b class="num">{{ stats.note }}</b>
        <em>图文</em>
      </button>
      <span class="stat-item is-static">
        <b class="num">{{ stats.week }}</b>
        <em>本周新增</em>
      </span>
    </div>

    <div class="toolbar">
      <div class="segmented" role="group" aria-label="类型筛选">
        <button
          v-for="opt in kindOptions"
          :key="opt.value"
          type="button"
          :class="{ 'is-active': historyState.filters.kind === opt.value }"
          @click="applyKind(opt.value)"
        >
          {{ opt.label }}
        </button>
      </div>

      <div class="toolbar-right">
        <input
          v-model="keyword"
          class="input input-sm"
          type="search"
          placeholder="搜索标题 / 作者 / 链接"
          aria-label="搜索解析历史"
        />
        <select
          class="select select-sm"
          aria-label="平台筛选"
          :value="historyState.filters.platform"
          @change="applyPlatform(($event.target as HTMLSelectElement).value)"
        >
          <option value="">全部平台</option>
          <option v-for="p in stats.platforms" :key="p.value" :value="p.value">
            {{ p.label }}（{{ p.count }}）
          </option>
        </select>
        <button
          v-if="filtersActive"
          type="button"
          class="btn btn-quiet btn-sm"
          @click="clearFilters"
        >
          清空筛选
        </button>
      </div>
    </div>

    <div v-if="historyState.error" class="banner">
      <AppIcon name="alert" :size="16" />
      <span>{{ historyState.error }}</span>
      <button type="button" class="btn btn-sm" @click="loadHistory()">重试</button>
    </div>

    <div v-if="historyState.loading && !historyState.items.length" class="loading-list">
      <div v-for="n in 3" :key="n" class="card loading-card">
        <div class="skeleton loading-cover"></div>
        <div class="loading-lines">
          <div class="skeleton" style="width: 30%; height: 12px"></div>
          <div class="skeleton" style="width: 64%; height: 18px"></div>
          <div class="skeleton" style="width: 42%; height: 10px"></div>
        </div>
      </div>
    </div>

    <template v-else-if="historyState.items.length">
      <HistoryRow
        v-for="(item, idx) in historyState.items"
        :key="item.id"
        :item="item"
        :expanded="historyState.expandedId === item.id"
        :detail="historyState.expandedId === item.id ? historyState.detail : null"
        :detail-loading="historyState.detailLoading"
        :style="{ '--i': idx }"
        @toggle="onToggle"
        @download="onDownload"
        @reparse="onReparse"
        @remove="onRemove"
      />

      <div v-if="historyState.items.length < historyState.total" class="more-row">
        <button
          type="button"
          class="btn"
          :disabled="historyState.loadingMore"
          @click="loadMore()"
        >
          <AppIcon name="arrow" :size="15" />
          {{ historyState.loadingMore
            ? '加载中…'
            : `加载更多（还有 ${historyState.total - historyState.items.length} 条）` }}
        </button>
      </div>
    </template>

    <EmptyState
      v-else-if="historyState.loaded && filtersActive"
      title="没有匹配的记录"
      text="换个关键词，或者清空筛选条件再看看。"
      icon="scan"
    >
      <button type="button" class="btn btn-sm" @click="clearFilters">清空筛选</button>
    </EmptyState>

    <EmptyState
      v-else-if="historyState.loaded"
      title="还没有解析历史"
      text="回到工作台解析一条链接，结果会自动存到这里；重启服务也不会丢。"
      icon="clock"
    >
      <RouterLink to="/" class="btn btn-sm btn-primary">
        <AppIcon name="link" :size="15" />
        去工作台
      </RouterLink>
    </EmptyState>
  </div>
</template>

<style scoped>
.stat-strip {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 16px;
}

.stat-item {
  display: flex;
  align-items: baseline;
  gap: 7px;
  padding: 9px 16px;
  border: 1px solid var(--line);
  border-radius: 999px;
  background: var(--surface-2);
  color: var(--ink);
  cursor: pointer;
  transition: border-color 0.15s var(--ease), background 0.15s var(--ease);
}

.stat-item:hover {
  border-color: var(--line-strong);
}

.stat-item.is-active {
  border-color: var(--seal);
  background: var(--seal-soft);
}

.stat-item.is-static {
  cursor: default;
  color: var(--muted);
}

.stat-item.is-static:hover {
  border-color: var(--line);
}

.stat-item b {
  font-size: 18px;
  font-weight: 600;
}

.stat-item em {
  font-style: normal;
  font-size: 11.5px;
  color: var(--muted);
}

.toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px;
  margin-bottom: 18px;
}

.toolbar-right {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.segmented {
  display: inline-flex;
  gap: 2px;
  padding: 3px;
  border-radius: 999px;
  background: var(--paper-deep);
}

.segmented button {
  padding: 5px 15px;
  border: 0;
  border-radius: 999px;
  background: transparent;
  color: var(--muted);
  font-size: 12.5px;
  cursor: pointer;
  transition: background 0.15s var(--ease), color 0.15s var(--ease);
}

.segmented button.is-active {
  background: var(--surface);
  color: var(--ink);
  box-shadow: 0 1px 3px rgba(33, 28, 21, 0.1);
}

.input-sm {
  width: 220px;
  padding: 7px 12px;
  font-size: 13px;
}

.select-sm {
  width: auto;
  min-width: 132px;
  padding: 7px 10px;
  border-radius: 8px;
  font-size: 12.5px;
}

.banner {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 16px;
  padding: 10px 14px;
  border: 1px solid rgba(184, 64, 42, 0.28);
  border-radius: var(--radius-m);
  background: var(--seal-soft);
  color: var(--seal-deep);
  font-size: 13px;
}

.banner span {
  flex: 1;
  min-width: 0;
}

.loading-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.loading-card {
  display: flex;
  gap: 16px;
  padding: 14px 18px;
}

.loading-cover {
  width: 98px;
  height: 74px;
  flex-shrink: 0;
  border-radius: var(--radius-m);
}

.loading-lines {
  display: flex;
  flex-direction: column;
  gap: 10px;
  flex: 1;
  padding-top: 4px;
}

.more-row {
  display: flex;
  justify-content: center;
  margin-top: 18px;
}

@media (max-width: 960px) {
  .input-sm,
  .select-sm {
    font-size: 16px;
  }
}

@media (max-width: 760px) {
  .stat-strip {
    display: grid;
    grid-template-columns: 1fr 1fr;
  }

  .stat-item {
    justify-content: space-between;
    padding: 10px 14px;
  }

  .toolbar {
    align-items: stretch;
    flex-direction: column;
  }

  .toolbar-right {
    width: 100%;
  }

  .input-sm {
    flex: 1 1 100%;
    width: auto;
    min-width: 0;
  }

  .select-sm {
    flex: 1;
    width: auto;
    min-width: 0;
  }

  .loading-cover {
    width: 76px;
    height: 58px;
  }
}
</style>
