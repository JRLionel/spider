<script setup lang="ts">
import type { MediaResult } from '../../api/types'
import AppIcon from '../AppIcon.vue'
import { session } from '../../stores/session'
import { useCopy } from '../../composables/useCopy'

defineProps<{
  result: MediaResult
  transcript: string
  sourceLabel: string
  asrStatus: string
  asrError: string
  asrBusy: boolean
  asrStage: string
  asrLabel: string
}>()

const emit = defineEmits<{ transcribe: [] }>()
const copy = useCopy()
</script>

<template>
  <section class="pane">
    <template v-if="transcript">
      <div class="pane-tools">
        <span class="muted num">
          {{ transcript.length }} 字<template v-if="sourceLabel"> · {{ sourceLabel }}</template>
        </span>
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
            @click="emit('transcribe')"
          >
            <AppIcon name="spark" :size="14" />
            {{ asrLabel }}
          </button>
          <span v-if="asrBusy" class="asr-stage muted">{{ asrStage }}</span>
        </div>
        <p v-if="asrStatus === 'failed'" class="asr-error">{{ asrError }}</p>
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
</template>
