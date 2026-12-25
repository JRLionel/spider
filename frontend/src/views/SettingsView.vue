<script setup lang="ts">
import { onMounted } from 'vue'
import PlatformLoginPanel from '../components/PlatformLoginPanel.vue'
import { refreshSession, session } from '../stores/session'
import { resetSettings, settings, type ImgMode, type OnlyMode } from '../stores/settings'
import { toast } from '../stores/toast'

const imgModes: Array<{ value: ImgMode; label: string }> = [
  { value: 'jpg', label: 'JPG · 通用' },
  { value: 'raw', label: '原图 · 最大' },
  { value: 'webp', label: 'WebP · 最小' },
]

const onlyOptions: Array<{ value: OnlyMode; label: string }> = [
  { value: 'all', label: '全部媒体' },
  { value: 'video', label: '仅视频' },
  { value: 'audio', label: '仅音频' },
  { value: 'image', label: '仅图片' },
]

function onReset(): void {
  resetSettings()
  toast('下载默认值已恢复')
}

onMounted(() => void refreshSession())
</script>

<template>
  <div class="view settings-view">
    <header class="page-head">
      <div>
        <span class="eyebrow">平台登录 · 默认值 · 运行环境</span>
        <h1 class="page-title">设置</h1>
        <p class="page-sub">
          平台登录会话与下载偏好都保存在当前浏览器本地；下载时再选择要保存到的电脑文件夹。
        </p>
      </div>
    </header>

    <div class="settings-column">
      <PlatformLoginPanel />

      <section class="settings-group">
        <header class="group-head">
          <div>
            <h2 class="group-title">下载默认值</h2>
            <p class="group-desc">会记住在这台浏览器上，下次打开直接沿用。</p>
          </div>
          <button type="button" class="btn btn-sm btn-quiet" @click="onReset">恢复默认</button>
        </header>

        <div class="group-card">
          <label class="setting-row">
            <span class="row-copy">
              <span class="row-label">默认画质</span>
              <span class="row-desc">图集下载时的图片格式</span>
            </span>
            <select v-model="settings.imgMode" class="select row-control">
              <option v-for="mode in imgModes" :key="mode.value" :value="mode.value">
                {{ mode.label }}
              </option>
            </select>
          </label>

          <label class="setting-row">
            <span class="row-copy">
              <span class="row-label">下载范围</span>
              <span class="row-desc">默认抓取的媒体类型</span>
            </span>
            <select v-model="settings.only" class="select row-control">
              <option v-for="opt in onlyOptions" :key="opt.value" :value="opt.value">
                {{ opt.label }}
              </option>
            </select>
          </label>

          <label class="setting-row">
            <span class="row-copy">
              <span class="row-label">图集并发</span>
              <span class="row-desc">同时下载的图片数量（1–16）</span>
            </span>
            <input
              v-model.number="settings.workers"
              class="input row-number mono"
              type="number"
              min="1"
              max="16"
            />
          </label>

          <label class="setting-row">
            <span class="row-copy">
              <span class="row-label">单文件超时</span>
              <span class="row-desc">单位秒（5–900）</span>
            </span>
            <input
              v-model.number="settings.timeout"
              class="input row-number mono"
              type="number"
              min="5"
              max="900"
            />
          </label>

          <label class="setting-row is-inline">
            <span class="row-copy">
              <span class="row-label">下载全部视频编码变体</span>
              <span class="row-desc">关闭时默认只下载第一路</span>
            </span>
            <input v-model="settings.allVideos" class="switch" type="checkbox" />
          </label>
        </div>
      </section>

      <section class="settings-group">
        <header class="group-head">
          <div>
            <h2 class="group-title">语音转写（ASR）</h2>
            <p class="group-desc">
              视频先提取音轨转成 MP3，再调用百炼非实时接口；凭据只从服务端 backend/.env
              读取，不会进入浏览器。
            </p>
          </div>
          <span class="pill" :class="session.asr.enabled ? 'pill-jade' : 'pill-ash'">
            {{ session.asr.enabled ? '可用' : '未启用' }}
          </span>
        </header>

        <div class="group-card">
          <div class="setting-row">
            <span class="row-label">模型</span>
            <span class="row-value mono">{{ session.asr.model || '—' }}</span>
          </div>
          <div class="setting-row">
            <span class="row-label">API Key</span>
            <span class="row-value">{{ session.asr.key_set ? '已配置' : '缺失' }}</span>
          </div>
          <div class="setting-row">
            <span class="row-label">ffmpeg</span>
            <span class="row-value mono">{{ session.asr.ffmpeg || '未找到' }}</span>
          </div>
          <p v-if="!session.asr.enabled" class="row-footnote is-warn">{{ session.asr.reason }}</p>
          <p v-else class="row-footnote">
            在工作台视频结果的「文案」页点「提取视频文案」即可，单次支持 5 分钟以内的视频。
          </p>
        </div>
      </section>

      <section class="settings-group">
        <header class="group-head">
          <div>
            <h2 class="group-title">文案总结（AI）</h2>
            <p class="group-desc">
              把笔记正文或视频转写稿交给百炼的 OpenAI 兼容接口，生成中文要点总结；
              只在你点「总结」时调用，凭据同样只从 backend/.env 读取。
            </p>
          </div>
          <span class="pill" :class="session.summary.enabled ? 'pill-jade' : 'pill-ash'">
            {{ session.summary.enabled ? '可用' : '未启用' }}
          </span>
        </header>

        <div class="group-card">
          <div class="setting-row">
            <span class="row-label">模型</span>
            <span class="row-value mono">{{ session.summary.model || '—' }}</span>
          </div>
          <div class="setting-row">
            <span class="row-label">API Key</span>
            <span class="row-value">{{ session.summary.key_set ? '已配置' : '缺失' }}</span>
          </div>
          <p v-if="!session.summary.enabled" class="row-footnote is-warn">
            {{ session.summary.reason }}
          </p>
          <p v-else class="row-footnote">
            在工作台或解析历史里点「总结」即可；视频需先提取文案。总结会随解析记录一起保存。
          </p>
        </div>
      </section>

      <section class="settings-group">
        <header class="group-head">
          <div>
            <h2 class="group-title">已注册适配器</h2>
            <p class="group-desc">往私有目录放一个 *.py，重启服务后会自动加载。</p>
          </div>
        </header>

        <div class="group-card">
          <div v-for="adapter in session.adapters" :key="adapter.name" class="adapter-row">
            <div class="adapter-head">
              <strong>{{ adapter.label || adapter.name }}</strong>
              <span class="pill pill-line mono">{{ adapter.name }}</span>
              <span class="pill" :class="adapter.login_free ? 'pill-jade' : 'pill-amber'">
                {{ adapter.login_free ? '免登录' : '需登录' }}
              </span>
            </div>
            <p class="adapter-note">{{ adapter.note }}</p>
            <p v-if="adapter.auth_hint" class="adapter-hint">↳ {{ adapter.auth_hint }}</p>
            <p class="adapter-domains mono">{{ adapter.domains.join(' · ') }}</p>
          </div>
          <div v-if="!session.adapters.length" class="setting-row">
            <span class="muted">没有已注册的适配器。</span>
          </div>
        </div>

        <p class="group-foot mono">私有目录：{{ session.userAdapterDir }}</p>
      </section>

      <section class="settings-group">
        <header class="group-head">
          <div>
            <h2 class="group-title">关于 Thunder</h2>
            <p class="group-desc">核心解析与下载零依赖、零费用；语音转写为可选能力。</p>
          </div>
          <span class="pill" :class="session.connected ? 'pill-jade' : 'pill-ash'">
            {{ session.connected ? '服务在线' : '服务离线' }}
          </span>
        </header>

        <div class="group-card">
          <div class="setting-row">
            <span class="row-label">版本</span>
            <span class="row-value mono">v{{ session.version || '—' }}</span>
          </div>
          <div class="setting-row">
            <span class="row-label">Python</span>
            <span class="row-value mono">{{ session.python || '—' }}</span>
          </div>
          <div class="setting-row">
            <span class="row-label">前端构建</span>
            <span class="row-value">{{ session.frontendBuilt ? '已构建' : '开发模式 / 未构建' }}</span>
          </div>
          <div class="setting-row">
            <span class="row-label">静态目录</span>
            <span class="row-value mono">{{ session.dist || '—' }}</span>
          </div>

          <div class="about-boundary">
            <ul class="boundary">
              <li>内置免登录来源：小红书、哔哩哔哩、抖音、Audius、网易云与汽水的公开内容。</li>
              <li>付费或会员内容只按平台公开能力展示，不提供绕过；其他平台可自建适配器。</li>
              <li>视频语音转写为可选能力，需在 backend/.env 配置百炼 API Key；未配置时仍可下载原片。</li>
              <li>平台登录必须由本人完成，会话仅保存在当前浏览器本地，不上传任何凭据。</li>
            </ul>
          </div>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.settings-view {
  max-width: 960px;
}

