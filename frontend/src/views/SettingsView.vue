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
  <div class="view">
    <header class="page-head">
      <div>
        <span class="eyebrow">平台登录 · 默认值 · 运行环境</span>
        <h1 class="page-title">设置</h1>
        <p class="page-sub">
          平台登录会话只保存在运行服务的这台电脑上；界面只展示账号状态和脱敏摘要。
        </p>
      </div>
    </header>

    <div class="settings-grid">
      <PlatformLoginPanel />

      <section class="card card-pad">
        <div class="card-head">
          <div>
            <h2 class="card-title">下载默认值</h2>
            <p class="card-desc">会记住在这台浏览器上，下次打开直接沿用。</p>
          </div>
          <button type="button" class="btn btn-quiet btn-sm" @click="onReset">恢复默认</button>
        </div>

        <div class="defaults-form">
          <label class="field span-2">
            <span class="field-label">保存目录</span>
            <input v-model="settings.outDir" class="input mono" spellcheck="false" />
          </label>
          <label class="field">
            <span class="field-label">默认画质</span>
            <select v-model="settings.imgMode" class="select">
              <option v-for="mode in imgModes" :key="mode.value" :value="mode.value">
                {{ mode.label }}
              </option>
            </select>
          </label>
          <label class="field">
            <span class="field-label">下载范围</span>
            <select v-model="settings.only" class="select">
              <option v-for="opt in onlyOptions" :key="opt.value" :value="opt.value">
                {{ opt.label }}
              </option>
            </select>
          </label>
          <label class="field">
            <span class="field-label">图集并发</span>
            <input v-model.number="settings.workers" class="input mono" type="number" min="1" max="16" />
          </label>
          <label class="field">
            <span class="field-label">单文件超时（秒）</span>
            <input v-model.number="settings.timeout" class="input mono" type="number" min="5" max="900" />
          </label>
          <label class="checkbox span-2">
            <input v-model="settings.allVideos" type="checkbox" />
            默认下载全部视频编码变体
          </label>
        </div>
      </section>

      <section class="card card-pad">
        <div class="card-head">
          <div>
            <h2 class="card-title">语音转写（ASR）</h2>
            <p class="card-desc">
              视频先提取音轨转成 MP3，再调用百炼非实时接口；凭据只从服务端
              backend/.env 读取，不会进入浏览器。
            </p>
          </div>
          <span class="pill" :class="session.asr.enabled ? 'pill-jade' : 'pill-ash'">
            {{ session.asr.enabled ? '可用' : '未启用' }}
          </span>
        </div>

        <dl class="about-grid asr-grid">
          <div><dt>模型</dt><dd class="mono">{{ session.asr.model || '—' }}</dd></div>
          <div><dt>API Key</dt><dd>{{ session.asr.key_set ? '已配置' : '缺失' }}</dd></div>
          <div><dt>ffmpeg</dt><dd class="mono about-path">{{ session.asr.ffmpeg || '未找到' }}</dd></div>
        </dl>

        <p v-if="!session.asr.enabled" class="asr-reason">{{ session.asr.reason }}</p>
        <p v-else class="muted asr-note">
          在工作台视频结果的「文案」页点「提取视频文案」即可，单次支持 5 分钟以内的视频。
        </p>
      </section>

      <section class="card card-pad">
        <div class="card-head">
          <div>
            <h2 class="card-title">文案总结（AI）</h2>
            <p class="card-desc">
              把笔记正文或视频转写稿交给百炼的 OpenAI 兼容接口，生成中文要点总结；
              只在你点「总结」时调用，凭据同样只从 backend/.env 读取。
            </p>
          </div>
          <span class="pill" :class="session.summary.enabled ? 'pill-jade' : 'pill-ash'">
            {{ session.summary.enabled ? '可用' : '未启用' }}
          </span>
        </div>

        <dl class="about-grid asr-grid">
          <div><dt>模型</dt><dd class="mono">{{ session.summary.model || '—' }}</dd></div>
          <div><dt>API Key</dt><dd>{{ session.summary.key_set ? '已配置' : '缺失' }}</dd></div>
        </dl>

        <p v-if="!session.summary.enabled" class="asr-reason">{{ session.summary.reason }}</p>
        <p v-else class="muted asr-note">
          在工作台或解析历史里点「总结」即可；视频需先提取文案。总结会随解析记录一起保存。
        </p>
      </section>

      <section class="card card-pad">
        <div class="card-head">
          <div>
            <h2 class="card-title">已注册适配器</h2>
            <p class="card-desc">往私有目录放一个 *.py，重启服务后会自动加载。</p>
          </div>
        </div>

        <ul class="adapter-list">
          <li v-for="adapter in session.adapters" :key="adapter.name" class="adapter">
            <div class="row wrap">
              <strong>{{ adapter.label || adapter.name }}</strong>
              <span class="pill pill-line mono">{{ adapter.name }}</span>
              <span class="pill" :class="adapter.login_free ? 'pill-jade' : 'pill-amber'">
                {{ adapter.login_free ? '免登录' : '需登录' }}
              </span>
            </div>
            <p class="adapter-note">{{ adapter.note }}</p>
            <p v-if="adapter.auth_hint" class="adapter-hint">↳ {{ adapter.auth_hint }}</p>
            <p class="adapter-domains mono">{{ adapter.domains.join(' · ') }}</p>
          </li>
          <li v-if="!session.adapters.length" class="muted">没有已注册的适配器。</li>
        </ul>

        <p class="mono faint user-dir">私有目录：{{ session.userAdapterDir }}</p>
      </section>

      <section class="card card-pad about-card">
        <div class="card-head">
          <div>
            <h2 class="card-title">关于文案捕手</h2>
            <p class="card-desc">核心解析与下载零依赖、零费用；语音转写为可选能力。</p>
          </div>
          <span class="pill" :class="session.connected ? 'pill-jade' : 'pill-ash'">
            {{ session.connected ? '服务在线' : '服务离线' }}
          </span>
        </div>

        <dl class="about-grid">
          <div><dt>版本</dt><dd class="mono">v{{ session.version || '—' }}</dd></div>
          <div><dt>Python</dt><dd class="mono">{{ session.python || '—' }}</dd></div>
          <div><dt>前端构建</dt><dd>{{ session.frontendBuilt ? '已构建' : '开发模式 / 未构建' }}</dd></div>
          <div><dt>静态目录</dt><dd class="mono about-path">{{ session.dist || '—' }}</dd></div>
        </dl>

        <ul class="boundary">
          <li>内置免登录来源：小红书、哔哩哔哩、抖音、Audius、网易云与汽水的公开内容。</li>
          <li>付费或会员内容只按平台公开能力展示，不提供绕过；其他平台可自建适配器。</li>
          <li>视频语音转写为可选能力，需在 backend/.env 配置百炼 API Key；未配置时仍可下载原片。</li>
          <li>平台登录必须由本人完成，会话仅保存在本机，不上传任何凭据。</li>
        </ul>
      </section>
    </div>
  </div>
