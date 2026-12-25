<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import AppIcon from '../components/AppIcon.vue'
import EmptyState from '../components/EmptyState.vue'
import { api } from '../api/client'
import type { NeteaseLikedSong } from '../api/types'
import { loadCookieMap } from '../stores/session'
import {
  ensureNeteaseLikedLoaded,
  loadNeteaseLiked,
  neteaseLikedState,
} from '../stores/neteaseLiked'
import { saveParseResults } from '../storage/history'
import { settings } from '../stores/settings'
import { toast } from '../stores/toast'
import { workspaceState } from '../stores/workspace'

const PAGE_SIZE = 50

const router = useRouter()

const keyword = ref('')
const visibleCount = ref(PAGE_SIZE)
const parsingId = ref('')

const items = computed(() => neteaseLikedState.items)
const filtered = computed(() => {
  const needle = keyword.value.trim().toLowerCase()
  if (!needle) return items.value
  return items.value.filter(
    (song) =>
      song.name.toLowerCase().includes(needle) ||
      song.album.toLowerCase().includes(needle) ||
      song.artists.some((artist) => artist.toLowerCase().includes(needle)),
  )
})
const total = computed(() => filtered.value.length)
const visibleItems = computed(() => filtered.value.slice(0, visibleCount.value))
const hasMore = computed(() => filtered.value.length > visibleCount.value)
const loading = computed(() => neteaseLikedState.loading)

watch(keyword, () => {
  visibleCount.value = PAGE_SIZE
})

function retry(): void {
  void loadNeteaseLiked(true)
}

function refresh(): void {
  if (loading.value) return
  void loadNeteaseLiked(true)
}

function isVip(song: NeteaseLikedSong): boolean {
  return song.fee === 1 || song.fee === 4
}

function coverUrl(url: string): string {
  return url.replace(/^http:\/\//i, 'https://')
}

function formatDuration(seconds?: number | null): string {
  if (!seconds || seconds <= 0) return '--:--'
  const totalSeconds = Math.round(seconds)
  const minutes = Math.floor(totalSeconds / 60)
  const rest = totalSeconds % 60
  return `${minutes}:${String(rest).padStart(2, '0')}`
}

async function onParse(song: NeteaseLikedSong): Promise<void> {
  if (parsingId.value) return
  parsingId.value = song.id
  workspaceState.draft = song.url
  workspaceState.engine = 'netease'
  workspaceState.error = ''
  workspaceState.results = []
  workspaceState.summary = null
  workspaceState.parsing = true
  await router.push('/')
  try {
    const res = await api.parse({
      urls: [song.url],
      engine: 'netease',
      img_mode: settings.imgMode,
      cookies: await loadCookieMap(),
    })
    workspaceState.results = res.results
    workspaceState.summary = res.summary
    try {
      await saveParseResults(res.results)
    } catch {
      /* 浏览器本地存储失败不影响当前展示 */
    }
    if (res.summary.ok === 0) toast('解析完成，但没有成功的结果', 'error')
    else toast(`解析完成：${song.name}`)
  } catch (e) {
    workspaceState.error = e instanceof Error ? e.message : String(e)
    toast(workspaceState.error, 'error')
  } finally {
    workspaceState.parsing = false
    parsingId.value = ''
  }
}

onMounted(() => void ensureNeteaseLikedLoaded())
</script>

<template>
  <div class="view">
    <header class="page-head">
      <div>
        <span class="eyebrow">网易云音乐 · 我喜欢的音乐</span>
        <h1 class="page-title">网易云喜欢</h1>
        <p class="page-sub">
          读取当前浏览器保存的网易云登录态里的「我喜欢的音乐」，只读展示歌曲信息；点击「解析」可带入工作台获取详情与歌词。
        </p>
      </div>
      <div class="page-head-actions">
        <button
          type="button"
          class="btn"
          :disabled="loading || neteaseLikedState.needLogin"
          @click="refresh"
        >
          <AppIcon name="refresh" :size="16" />
          {{ loading ? '刷新中…' : '刷新' }}
        </button>
      </div>
    </header>

    <EmptyState
      v-if="neteaseLikedState.needLogin"
      title="还没有登录网易云音乐"
      :text="
        neteaseLikedState.error ||
        '请先在设置页完成网易云登录，登录后即可查看账号里的喜欢列表。'
      "
      icon="heart"
    >
      <RouterLink to="/settings" class="btn btn-sm btn-primary">
        <AppIcon name="gear" :size="15" />
        去设置页登录
      </RouterLink>
    </EmptyState>

    <template v-else>
      <div v-if="neteaseLikedState.account || neteaseLikedState.playlist" class="liked-meta">
        <span class="meta-account">
          <strong>{{ neteaseLikedState.account?.name || '网易云用户' }}</strong>
          <template v-if="neteaseLikedState.playlist">
            <span class="meta-sep">·</span>
            {{ neteaseLikedState.playlist.name }}
          </template>
        </span>
        <span class="meta-count">共 {{ neteaseLikedState.likedTotal }} 首</span>
      </div>

      <div class="toolbar">
        <input
          v-model="keyword"
          class="input input-sm"
          type="search"
          placeholder="搜索歌名 / 歌手 / 专辑"
          aria-label="搜索喜欢的歌曲"
        />
        <span v-if="keyword.trim()" class="muted total-hint">匹配 {{ total }} 首</span>
      </div>

      <div v-if="neteaseLikedState.error" class="banner">
        <AppIcon name="alert" :size="16" />
        <span>{{ neteaseLikedState.error }}</span>
        <button type="button" class="btn btn-sm" @click="retry">重试</button>
      </div>

      <div v-if="loading && !items.length" class="song-list">
        <div v-for="n in 6" :key="n" class="song-card card">
          <div class="skeleton song-cover"></div>
          <div class="loading-lines">
            <div class="skeleton" style="width: 34%; height: 13px"></div>
            <div class="skeleton" style="width: 52%; height: 11px"></div>
          </div>
        </div>
      </div>

      <template v-else-if="items.length">
        <ol class="song-list">
          <li
            v-for="(song, idx) in visibleItems"
            :key="song.id"
            class="song-card card rise"
            :style="{ '--i': Math.min(idx, 8) }"
          >
            <span class="song-rank num">{{ String(idx + 1).padStart(2, '0') }}</span>
            <img
              v-if="song.cover"
              class="song-cover"
              :src="coverUrl(song.cover)"
              :alt="song.name"
              loading="lazy"
              referrerpolicy="no-referrer"
            />
            <span v-else class="song-cover song-cover-empty">
              <AppIcon name="heart" :size="17" />
            </span>
            <div class="song-main">
              <div class="song-title-line">
                <strong class="song-title ellipsis">{{ song.name }}</strong>
                <span v-if="isVip(song)" class="pill pill-amber">VIP</span>
              </div>
              <div class="song-sub">
                <span class="ellipsis">{{ song.artists.join(' / ') || '未知歌手' }}</span>
                <template v-if="song.album">
                  <span class="meta-sep">·</span>
                  <span class="ellipsis">{{ song.album }}</span>
                </template>
              </div>
            </div>
            <span class="song-duration num">{{ formatDuration(song.duration) }}</span>
            <button
              type="button"
              class="btn btn-sm btn-primary song-parse"
              :disabled="Boolean(parsingId)"
              @click="onParse(song)"
            >
              <AppIcon name="spark" :size="14" />
              {{ parsingId === song.id ? '解析中…' : '解析' }}
            </button>
          </li>
        </ol>

        <div v-if="hasMore" class="more-row">
          <button type="button" class="btn" @click="visibleCount += PAGE_SIZE">
            <AppIcon name="arrow" :size="15" />
            加载更多（还有 {{ total - visibleItems.length }} 首）
          </button>
        </div>
      </template>

      <EmptyState
        v-else-if="neteaseLikedState.loaded && keyword.trim()"
        title="没有匹配的歌曲"
        text="换个关键词试试，或者清空搜索框查看全部喜欢的歌曲。"
        icon="heart"
      >
        <button type="button" class="btn btn-sm" @click="keyword = ''">清空搜索</button>
      </EmptyState>

      <EmptyState
        v-else-if="neteaseLikedState.loaded"
        title="喜欢列表是空的"
        text="在网易云音乐里红心收藏一些歌曲后，回到这里刷新看看。"
        icon="heart"
      />
    </template>
  </div>
</template>

<style scoped>
.liked-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 14px;
  padding: 10px 14px;
  border: 1px solid var(--line);
  border-radius: var(--radius-m);
  background: var(--surface-2);
  color: var(--muted);
  font-size: 13px;
}

