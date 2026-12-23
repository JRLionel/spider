<script setup lang="ts">
import { computed, toRef } from 'vue'
import AppIcon from '../components/AppIcon.vue'
import ResultCard from '../components/ResultCard.vue'
import EmptyState from '../components/EmptyState.vue'
import { api } from '../api/client'
import { session } from '../stores/session'
import { settings, type ImgMode } from '../stores/settings'
import { openDownload } from '../stores/downloadDialog'
import { toast } from '../stores/toast'
import { workspaceState } from '../stores/workspace'
import { extractUrls } from '../utils/format'

type PlatformKey = 'xhs' | 'bilibili' | 'douyin' | 'netease' | 'soda'

interface PlatformOption {
  key: PlatformKey
  label: string
  kind: '视频笔记' | '音乐'
  mark: string
  color: string
  placeholder: string
}

const platforms: PlatformOption[] = [
  {
    key: 'bilibili',
    label: 'B站',
    kind: '视频笔记',
    mark: 'B',
    color: '#2798cf',
    placeholder: '粘贴 B站视频链接或 BV 号链接',
  },
  {
    key: 'douyin',
    label: '抖音',
    kind: '视频笔记',
    mark: '抖',
    color: '#168f8b',
    placeholder: '粘贴抖音链接或整段分享口令',
  },
  {
    key: 'xhs',
    label: '小红书',
    kind: '视频笔记',
    mark: '小',
    color: '#e34b58',
    placeholder: '粘贴小红书链接或整段分享口令',
  },
  {
    key: 'netease',
    label: '网易云音乐',
    kind: '音乐',
    mark: '云',
    color: '#d84242',
    placeholder: '粘贴网易云单曲链接或分享口令',
  },
  {
    key: 'soda',
    label: '汽水音乐',
    kind: '音乐',
    mark: '汽',
    color: '#21a999',
    placeholder: '粘贴汽水音乐链接或分享口令',
  },
]

const platformGroups = [
  { label: '视频笔记', items: platforms.filter((item) => item.kind === '视频笔记') },
  { label: '音乐', items: platforms.filter((item) => item.kind === '音乐') },
]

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

function matchesHost(host: string, domain: string): boolean {
  return host === domain || host.endsWith(`.${domain}`)
}

function detectPlatform(text: string): PlatformKey | '' {
  const link = extractUrls(text)[0] || text
  let host = ''
  let path = ''
  try {
    const parsed = new URL(link)
    host = parsed.hostname.toLowerCase()
    path = parsed.pathname.toLowerCase()
  } catch {
    return ''
  }
  if (
    matchesHost(host, 'qishui.douyin.com') ||
    matchesHost(host, 'music.douyin.com') ||
    matchesHost(host, 'qishui.com')
  ) {
    return 'soda'
  }
  if (matchesHost(host, 'douyin.com') && path.includes('qishui')) return 'soda'
  if (
    matchesHost(host, 'xhslink.com') ||
    matchesHost(host, 'xhslink.cn') ||
    matchesHost(host, 'xhsurl.com') ||
    matchesHost(host, 'xhsurl.cn') ||
    matchesHost(host, 'xiaohongshu.com') ||
    matchesHost(host, 'rednote.com')
  ) {
    return 'xhs'
  }
  if (
    matchesHost(host, 'b23.tv') ||
    matchesHost(host, 'bili2233.cn') ||
    matchesHost(host, 'bili.im') ||
    matchesHost(host, 'bilibili.com')
  ) {
    return 'bilibili'
  }
  if (matchesHost(host, '163cn.tv') || matchesHost(host, 'music.163.com')) return 'netease'
  if (matchesHost(host, 'douyin.com') || matchesHost(host, 'iesdouyin.com')) return 'douyin'
  return ''
}