.settings-column {
  display: flex;
  flex-direction: column;
  gap: 32px;
}

.setting-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 24px;
  min-height: 52px;
  padding: 12px 20px;
}

.setting-row + .setting-row {
  border-top: 1px solid var(--line);
}

.row-copy {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.row-label {
  font-size: 15px;
  font-weight: 500;
  color: var(--ink);
}

.row-desc {
  color: var(--muted);
  font-size: 13px;
  line-height: 1.5;
}

.row-value {
  flex-shrink: 0;
  max-width: 62%;
  color: var(--ink-soft);
  font-size: 14px;
  text-align: right;
  overflow-wrap: anywhere;
}

.row-input {
  width: min(340px, 48%);
  flex-shrink: 0;
}

.row-control {
  width: 180px;
  flex-shrink: 0;
}

.row-number {
  width: 100px;
  flex-shrink: 0;
  text-align: right;
}

.row-footnote {
  margin: 0;
  padding: 12px 20px 14px;
  border-top: 1px solid var(--line);
  color: var(--muted);
  font-size: 13px;
  line-height: 1.55;
}

.row-footnote.is-warn {
  color: var(--amber);
}

/* iOS 风格开关 */
.switch {
  position: relative;
  flex-shrink: 0;
  width: 51px;
  height: 31px;
  margin: 0;
  border: 0;
  border-radius: var(--radius-full);
  background: var(--fill-primary);
  -webkit-appearance: none;
  appearance: none;
  cursor: pointer;
  transition: background var(--dur-mid) var(--ease);
}

.switch::after {
  content: "";
  position: absolute;
  top: 2px;
  left: 2px;
  width: 27px;
  height: 27px;
  border-radius: 50%;
  background: #ffffff;
  box-shadow: 0 2px 4px rgba(0, 0, 0, 0.18);
  transition: transform var(--dur-mid) var(--ease-spring);
}

.switch:checked {
  background: var(--apple-green);
}

.switch:checked::after {
  transform: translateX(20px);
}

.adapter-row {
  padding: 16px 20px;
}

.adapter-row + .adapter-row {
  border-top: 1px solid var(--line);
}

.adapter-head {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.adapter-head strong {
  font-size: 15px;
  font-weight: 600;
}

.adapter-note {
  margin-top: 4px;
  color: var(--muted);
  font-size: 13px;
  line-height: 1.55;
}

.adapter-hint {
  margin-top: 4px;
  color: var(--signal);
  font-size: 13px;
}

.adapter-domains {
  margin-top: 4px;
  color: var(--faint);
  font-size: 12px;
  overflow-wrap: anywhere;
}

.group-foot {
  margin-top: 8px;
  padding: 0 4px;
  color: var(--faint);
  font-size: 12px;
  overflow-wrap: anywhere;
}

.about-boundary {
  padding: 16px 20px 20px;
  border-top: 1px solid var(--line);
}

.boundary {
  display: grid;
  gap: 8px;
  color: var(--muted);
  font-size: 13px;
  line-height: 1.55;
}

.boundary li {
  position: relative;
  padding-left: 16px;
}

.boundary li::before {
  content: "";
  position: absolute;
  top: 0.62em;
  left: 2px;
  width: 4px;
  height: 4px;
  border-radius: 50%;
  background: var(--line-strong);
}

@media (max-width: 960px) {
  .input,
  .select {
    font-size: 16px;
  }
}

@media (max-width: 720px) {
  .settings-view {
    padding-top: 20px;
  }

  .settings-column {
    gap: 28px;
  }

  .setting-row {
    flex-direction: column;
    align-items: stretch;
    gap: 8px;
    padding: 14px 16px;
  }

  .setting-row.is-inline {
    flex-direction: row;
    align-items: center;
  }

  .row-input,
  .row-control,
  .row-number {
    width: 100%;
  }

  .row-number {
    text-align: left;
  }

  .row-value {
    max-width: none;
    text-align: left;
  }

  .row-footnote {
    padding: 12px 16px 14px;
  }

  .adapter-row {
    padding: 14px 16px;
  }

  .about-boundary {
    padding: 14px 16px 16px;
  }
}
</style>
