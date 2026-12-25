<script setup lang="ts">
import { computed } from 'vue'
import type { TaskFile, TaskSnapshot } from '../api/types'
import AppIcon from './AppIcon.vue'
import { toast } from '../stores/toast'
import { copyText, fmtClock, fmtDateTime, humanBytes } from '../utils/format'

const props = defineProps<{ task: TaskSnapshot }>()
const emit = defineEmits<{ remove: [string] }>()

const statusMeta = computed(() => {
  switch (props.task.status) {
    case 'queued':
      return { label: '排队中', tone: 'pill-amber' }
    case 'running':
      return { label: '下载中', tone: 'pill-seal' }
    case 'done':
      return { label: '已完成', tone: 'pill-jade' }
    default:
      return { label: '失败', tone: 'pill-ash' }
  }
})

const heading = computed(() => {
  const titles = props.task.titles
  if (!titles.length) return '未命名任务'
  return titles.length === 1 ? titles[0] : `${titles[0]} 等 ${titles.length} 条`
})

const percent = computed(() => Math.max(0, Math.min(100, Math.round(props.task.percent || 0))))

const isLocal = computed(() => Boolean((props.task.options as Record<string, unknown>)?.local))

const mediaDir = computed(() => {
  const dir = props.task.options?.media_dir || props.task.options?.out_dir
  return typeof dir === 'string' ? dir : ''
})

const durationText = computed(() => {
  if (!props.task.ended_at) return ''
  const seconds = Math.max(0, Math.round(props.task.ended_at - props.task.created_at))
  return seconds < 60 ? `${seconds}s` : `${Math.floor(seconds / 60)}m ${seconds % 60}s`
})

function fileLabel(file: TaskFile): string {
  if (file.kind === 'video') return `视频 ${file.index ?? 1}`
  if (file.kind === 'image') return `图 ${String(file.index ?? 0).padStart(2, '0')}`
  if (file.kind === 'audio') return '音频'
  return file.kind
}

async function copy(value: string, message: string): Promise<void> {
  const ok = await copyText(value)
  toast(ok ? message : '复制失败', ok ? 'info' : 'error')
}
</script>

<template>
  <article class="task-card card rise">
    <header class="task-head">
      <div class="grow">
        <div class="row wrap task-meta">
          <span class="pill" :class="statusMeta.tone">{{ statusMeta.label }}</span>
          <span v-if="isLocal" class="pill pill-line">本机</span>
          <span class="mono faint">{{ fmtDateTime(task.created_at) }}</span>
          <span v-if="durationText" class="mono faint">用时 {{ durationText }}</span>
        </div>
        <h2 class="task-title ellipsis" :title="heading">{{ heading }}</h2>
      </div>
      <div class="task-actions">
        <button
          v-if="mediaDir"
          type="button"
          class="btn btn-sm"
          title="复制保存目录"
          @click="copy(mediaDir, '保存目录已复制')"
        >
          <AppIcon name="folder" :size="15" />
          目录
        </button>
        <button
          v-if="task.status === 'done' || task.status === 'failed'"
          type="button"
          class="btn btn-sm btn-quiet"
          @click="emit('remove', task.id)"
        >
          清除记录
        </button>
      </div>
    </header>

    <div class="task-progress">
      <div class="progress">
        <div
          class="progress-fill"
          :class="{ 'is-running': task.status === 'running' || task.status === 'queued' }"
          :style="{ width: `${percent}%` }"
        ></div>
      </div>
      <div class="progress-meta mono">
        <span>{{ percent }}%</span>
        <span>
          {{ task.done_files }} / {{ task.planned_files || '—' }} 个文件
        </span>
        <span>
          {{ humanBytes(task.downloaded_bytes) }}
          <template v-if="task.total_bytes"> / {{ humanBytes(task.total_bytes) }}</template>
        </span>
        <span v-if="task.status === 'running'" class="ticking">{{ fmtClock(Date.now() / 1000) }}</span>
      </div>
    </div>

    <div v-if="task.error" class="task-error">
      <AppIcon name="alert" :size="16" />
      <span>{{ task.error }}</span>
    </div>

    <div v-for="note in task.notes" :key="note" class="task-note">
      <AppIcon name="alert" :size="15" />
      <span>{{ note }}</span>
    </div>

    <ul v-if="task.files.length" class="file-list">
      <li v-for="file in task.files" :key="file.key" class="file-row">
        <span class="file-dot" :class="`is-${file.status}`" aria-hidden="true"></span>
        <div class="grow">
          <div class="file-name ellipsis" :title="file.path || file.name">
            <span class="file-kind">{{ fileLabel(file) }}</span>
            {{ file.name }}
          </div>
          <div class="file-meta mono">
            {{ humanBytes(file.bytes) }}
            <template v-if="file.total_bytes"> / {{ humanBytes(file.total_bytes) }}</template>
            <span v-if="file.error" class="file-error"> · {{ file.error }}</span>
          </div>
        </div>
        <button
          v-if="file.path"
          type="button"
          class="btn btn-quiet btn-sm"
          title="复制文件路径"
          @click="copy(file.path, '文件路径已复制')"
        >
          <AppIcon name="copy" :size="13" />
        </button>
        <span v-else-if="file.status === 'running'" class="pill pill-seal">下载中</span>
        <span v-else-if="file.status === 'failed'" class="pill pill-ash">失败</span>
      </li>
    </ul>

    <div v-else-if="task.status === 'queued'" class="task-idle muted">任务已排队，马上开始…</div>

    <footer v-if="mediaDir" class="task-foot">
      <span class="mono ellipsis" :title="mediaDir">{{ mediaDir }}</span>
      <button type="button" class="btn btn-quiet btn-sm" @click="copy(mediaDir, '保存目录已复制')">
        复制
      </button>
    </footer>
  </article>
