<script setup lang="ts">
import { computed, toRef } from 'vue'
import AppIcon from '../components/AppIcon.vue'
import ResultCard from '../components/ResultCard.vue'
import EmptyState from '../components/EmptyState.vue'
import CapabilityStrip from '../components/workspace/CapabilityStrip.vue'
import PlatformSelector from '../components/workspace/PlatformSelector.vue'
import { api } from '../api/client'
import { loadCookieMap, session } from '../stores/session'
import { saveParseResults } from '../storage/history'
import { settings, type ImgMode } from '../stores/settings'
import { openDownload } from '../stores/downloadDialog'
import { toast } from '../stores/toast'
import { workspaceState } from '../stores/workspace'
import { extractUrls } from '../utils/format'
import { PLATFORMS, detectPlatform, type PlatformKey } from '../utils/platforms'

const draft = toRef(workspaceState, 'draft')
const engine = toRef(workspaceState, 'engine')
const parsing = toRef(workspaceState, 'parsing')
const results = toRef(workspaceState, 'results')
const summary = toRef(workspaceState, 'summary')
const error = toRef(workspaceState, 'error')

const entries = computed(() => {
  const out: string[] = []
  for (const line of draft.value.split('\n')) {
    const trimmed = line.trim()
    if (!trimmed) continue
    const urls = extractUrls(trimmed)
    if (urls.length) out.push(...urls)
    else out.push(trimmed)
  }
  return out
})

const selectedPlatform = computed(() => PLATFORMS.find((item) => item.key === engine.value))
const detectedPlatform = computed(() => {
  const key = detectPlatform(entries.value[0] || draft.value)
  return PLATFORMS.find((item) => item.key === key)
})
const activePlatform = computed(() => selectedPlatform.value || detectedPlatform.value)
const platformStatus = computed(() => {
  if (selectedPlatform.value) return `已指定 · ${selectedPlatform.value.label}`
  if (detectedPlatform.value) return `已识别 · ${detectedPlatform.value.label}`
  return '自动识别'
})
const pastePlaceholder = computed(
  () => selectedPlatform.value?.placeholder || '粘贴链接或整段分享口令；自动模式可混合多条不同平台链接',
)

const okResults = computed(() => results.value.filter((r) => r.ok))

const summaryState = computed(() => {
  const ok = summary.value?.ok ?? okResults.value.length
  const total = summary.value?.total ?? results.value.length
  if (total && ok === total) return { label: '完成', tone: 'is-ok' }
  return ok ? { label: '部分完成', tone: 'is-warn' } : { label: '未成功', tone: 'is-bad' }
})

const imgModes: Array<{ value: ImgMode; label: string; hint: string }> = [
  { value: 'jpg', label: 'JPG', hint: '统一转 JPEG，通用' },
  { value: 'raw', label: '原图', hint: '原始文件，体积最大' },
  { value: 'webp', label: 'WebP', hint: '体积最小' },
]

function selectPlatform(key: PlatformKey): void {
  engine.value = engine.value === key ? '' : key
}

async function runParse(autoDownload = false): Promise<void> {
  if (!entries.value.length) {
    toast('先贴一条链接或分享口令', 'error')
    return
  }
  parsing.value = true
  error.value = ''
  results.value = []
  summary.value = null
  try {
    const res = await api.parse({
      urls: entries.value,
      engine: engine.value || null,
      img_mode: settings.imgMode,
      cookies: await loadCookieMap(),
    })
    results.value = res.results
    summary.value = res.summary
    try {
      await saveParseResults(res.results)
    } catch {
      /* 浏览器本地存储失败不影响当前展示 */
    }
    if (res.summary.ok === 0) {
      toast('解析完成，但没有成功的结果', 'error')
    } else if (autoDownload) {
      openDownload(res.results.filter((r) => r.ok))
    } else {
      toast(`解析完成：${res.summary.ok}/${res.summary.total} 条成功`)
    }
  } catch (e) {
    error.value = e instanceof Error ? e.message : String(e)
    toast(error.value, 'error')
  } finally {
    parsing.value = false
  }
}