const selectedPlatform = computed(() => platforms.find((item) => item.key === engine.value))
const detectedPlatform = computed(() => {
  const key = detectPlatform(entries.value[0] || draft.value)
  return platforms.find((item) => item.key === key)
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
    })
    results.value = res.results
    summary.value = res.summary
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
        <span class="eyebrow">LOCAL CAPTURE DESK</span>
        <h1 class="page-title">工作台</h1>
        <p class="page-sub">视频笔记与音乐来源</p>
      </div>
      <div class="head-meter" aria-label="服务状态">
        <span class="meter-dot" :class="{ 'is-on': session.connected }"></span>
        <span>LOCAL</span>
        <strong>{{ session.connected ? 'READY' : 'OFFLINE' }}</strong>
      </div>
    </header>

    <section class="capture-console">
      <div class="console-grid">
        <div class="source-bay">
          <div class="bay-head">
            <div class="step-title"><span>01</span>选择来源</div>
            <button
              type="button"
              class="auto-switch"
              :class="{ 'is-active': !selectedPlatform }"
              :aria-pressed="!selectedPlatform"
              @click="engine = ''"
            >
              <span class="auto-light"></span>
              {{ platformStatus }}
            </button>
          </div>

          <div class="platform-groups">
            <section v-for="group in platformGroups" :key="group.label" class="platform-group">
              <div class="group-label">{{ group.label }}</div>
              <div class="channel-row">
                <button
                  v-for="item in group.items"
                  :key="item.key"
                  type="button"
                  class="platform-channel"
                  :class="{
                    'is-selected': selectedPlatform?.key === item.key,
                    'is-detected': !selectedPlatform && detectedPlatform?.key === item.key,
                  }"
                  :style="{ '--channel': item.color }"
                  :aria-pressed="selectedPlatform?.key === item.key"
                  @click="selectPlatform(item.key)"
                >
                  <span class="channel-mark">{{ item.mark }}</span>
                  <span class="channel-copy">
                    <strong>{{ item.label }}</strong>
                    <small>{{ item.kind }}</small>
                  </span>
                  <span class="channel-light" aria-hidden="true"></span>
                </button>
              </div>
            </section>
          </div>
        </div>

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
            class="btn btn-ghost"
            :disabled="parsing || !draft.trim()"
            @click="runParse(true)"
          >
            <AppIcon name="download" :size="16" />
            解析并下载
          </button>
        </div>
      </div>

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
      />
    </template>
  </div>
</template>

<style scoped>
.workspace-view {
  padding-top: 30px;
}

.workspace-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 24px;
  margin-bottom: 22px;
}

.workspace-head .page-title {
  margin-top: 7px;
  font-size: 28px;
  font-weight: 800;
  line-height: 1.18;
}

.workspace-head .page-sub {
  margin-top: 7px;
}

.head-meter {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
  padding: 8px 11px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-m);
  background: var(--surface);
  font-family: var(--font-mono);
  font-size: 10.5px;
  color: var(--muted);
}

.head-meter strong {
  color: var(--ink);
  font-weight: 700;
}

.meter-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--ash);
}

.meter-dot.is-on {
  background: var(--jade);
  box-shadow: 0 0 0 3px var(--jade-soft);
}

.capture-console {
  overflow: hidden;
  border: 1px solid var(--ink);
  border-radius: var(--radius-l);
  background: var(--surface);
  box-shadow: 8px 8px 0 rgba(21, 32, 28, 0.08);
}

.console-grid {
  display: grid;
  grid-template-columns: minmax(340px, 0.92fr) minmax(0, 1.08fr);
}

.source-bay,
.link-bay {
  min-width: 0;
  padding: 20px 22px;
}

.source-bay {
  border-right: 1px solid var(--line-strong);
  background: var(--surface-2);
}

.bay-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  min-height: 28px;
  margin-bottom: 14px;
}

.step-title {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  font-weight: 700;
  color: var(--ink);
}