</template>

<style scoped>
.task-card {
  padding: 20px 22px;
}

.task-card + .task-card {
  margin-top: 14px;
}

.task-head {
  display: flex;
  align-items: flex-start;
  gap: 14px;
}

.task-meta {
  gap: 8px;
  font-size: 11.5px;
}

.task-title {
  margin-top: 6px;
  font-size: 18px;
}

.task-actions {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}

.task-progress {
  margin-top: 16px;
}

.progress-meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px 18px;
  margin-top: 7px;
  color: var(--muted);
  font-size: 11.5px;
}

.ticking {
  color: var(--faint);
}

.task-error,
.task-note {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin-top: 12px;
  padding: 9px 12px;
  border-radius: var(--radius-m);
  font-size: 12.5px;
}

.task-error {
  background: var(--danger-soft);
  color: var(--danger-deep);
}

.task-note {
  background: var(--amber-soft);
  color: var(--amber);
}

.task-error svg,
.task-note svg {
  flex-shrink: 0;
  margin-top: 1px;
}

.file-list {
  display: flex;
  flex-direction: column;
  gap: 2px;
  margin-top: 14px;
  max-height: 320px;
  overflow: auto;
  border: 1px solid var(--line);
  border-radius: var(--radius-m);
  background: var(--surface-2);
}

.file-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 12px;
}

.file-row + .file-row {
  border-top: 1px solid var(--line);
}

.file-dot {
  width: 7px;
  height: 7px;
  flex-shrink: 0;
  border-radius: 50%;
  background: var(--line-strong);
}

.file-dot.is-running {
  background: var(--seal);
  box-shadow: 0 0 0 3px var(--seal-glow);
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

.file-kind {
  margin-right: 5px;
  color: var(--faint);
}

.file-meta {
  margin-top: 1px;
  color: var(--faint);
  font-size: 10.5px;
}

.file-error {
  color: var(--danger-deep);
}

.task-idle {
  margin-top: 14px;
  font-size: 12.5px;
}

.task-foot {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 12px;
  padding-top: 10px;
  border-top: 1px solid var(--line);
  color: var(--faint);
  font-size: 11px;
}

.task-foot .mono {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

@media (max-width: 640px) {
  .task-card {
    padding: 16px;
  }

  .task-head {
    flex-direction: column;
    gap: 10px;
  }

  .task-actions {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(104px, 1fr));
    width: 100%;
    gap: 8px;
  }

  .task-title {
    font-size: 16px;
  }

  .file-list {
    max-height: 260px;
  }

  .progress-meta {
    gap: 4px 14px;
  }
}
</style>