function clearDraft(): void {
  draft.value = ''
  results.value = []
  summary.value = null
  error.value = ''
}
</script>

<template>
  <div class="view workspace-view">
    <header class="workspace-head">
      <div>
        <span class="eyebrow">Thunder Workbench</span>
        <h1 class="page-title">工作台</h1>
        <p class="page-sub">视频与音乐解析，拿回可编辑的文案与原片。</p>
      </div>
      <div class="head-meter" aria-label="服务状态">
        <span class="meter-dot" :class="{ 'is-on': session.connected }"></span>
        <span>本地服务</span>
        <strong>{{ session.connected ? '已连接' : '离线' }}</strong>
      </div>
    </header>

    <section class="capture-console">
      <div class="console-grid">
        <PlatformSelector
          :selected-key="(selectedPlatform?.key as PlatformKey | undefined) || ''"
          :detected-key="(detectedPlatform?.key as PlatformKey | undefined) || ''"
          :status="platformStatus"
          @select="selectPlatform"
          @auto="engine = ''"
        />

        <div class="link-bay">
          <div class="bay-head">
            <div class="step-title"><span>02</span>贴入链接</div>
            <span v-if="entries.length" class="paste-count">{{ entries.length }} 条待解析</span>
            <span v-else class="link-ready">等待输入</span>
          </div>
          <textarea
            v-model="draft"
            class="paste-area"
            rows="6"
            spellcheck="false"
            :placeholder="pastePlaceholder"
            @keydown.meta.enter.prevent="runParse(false)"
            @keydown.ctrl.enter.prevent="runParse(false)"
          ></textarea>
          <div class="link-foot">
            <button v-if="draft" type="button" class="text-action" @click="clearDraft">清空输入</button>
          </div>
        </div>
      </div>

      <div class="console-command">
        <div class="option-block">
          <span class="option-label">图片画质</span>
          <div class="quality-switch" role="group" aria-label="图片画质">
            <button
              v-for="mode in imgModes"
              :key="mode.value"
              type="button"
              :class="{ 'is-active': settings.imgMode === mode.value }"
              :title="mode.hint"
              @click="settings.imgMode = mode.value"
            >
              {{ mode.label }}
            </button>
          </div>
        </div>

        <div class="command-actions">
          <button
            type="button"
            class="btn btn-primary"
            :disabled="parsing || !draft.trim()"
            @click="runParse(false)"
          >
            <AppIcon name="spark" :size="16" />
            {{ parsing ? '解析中…' : '开始解析' }}
          </button>
          <button
            type="button"
            class="btn"
            :disabled="parsing || !draft.trim()"
            @click="runParse(true)"
          >
            <AppIcon name="download" :size="16" />
            解析并下载
          </button>
        </div>
      </div>

      <CapabilityStrip />
    </section>

    <div v-if="error" class="error-box">
      <AppIcon name="alert" :size="18" />
      <div class="grow">
        <strong>请求没有完成</strong>
        <p>{{ error }}</p>
      </div>
      <button type="button" class="btn btn-sm" @click="runParse(false)">重试</button>
    </div>

    <template v-if="!results.length && !parsing">
      <EmptyState
        title="等待解析结果"
        :text="activePlatform ? `来源 · ${activePlatform.label}` : '来源 · 自动识别'"
        icon="clipboard"
      />
    </template>

    <template v-else-if="parsing">
      <div class="loading-list">
        <div v-for="n in 2" :key="n" class="loading-card card">
          <div class="skeleton loading-cover"></div>
          <div class="loading-lines">
            <div class="skeleton" style="width: 34%; height: 14px"></div>
            <div class="skeleton" style="width: 72%; height: 20px"></div>
            <div class="skeleton" style="width: 48%; height: 12px"></div>
          </div>
        </div>
      </div>
    </template>

    <template v-else>
      <div class="summary-bar">
        <div class="summary-text">
          <span class="summary-mark" :class="summaryState.tone">{{ summaryState.label }}</span>
          成功 <strong class="num">{{ summary?.ok ?? 0 }}</strong> / {{ summary?.total ?? results.length }}
          条
          <span class="muted">· 用时 {{ summary?.elapsed ?? 0 }}s</span>
        </div>
        <div class="row wrap">
          <button
            v-if="okResults.length > 1"
            type="button"
            class="btn btn-sm btn-primary"
            @click="openDownload(okResults)"
          >
            <AppIcon name="download" :size="15" />
            全部下载
          </button>
          <button type="button" class="btn btn-sm" @click="runParse(false)">
            <AppIcon name="refresh" :size="15" />
            重新解析
          </button>
        </div>
      </div>

      <ResultCard
        v-for="(item, index) in results"
        :key="index"
        :result="item"
        :index="index + 1"
        :style="{ '--i': index }"
        @download="(r) => openDownload([r])"
        @extract-audio="(r) => openDownload([r], 'audio')"
      />
    </template>
  </div>