</template>

<style scoped>
.settings-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.15fr) minmax(0, 0.85fr);
  gap: 16px;
  align-items: start;
}

.about-card {
  grid-column: 1 / -1;
}

.card-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 14px;
  margin-bottom: 16px;
}

.card-desc {
  margin-top: 4px;
  color: var(--muted);
  font-size: 12.5px;
}

.defaults-form {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}

.span-2 {
  grid-column: 1 / -1;
}

.adapter-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.adapter {
  padding: 12px 14px;
  border: 1px solid var(--line);
  border-radius: var(--radius-m);
  background: var(--surface-2);
}

.adapter-note {
  margin-top: 6px;
  font-size: 12px;
  color: var(--muted);
  line-height: 1.7;
}

.adapter-hint {
  margin-top: 4px;
  font-size: 11.5px;
  color: var(--seal);
}

.adapter-domains {
  margin-top: 6px;
  color: var(--faint);
  font-size: 10.5px;
}

.user-dir {
  margin-top: 14px;
  font-size: 10.5px;
  overflow-wrap: anywhere;
}

.about-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
  margin: 0;
}

.about-grid div {
  padding: 10px 12px;
  border: 1px solid var(--line);
  border-radius: var(--radius-m);
  background: var(--surface-2);
}

.about-grid dt {
  font-family: var(--font-mono);
  font-size: 10px;
  letter-spacing: 0;
  color: var(--faint);
  text-transform: uppercase;
}

.about-grid dd {
  margin: 3px 0 0;
  font-size: 12.5px;
  color: var(--ink-soft);
}

.about-path {
  font-size: 10px;
  overflow-wrap: anywhere;
}

.asr-grid {
  grid-template-columns: repeat(3, minmax(0, 1fr));
}

.asr-reason {
  margin-top: 12px;
  color: var(--amber);
  font-size: 12.5px;
  line-height: 1.7;
}

.asr-note {
  margin-top: 12px;
  font-size: 12px;
}

.boundary {
  display: grid;
  gap: 5px;
  margin-top: 16px;
  color: var(--muted);
  font-size: 12px;
  line-height: 1.7;
}

.boundary li::before {
  content: "·";
  margin-right: 7px;
  color: var(--seal);
}

@media (max-width: 900px) {
  .settings-grid {
    grid-template-columns: 1fr;
  }

  .about-grid {
    grid-template-columns: 1fr 1fr;
  }

  .asr-grid {
    grid-template-columns: 1fr 1fr;
  }
}

@media (max-width: 960px) {
  .input,
  .select {
    font-size: 16px;
  }
}

@media (max-width: 560px) {
  .defaults-form {
    grid-template-columns: 1fr;
  }

  .about-grid,
  .asr-grid {
    grid-template-columns: 1fr;
  }

  .card-head {
    flex-direction: column;
    gap: 8px;
  }
}
</style>