.step-title span {
  display: grid;
  place-items: center;
  width: 24px;
  height: 24px;
  border-radius: 5px;
  background: var(--ink);
  color: #f7faf7;
  font-family: var(--font-mono);
  font-size: 10px;
}

.auto-switch {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 7px;
  border: 1px solid transparent;
  border-radius: 5px;
  background: transparent;
  color: var(--muted);
  font-size: 11px;
  cursor: pointer;
}

.auto-switch:hover,
.auto-switch.is-active {
  border-color: var(--line-strong);
  background: var(--surface);
  color: var(--ink);
}

.auto-light {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--signal);
}

.platform-groups {
  display: flex;
  flex-direction: column;
  gap: 13px;
}

.group-label {
  margin-bottom: 6px;
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 600;
  color: var(--faint);
}

.channel-row {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 7px;
}

.platform-channel {
  position: relative;
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  min-height: 54px;
  padding: 8px 9px;
  overflow: hidden;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-m);
  background: var(--surface);
  color: var(--ink);
  text-align: left;
  cursor: pointer;
  transition:
    transform 0.16s var(--ease),
    border-color 0.16s var(--ease),
    background 0.16s var(--ease),
    color 0.16s var(--ease);
}

.platform-channel:hover {
  transform: translateY(-1px);
  border-color: var(--channel);
}

.platform-channel.is-detected {
  border-color: var(--channel);
  box-shadow: inset 0 -2px 0 var(--channel);
}

.platform-channel.is-selected {
  border-color: var(--channel);
  background: var(--ink);
  color: #f7faf7;
  box-shadow: inset 4px 0 0 var(--channel), 0 8px 18px -14px var(--ink);
}

.channel-mark {
  display: grid;
  place-items: center;
  flex-shrink: 0;
  width: 26px;
  height: 26px;
  border-radius: 5px;
  background: var(--paper-deep);
  color: var(--channel);
  font-family: var(--font-display);
  font-size: 14px;
  font-weight: 800;
}

.platform-channel.is-selected .channel-mark {
  background: var(--channel);
  color: #fff;
}

.channel-copy {
  display: flex;
  flex-direction: column;
  min-width: 0;
  line-height: 1.25;
}

.channel-copy strong {
  overflow: hidden;
  font-size: 12px;
  font-weight: 700;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.channel-copy small {
  margin-top: 2px;
  color: var(--faint);
  font-size: 9.5px;
}

.platform-channel.is-selected .channel-copy small {
  color: #aebbb5;
}

.channel-light {
  position: absolute;
  top: 7px;
  right: 7px;
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: var(--line-strong);
}

.platform-channel.is-detected .channel-light {
  background: var(--channel);
  box-shadow: 0 0 0 3px color-mix(in srgb, var(--channel) 18%, transparent);
}

.platform-channel.is-selected .channel-light {
  background: var(--channel);
}

.link-bay {
  display: flex;
  flex-direction: column;
}

.paste-count,
.link-ready {
  font-family: var(--font-mono);
  font-size: 10.5px;
}

.paste-count {
  color: var(--signal-deep);
}

.link-ready {
  color: var(--faint);
}

.paste-area {
  display: block;
  flex: 1;
  width: 100%;
  min-height: 178px;
  padding: 14px 15px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-m);
  background:
    linear-gradient(var(--line-soft) 1px, transparent 1px),
    var(--surface);
  background-size: 100% 32px;
  font-family: var(--font-body);
  font-size: 15px;
  line-height: 2.13;
  resize: vertical;
}

.paste-area::placeholder {
  color: var(--faint);
}

.paste-area:focus {
  outline: none;
  border-color: var(--signal);
  box-shadow: 0 0 0 3px var(--signal-glow);
}

.link-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  min-height: 26px;
  margin-top: 7px;
}

.text-action {
  margin-left: auto;
  padding: 2px 0;
  border: 0;
  background: transparent;
  color: var(--muted);
  font-size: 11.5px;
  text-decoration: underline;
  text-underline-offset: 3px;
  cursor: pointer;
}