</template>

<style scoped>
.workspace-view {
  padding-top: 40px;
}

.workspace-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 24px;
  margin-bottom: 24px;
}

.workspace-head .page-title {
  margin-top: 4px;
  font-size: 34px;
  font-weight: 700;
  letter-spacing: -0.025em;
  line-height: 1.12;
}

.workspace-head .page-sub {
  margin-top: 8px;
  font-size: 15px;
}

.head-meter {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
  height: 36px;
  padding: 0 14px;
  border: 1px solid var(--line);
  border-radius: var(--radius-full);
  background: var(--surface);
  box-shadow: var(--shadow-card);
  font-size: 13px;
  color: var(--muted);
}

.head-meter strong {
  color: var(--ink);
  font-weight: 600;
}

.meter-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--ash);
}

.meter-dot.is-on {
  background: var(--apple-green);
  box-shadow: 0 0 0 3px var(--jade-soft);
}

.capture-console {
  overflow: hidden;
  border: 1px solid var(--line);
  border-radius: var(--radius-xl);
  background: var(--surface);
  box-shadow: var(--shadow-card);
}

.console-grid {
  display: grid;
  grid-template-columns: minmax(340px, 0.95fr) minmax(0, 1.05fr);
}

.link-bay {
  display: flex;
  flex-direction: column;
  min-width: 0;
  padding: 24px 28px;
}

.bay-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  min-height: 28px;
  margin-bottom: 16px;
}

.step-title {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 15px;
  font-weight: 600;
  color: var(--ink);
}

.step-title span {
  display: grid;
  place-items: center;
  width: 24px;
  height: 24px;
  border-radius: var(--radius-sm);
  background: var(--signal-soft);
  color: var(--signal-deep);
  font-family: var(--font-mono);
  font-size: 11px;
  font-weight: 600;
}

.paste-count,
.link-ready {
  font-size: 13px;
}

.paste-count {
  color: var(--signal);
  font-weight: 500;
}

.link-ready {
  color: var(--faint);
}

.paste-area {
  display: block;
  flex: 1;
  width: 100%;
  min-height: 176px;
  padding: 14px 16px;
  border: 1px solid transparent;
  border-radius: var(--radius-md);
  background: var(--fill-secondary);
  font-family: var(--font-body);
  font-size: 15px;
  line-height: 1.6;
  resize: vertical;
  transition:
    border-color var(--dur-fast) var(--ease),
    box-shadow var(--dur-fast) var(--ease),
    background var(--dur-fast) var(--ease);
}

.paste-area::placeholder {
  color: var(--faint);
}

.paste-area:hover {
  background: var(--fill-primary);
}

