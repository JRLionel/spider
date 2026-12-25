<script setup lang="ts">
import { session } from '../../stores/session'
</script>

<template>
  <div class="capability-strip">
    <span class="capability-item">
      <i :class="{ 'is-on': session.loggedInPlatforms > 0 }"></i>
      平台登录
      {{
        session.loggedInPlatforms
          ? `${session.loggedInPlatforms} 已登录`
          : session.savedSessions
            ? `${session.savedSessions} 已保存`
            : '未登录'
      }}
    </span>
    <span class="capability-item">
      <i :class="{ 'is-on': session.asr.enabled }"></i>
      语音转写 {{ session.asr.enabled ? '可用' : '未启用' }}
    </span>
    <span class="capability-item">
      <i :class="{ 'is-on': session.summary.enabled }"></i>
      AI 总结 {{ session.summary.enabled ? '可用' : '未启用' }}
    </span>
    <RouterLink to="/settings" class="settings-link">管理设置</RouterLink>
  </div>
</template>

<style scoped>
.capability-strip {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 20px;
  padding: 12px 28px;
  border-top: 1px solid var(--line);
  background: var(--surface);
  color: var(--muted);
  font-size: 13px;
}

.capability-item {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.capability-item i {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--line-strong);
}

.capability-item i.is-on {
  background: var(--apple-green);
  box-shadow: 0 0 0 3px var(--jade-soft);
}

.settings-link {
  margin-left: auto;
  color: var(--signal);
  font-weight: 500;
  transition: color var(--dur-fast) var(--ease);
}

.settings-link:hover {
  color: var(--signal-deep);
  text-decoration: underline;
  text-underline-offset: 3px;
}

@media (max-width: 720px) {
  .capability-strip {
    padding: 12px 16px;
  }

  .settings-link {
    margin-left: 0;
  }
}
</style>