.text-action:hover {
  color: var(--signal-deep);
}

.console-command {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 18px;
  padding: 13px 22px;
  border-top: 1px solid var(--line-strong);
  background: var(--ink);
}

.option-block {
  display: flex;
  align-items: center;
  gap: 10px;
}

.option-label {
  color: #aebbb5;
  font-size: 11.5px;
}

.quality-switch {
  display: inline-flex;
  padding: 2px;
  border: 1px solid #40504a;
  border-radius: var(--radius-m);
  background: var(--nav-surface);
}

.quality-switch button {
  padding: 5px 10px;
  border: 0;
  border-radius: 4px;
  background: transparent;
  color: #aebbb5;
  font-size: 11.5px;
  cursor: pointer;
}

.quality-switch button.is-active {
  background: #f2f7f3;
  color: var(--ink);
  font-weight: 700;
}

.command-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.console-command .btn-ghost {
  border-color: #56665f;
  color: #f2f7f3;
}

.console-command .btn-ghost:hover {
  border-color: #f2f7f3;
  background: #26342f;
}

.capability-strip {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 18px;
  padding: 9px 22px;
  border-top: 1px solid var(--line);
  background: var(--surface-2);
  color: var(--muted);
  font-size: 11px;
}

.capability-item {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.capability-item i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--ash);
}

.capability-item i.is-on {
  background: var(--jade);
  box-shadow: 0 0 0 2px var(--jade-soft);
}

.settings-link {
  margin-left: auto;
  color: var(--signal-deep);
  text-decoration: underline;
  text-underline-offset: 3px;
}

.error-box {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  margin-top: 16px;
  padding: 14px 16px;
  border: 1px solid rgba(255, 90, 54, 0.35);
  border-radius: var(--radius-m);
  background: var(--signal-soft);
  color: var(--signal-deep);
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
  margin: 28px 0 14px;
  padding: 11px 15px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-m);
  background: var(--surface);
}

.summary-text {
  display: flex;
  align-items: baseline;
  gap: 6px;
  font-size: 13.5px;
  color: var(--muted);
}

.summary-text strong {
  font-size: 17px;
  color: var(--ink);
}

.summary-mark {
  margin-right: 6px;
  padding: 1px 7px;
  border-radius: 4px;
  font-size: 11px;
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
  background: var(--signal-soft);
  color: var(--signal-deep);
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
  border-radius: var(--radius-m);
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

  .source-bay {
    border-right: 0;
    border-bottom: 1px solid var(--line-strong);
  }

  .platform-groups {
    display: grid;
    grid-template-columns: minmax(0, 1.5fr) minmax(0, 1fr);
    gap: 16px;
  }

  .channel-row {
    grid-template-columns: repeat(auto-fit, minmax(118px, 1fr));
  }
}

@media (max-width: 960px) {
  .workspace-view {
    padding-top: 18px;
  }

  .workspace-head {
    align-items: flex-start;
  }

  .workspace-head .page-title {
    font-size: 28px;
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

  .source-bay,
  .link-bay {
    padding: 16px;
  }

  .platform-groups {
    grid-template-columns: 1fr;
  }

  .channel-row {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .console-command {
    align-items: stretch;
    flex-direction: column;
    padding: 13px 16px;
  }

  .option-block {
    justify-content: space-between;
  }

  .command-actions {
    display: grid;
    grid-template-columns: 1fr 1fr;
  }

  .capability-strip {
    padding: 9px 16px;
  }

  .settings-link {
    margin-left: 0;
  }
}

@media (max-width: 440px) {
  .channel-row {
    grid-template-columns: 1fr;
  }

  .platform-channel {
    min-height: 50px;
  }

  .command-actions {
    grid-template-columns: 1fr;
  }
}
</style>