.meta-account strong {
  color: var(--ink);
  font-weight: 600;
}

.meta-sep {
  margin: 0 5px;
  color: var(--faint);
}

.meta-count {
  font-family: var(--font-mono);
  font-size: 12px;
}

.toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px;
  margin-bottom: 16px;
}

.input-sm {
  width: 280px;
  padding: 7px 12px;
  font-size: 13px;
}

.total-hint {
  font-size: 12.5px;
}

.banner {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 16px;
  padding: 10px 14px;
  border: 1px solid rgba(255, 59, 48, 0.2);
  border-radius: var(--radius-m);
  background: var(--danger-soft);
  color: var(--danger-deep);
  font-size: 13px;
}

.banner span {
  flex: 1;
  min-width: 0;
}

.song-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.song-card {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 10px 14px;
  transition: border-color 0.15s var(--ease), transform 0.15s var(--ease);
}

.song-card:hover {
  border-color: var(--line-strong);
  transform: translateY(-1px);
}

.song-rank {
  width: 24px;
  flex-shrink: 0;
  text-align: right;
  color: var(--faint);
  font-size: 11.5px;
}

.song-cover {
  width: 46px;
  height: 46px;
  flex-shrink: 0;
  border: 1px solid var(--line);
  border-radius: var(--radius-m);
  background: var(--paper-deep);
  object-fit: cover;
}

.song-cover-empty {
  display: grid;
  place-items: center;
  color: var(--faint);
}

.song-main {
  flex: 1;
  min-width: 0;
}

.song-title-line {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.song-title {
  min-width: 0;
  color: var(--ink);
  font-size: 14px;
  font-weight: 600;
}

.song-sub {
  display: flex;
  align-items: center;
  gap: 2px;
  min-width: 0;
  margin-top: 2px;
  color: var(--muted);
  font-size: 12px;
}

.song-duration {
  width: 44px;
  flex-shrink: 0;
  text-align: right;
  color: var(--muted);
  font-size: 12px;
}

.song-parse {
  flex-shrink: 0;
}

.loading-lines {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 9px;
}

.more-row {
  display: flex;
  justify-content: center;
  margin-top: 18px;
}

@media (max-width: 960px) {
  .input-sm {
    font-size: 16px;
  }
}

@media (max-width: 760px) {
  .toolbar {
    align-items: stretch;
    flex-direction: column;
  }

  .input-sm {
    width: auto;
  }

  .song-card {
    gap: 10px;
    padding: 9px 11px;
  }

  .song-rank,
  .song-duration {
    display: none;
  }
}
</style>
