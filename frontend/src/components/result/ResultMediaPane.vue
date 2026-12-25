<script setup lang="ts">
import { computed, ref } from 'vue'
import type { MediaResult } from '../../api/types'
import AppIcon from '../AppIcon.vue'
import { useCopy } from '../../composables/useCopy'
import {
  accessLabel,
  accessOf,
  fmtDuration,
  humanBytes,
  streamLabel,
} from '../../utils/format'

const props = defineProps<{ result: MediaResult }>()

const streams = computed(() => props.result.video_streams || [])
const images = computed(() => props.result.image_details || [])
const audioUrl = computed(() => props.result.audio_url || '')
const audioFromVideo = computed(() => Boolean(props.result.extra?.audio_from_video))
const audioError = ref(false)
const brokenImages = ref<Record<number, boolean>>({})
const duration = computed(() => fmtDuration(props.result.duration))
const access = computed(() => accessOf(props.result))
const accessText = computed(() => accessLabel(access.value))
const hasMedia = computed(
  () => streams.value.length + images.value.length + (audioUrl.value ? 1 : 0) > 0,
)

const copy = useCopy()
</script>

<template>
  <section class="pane">
    <div v-if="audioUrl" class="media-block">
      <div class="media-title">
        音频
        <span class="pill" :class="access?.mode === 'preview' ? 'pill-amber' : 'pill-jade'">
          {{ audioFromVideo
            ? (access?.mode === 'preview' ? '试听片段' : '从视频提取')
            : (access?.mode === 'preview' ? '试听片段' : '公开音频') }}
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
        <p v-if="audioFromVideo" class="audio-note">
          下载时从视频中提取原始音轨（只做流复制，不转码）。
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
            <template v-if="s.size">{{ humanBytes(s.size) }}</template>
            <template v-if="s.size && s.duration"> · </template>
            <template v-if="s.duration">{{ fmtDuration(s.duration) }}</template>
            <template v-if="!s.size && !s.duration">—</template>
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
      <p>{{ access?.message || accessText || '这条作品没有解析到可下载媒体。' }}</p>
    </div>
  </section>
</template>