.paste-area:focus {
  outline: none;
  background: var(--bg-primary);
  border-color: var(--signal);
  box-shadow: 0 0 0 3px var(--signal-glow);
}

.link-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  min-height: 26px;
  margin-top: 8px;
}

.text-action {
  margin-left: auto;
  padding: 2px 0;
  border: 0;
  background: transparent;
  color: var(--signal);
  font-size: 13px;
  cursor: pointer;
}

.text-action:hover {
  color: var(--signal-deep);
  text-decoration: underline;
}

.console-command {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 16px 28px;
  border-top: 1px solid var(--line);
  background: var(--surface);
}

.option-block {
  display: flex;
  align-items: center;
  gap: 12px;
}

.option-label {
  color: var(--muted);
  font-size: 13px;
  font-weight: 500;
}

.quality-switch {
  display: inline-flex;
  padding: 2px;
  border-radius: 10px;
  background: var(--fill-secondary);
}

.quality-switch button {
  height: 30px;
  padding: 0 14px;
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--muted);
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition:
    background var(--dur-fast) var(--ease),
    color var(--dur-fast) var(--ease),
    box-shadow var(--dur-fast) var(--ease);
}

.quality-switch button:hover {
  color: var(--ink);
}

.quality-switch button.is-active {
  background: var(--segment-active-bg);
  color: var(--ink);
  font-weight: 600;
  box-shadow: var(--shadow-card);
}

.command-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.console-command .btn {
  height: 40px;
  padding: 0 20px;
}

.error-box {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  margin-top: 16px;
  padding: 14px 16px;
  border: 1px solid transparent;
  border-radius: var(--radius-md);
  background: var(--danger-soft);
  color: var(--danger-deep);
}

.error-box svg {
  flex-shrink: 0;
  margin-top: 2px;
}

.error-box strong {
  font-size: 14px;
}

.error-box p {
  margin-top: 3px;
  font-size: 13px;
}

.summary-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px;
  margin: 32px 0 16px;
  padding: 0 4px;
}

.summary-text {
  display: flex;
  align-items: baseline;
  gap: 6px;
  font-size: 14px;
  color: var(--muted);
}

.summary-text strong {
  font-size: 18px;
  font-weight: 600;
  color: var(--ink);
}

.summary-mark {
  margin-right: 6px;
  padding: 3px 10px;
  border-radius: var(--radius-full);
  font-size: 12px;
  font-weight: 500;
}

.summary-mark.is-ok {
  background: var(--jade-soft);
  color: var(--jade);
}

.summary-mark.is-warn {
  background: var(--amber-soft);
  color: var(--amber);
}

.summary-mark.is-bad {
  background: var(--danger-soft);
  color: var(--danger-deep);
}

.loading-list {
  margin-top: 24px;
}

.loading-card {
  display: flex;
  gap: 20px;
  padding: 20px;
}

.loading-card + .loading-card {
  margin-top: 12px;
}

.loading-cover {
  width: 140px;
  height: 102px;
  flex-shrink: 0;
  border-radius: 12px;
}

.loading-lines {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 12px;
  padding-top: 4px;
}

@media (max-width: 1080px) {
  .console-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 960px) {
  .workspace-view {
    padding-top: 20px;
  }

  .workspace-head {
    align-items: flex-start;
  }

  .workspace-head .page-title {
    font-size: 30px;
  }
}

@media (max-width: 720px) {
  .workspace-head {
    flex-direction: column;
    gap: 12px;
  }

  .head-meter {
    display: none;
  }

  .link-bay {
    padding: 20px 16px;
  }

  .console-command {
    align-items: stretch;
    flex-direction: column;
    padding: 16px;
  }

  .option-block {
    justify-content: space-between;
  }

  .command-actions {
    display: grid;
    grid-template-columns: 1fr 1fr;
  }
}

@media (max-width: 440px) {
  .command-actions {
    grid-template-columns: 1fr;
  }
}
</style>
