<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import AppIcon from '../components/AppIcon.vue'
import TaskCard from '../components/TaskCard.vue'
import EmptyState from '../components/EmptyState.vue'
import { loadTasks, removeTask, taskState } from '../stores/tasks'
import { toast } from '../stores/toast'

const refreshing = ref(false)

const counts = computed(() => {
  let running = 0
  let done = 0
  let failed = 0
  for (const task of taskState.items) {
    if (task.status === 'running' || task.status === 'queued') running += 1
    else if (task.status === 'done') done += 1
    else failed += 1
  }
  return { running, done, failed }
})

async function refresh(): Promise<void> {
  refreshing.value = true
  await loadTasks()
  refreshing.value = false
}

async function onRemove(id: string): Promise<void> {
  try {
    await removeTask(id)
    toast('任务记录已清除')
  } catch (e) {
    toast(e instanceof Error ? e.message : String(e), 'error')
  }
}

onMounted(() => void refresh())
</script>

<template>
  <div class="view">
    <header class="page-head">
      <div>
        <span class="eyebrow">任务 · 进度 · 落盘</span>
        <h1 class="page-title">下载任务</h1>
        <p class="page-sub">
          文件由当前浏览器直接写入你选择的电脑文件夹；下载期间请保持页面打开，页面关闭会中断进行中的本机下载。
        </p>
      </div>
      <div class="page-head-actions">
        <button type="button" class="btn" :disabled="refreshing" @click="refresh">
          <AppIcon name="refresh" :size="16" />
          {{ refreshing ? '刷新中…' : '刷新' }}
        </button>
      </div>
    </header>

    <div class="stat-strip">
      <span class="stat-item">
        <b class="num">{{ counts.running }}</b>
        <em>进行中</em>
      </span>
      <span class="stat-item">
        <b class="num">{{ counts.done }}</b>
        <em>已完成</em>
      </span>
      <span class="stat-item">
        <b class="num">{{ counts.failed }}</b>
        <em>失败</em>
      </span>
      <span class="stat-item">
        <b class="num">{{ taskState.items.length }}</b>
        <em>总记录</em>
      </span>
    </div>

    <div v-if="taskState.error" class="banner">
      <AppIcon name="alert" :size="16" />
      <span>{{ taskState.error }}</span>
      <button type="button" class="btn btn-sm" @click="refresh">重试</button>
    </div>

    <div v-if="taskState.loading && !taskState.items.length" class="loading-list">
      <div v-for="n in 2" :key="n" class="card loading-card">
        <div class="skeleton" style="width: 26%; height: 14px"></div>
        <div class="skeleton" style="width: 62%; height: 22px; margin-top: 12px"></div>
        <div class="skeleton" style="width: 100%; height: 8px; margin-top: 18px"></div>
      </div>
    </div>

    <template v-else-if="taskState.items.length">
      <TaskCard
        v-for="(task, idx) in taskState.items"
        :key="task.id"
        :task="task"
        :style="{ '--i': idx }"
        @remove="onRemove"
      />
    </template>

    <EmptyState
      v-else
      title="还没有下载任务"
      text="回到工作台解析一条链接，点「下载」或「全部下载」，任务就会出现在这里。"
      icon="download"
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
  margin-bottom: 20px;
}

.stat-item {
  display: flex;
  align-items: baseline;
  gap: 7px;
  padding: 9px 16px;
  border: 1px solid var(--line);
  border-radius: 999px;
  background: var(--surface-2);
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

.loading-list {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.loading-card {
  padding: 22px;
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

  .loading-card {
    padding: 16px;
  }
}
</style>
