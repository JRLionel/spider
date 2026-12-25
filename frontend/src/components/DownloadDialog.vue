<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import AppIcon from './AppIcon.vue'
import { downloadDialog, closeDownload } from '../stores/downloadDialog'
import { startLocalDownload } from '../stores/localDownload'
import { settings, type OnlyMode } from '../stores/settings'
import { toast } from '../stores/toast'
import { accessOf, mediaBaseName } from '../utils/format'
import {
  ensureWritePermission,
  loadSavedDirectory,
  pickDirectory,
  saveDirectory,
  supportsDirectoryPicker,
  type DirHandle,
} from '../utils/fsAccess'

const router = useRouter()
const submitting = ref(false)
const error = ref('')
const dirSupported = ref(supportsDirectoryPicker())
const dirHandle = ref<DirHandle | null>(null)
const dirName = ref('')
const picking = ref(false)

const form = reactive({
  only: settings.only,
  workers: settings.workers,
  timeout: settings.timeout,
  allVideos: settings.allVideos,
})

const onlyOptions: Array<{ value: OnlyMode; label: string }> = [
  { value: 'all', label: '全部媒体' },
  { value: 'video', label: '仅视频' },
  { value: 'audio', label: '仅音频' },
  { value: 'image', label: '仅图片' },
]

watch(
  () => downloadDialog.open,
  (open) => {
    if (!open) return
    form.only = downloadDialog.presetOnly || settings.only
    form.workers = settings.workers
    form.timeout = settings.timeout
    form.allVideos = settings.allVideos
    error.value = ''
    void (async () => {
      if (!dirSupported.value) {
        dirHandle.value = null
        dirName.value = ''
        return
      }
      if (dirHandle.value) return
      const saved = await loadSavedDirectory()
      if (saved) {
        dirHandle.value = saved
        dirName.value = saved.name
      }
    })()
  },
)

async function chooseFolder(): Promise<void> {
  if (!dirSupported.value) return
  picking.value = true
  error.value = ''
  try {
    const picked = await pickDirectory()
    if (!picked) return
    dirHandle.value = picked
    dirName.value = picked.name
    await saveDirectory(picked)
  } catch (e) {
    error.value = e instanceof Error ? e.message : String(e)
  } finally {
    picking.value = false
  }
}

const counts = computed(() => {
  let video = 0
  let audio = 0
  let image = 0
  for (const r of downloadDialog.results) {
    const total = r.video_streams?.length || 0
    video += form.allVideos ? Math.min(total, 4) : Math.min(total, 1)
    if (r.audio_url) audio += 1
    else if (form.only === 'audio' && total > 0) audio += 1
    image += r.image_details?.length || 0
  }
  return { video, audio, image }
})

const planned = computed(() => {
  if (form.only === 'video') return counts.value.video
  if (form.only === 'audio') return counts.value.audio
  if (form.only === 'image') return counts.value.image
  return counts.value.video + counts.value.audio + counts.value.image
})

const resultCount = computed(() => downloadDialog.results.length)
const dialogTitle = computed(() => {
  if (resultCount.value === 1) {
    const result = downloadDialog.results[0]
    return `下载《${mediaBaseName(result)}》`
  }
  return `保存 ${resultCount.value} 条结果的媒体`
})

function audioExtension(result: (typeof downloadDialog.results)[number]): string {
  if (result.extra?.audio_from_video || (!result.audio_url && result.video_streams?.length)) {
    const ext = result.extra?.audio_ext
    return typeof ext === 'string' && ext ? ext : '.m4a'
  }
  try {
    const path = new URL(result.audio_url || '').pathname.toLowerCase()
    for (const ext of ['.flac', '.m4a', '.aac', '.ogg', '.wav', '.mp3']) {
      if (path.endsWith(ext)) return ext
    }
  } catch {
    /* 使用平台默认扩展名 */
  }
  return '.mp3'
}

function plannedNames(result: (typeof downloadDialog.results)[number]): string[] {
  const base = mediaBaseName(result)
  const names: string[] = []
  if (form.only !== 'audio' && form.only !== 'image' && result.video_streams?.length) {
    names.push(`${base}.mp4`)
  }
  if (form.only !== 'video' && form.only !== 'image' && result.audio_url) {
    const suffix = accessOf(result)?.mode === 'preview' ? '试听片段' : '音频'
    names.push(`${base}_${suffix}${audioExtension(result)}`)
  } else if (form.only === 'audio' && !result.audio_url && result.video_streams?.length) {
    names.push(`${base}_音频${audioExtension(result)}`)
  }
  if (form.only !== 'video' && form.only !== 'audio' && result.image_details?.length) {
    names.push(`${base}_图01.jpg 等 ${result.image_details.length} 张`)
  }
  return names
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape' && downloadDialog.open && !submitting.value) {
    closeDownload()
  }
}

onMounted(() => document.addEventListener('keydown', onKeydown))
onBeforeUnmount(() => document.removeEventListener('keydown', onKeydown))

async function submit(): Promise<void> {
  if (!planned.value) {
    error.value = '按当前筛选，没有可下载的媒体'
    return
  }
  if (dirSupported.value) {
    if (!dirHandle.value) {
      error.value = '请先选择要保存到的文件夹'
      return
    }
    const granted = await ensureWritePermission(dirHandle.value)
    if (!granted) {
      error.value = '没有写入所选文件夹的权限，请重新选择文件夹'
      return
    }
  }
  submitting.value = true
  error.value = ''
  const count = resultCount.value
  try {
    settings.only = form.only
    settings.workers = form.workers
    settings.timeout = form.timeout
    settings.allVideos = form.allVideos

    await startLocalDownload(
      downloadDialog.results,
      {
        only: form.only,
        workers: Number(form.workers) || 4,
        allVideos: form.allVideos,
        timeout: Number(form.timeout) || 120,
      },
      dirSupported.value ? dirHandle.value : null,
    )
    closeDownload()
    toast(
      dirSupported.value && dirHandle.value
        ? `已开始下载：${count} 条结果，共 ${planned.value} 个文件 → ${dirHandle.value.name}`
        : `已开始下载：${count} 条结果，共 ${planned.value} 个文件 → 浏览器下载目录`,
    )
    void router.push('/tasks')
  } catch (e) {
    error.value = e instanceof Error ? e.message : String(e)
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <Teleport to="body">
    <Transition name="fade">
      <div v-if="downloadDialog.open" class="overlay" @click.self="closeDownload">
        <Transition name="dialog" appear>
          <div class="dialog glass" role="dialog" aria-modal="true" aria-label="下载设置">
            <span class="grabber" aria-hidden="true"></span>
            <header class="dialog-head">
              <div>
                <span class="eyebrow">下载到本机</span>
                <h2 class="dialog-title">{{ dialogTitle }}</h2>
              </div>
              <button type="button" class="btn btn-icon" title="关闭" @click="closeDownload">
                <AppIcon name="x" :size="16" />
              </button>
            </header>

            <div class="dialog-body">
              <div class="targets">
                <span class="targets-label">将要下载</span>
                <span class="pill pill-line">{{ counts.video }} 路视频</span>
                <span class="pill pill-line">{{ counts.audio }} 条音频</span>
                <span class="pill pill-line">{{ counts.image }} 张图片</span>
                <span class="pill pill-seal">图片画质 {{ settings.imgMode.toUpperCase() }}</span>
              </div>
              <ul v-if="resultCount <= 3" class="target-list">
                <li v-for="(r, i) in downloadDialog.results" :key="i" class="target-item">
                  <span class="mono faint">{{ String(i + 1).padStart(2, '0') }}</span>
                  <div class="target-copy">
                    <strong class="ellipsis">{{ r.title || '未命名媒体' }}</strong>
                    <span
                      v-for="name in plannedNames(r)"
                      :key="name"
                      class="target-file mono ellipsis"
                      :title="name"
                    >
                      {{ name }}
                    </span>
                  </div>
                </li>
              </ul>
              <p v-else class="targets-more muted">
                共 {{ resultCount }} 条结果，下载完成后可在任务页逐条查看。
              </p>

              <div class="field">
                <span class="field-label">保存到当前电脑的文件夹</span>
                <div class="dir-picker">
                  <button
                    type="button"
                    class="btn"
                    :disabled="picking || !dirSupported"
                    @click="chooseFolder"
                  >
                    <AppIcon name="folder" :size="15" />
                    {{ dirName ? '更换文件夹' : '选择文件夹' }}
                  </button>
                  <span class="dir-name mono ellipsis" :title="dirName">
                    {{ dirName || (dirSupported ? '尚未选择' : '浏览器默认下载目录') }}
                  </span>
                </div>
                <p v-if="!dirSupported" class="dir-hint">
                  当前浏览器或页面环境不支持选择文件夹（需 Chrome / Edge 且通过 HTTPS 访问），
                  将下载到浏览器默认的「下载」目录。
                </p>
                <p v-else class="dir-hint">
                  点击后会弹出你电脑的系统文件夹选择框，文件直接写入所选目录，不占用服务器磁盘。
                </p>
              </div>

              <div class="form-grid">
                <label class="field">
                  <span class="field-label">下载范围</span>
                  <select v-model="form.only" class="select">
                    <option v-for="opt in onlyOptions" :key="opt.value" :value="opt.value">
                      {{ opt.label }}
                    </option>
                  </select>
                </label>
                <label class="field">
                  <span class="field-label">图集并发</span>
                  <input
                    v-model.number="form.workers"
                    class="input mono"
                    type="number"
                    min="1"
                    max="16"
                  />
                </label>
                <label class="field">
                  <span class="field-label">单文件超时（秒）</span>
                  <input
                    v-model.number="form.timeout"
                    class="input mono"
                    type="number"
                    min="5"
                    max="900"
                  />
                </label>
              </div>

              <label class="checkbox">
                <input v-model="form.allVideos" type="checkbox" />
                下载全部视频编码变体（默认只下第一路）
              </label>

              <div v-if="error" class="dialog-error">
                <AppIcon name="alert" :size="16" />
                <span>{{ error }}</span>
              </div>
            </div>

            <footer class="dialog-foot">
              <span class="muted mono">计划下载 {{ planned }} 个文件</span>
              <div class="row">
                <button
                  type="button"
                  class="btn btn-ghost"
                  :disabled="submitting"
                  @click="closeDownload"
                >
                  取消
                </button>
                <button
                  type="button"
                  class="btn btn-primary"
                  :disabled="submitting || planned === 0"
                  @click="submit"
                >
                  <AppIcon name="download" :size="16" />
                  {{ submitting ? '正在创建…' : '开始下载' }}
                </button>
              </div>
            </footer>
          </div>
        </Transition>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.overlay {
  position: fixed;
  inset: 0;
  z-index: 70;
  display: grid;
  place-items: center;
  padding: 20px;
  background: rgba(0, 0, 0, 0.4);
  -webkit-backdrop-filter: blur(12px);
  backdrop-filter: blur(12px);
}

.dialog {
  width: min(580px, 100%);
  max-height: 88vh;
  max-height: 88dvh;
  overflow: auto;
  border-radius: var(--radius-xl);
  background: var(--glass-bg-strong);
  -webkit-backdrop-filter: blur(var(--glass-blur)) saturate(var(--glass-saturate));
  backdrop-filter: blur(var(--glass-blur)) saturate(var(--glass-saturate));
  box-shadow: var(--shadow-float);
}

.grabber {
  display: none;
}

/* 遮罩多留一点时间，等抽屉滑下去再消失 */
.overlay.fade-leave-active {
  transition-duration: 0.26s;
}

.dialog-enter-active {
  transition:
    opacity 0.2s var(--ease),
    transform 0.36s var(--ease-spring);
}

.dialog-leave-active {
  transition:
    opacity 0.16s var(--ease),
    transform 0.2s var(--ease);
}

.dialog-enter-from,
.dialog-leave-to {
  opacity: 0;
  transform: translate3d(0, 26px, 0) scale(0.98);
}

.dialog-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  padding: 22px 24px 14px;
}

.dialog-title {
  margin-top: 7px;
  font-size: 21px;
}

.dialog-body {
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding: 6px 24px 20px;
}

.targets {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 7px;
}

.targets-label {
  margin-right: 4px;
  font-size: 12px;
  color: var(--muted);
}

.target-list {
  display: flex;
  flex-direction: column;
  gap: 3px;
  padding: 10px 12px;
  border: 1px solid var(--line);
  border-radius: var(--radius-m);
  background: var(--surface-2);
  font-size: 12.5px;
}

.target-item {
  display: flex;
  gap: 9px;
  align-items: flex-start;
  padding: 4px 0;
}

.target-copy {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 0;
  gap: 1px;
}

.target-copy strong {
  color: var(--ink-soft);
  font-size: 12.5px;
  font-weight: 600;
}

.target-file {
  color: var(--muted);
  font-size: 10.5px;
}

.targets-more {
  font-size: 12.5px;
}

.dir-picker {
  display: flex;
  align-items: center;
  gap: 10px;
}

.dir-picker .btn {
  flex-shrink: 0;
}

.dir-name {
  flex: 1;
  min-width: 0;
  padding: 9px 12px;
  border: 1px solid var(--line);
  border-radius: var(--radius-m);
  background: var(--surface-2);
  color: var(--ink-soft);
  font-size: 12.5px;
}

.dir-hint {
  margin: 0;
  color: var(--faint);
  font-size: 11.5px;
  line-height: 1.55;
}

.form-grid {
  display: grid;
  grid-template-columns: 1fr 1fr 1fr;
  gap: 12px;
}

.dialog-error {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 10px 12px;
  border-radius: var(--radius-m);
  background: var(--danger-soft);
  color: var(--danger-deep);
  font-size: 12.5px;
}

.dialog-error svg {
  flex-shrink: 0;
  margin-top: 1px;
}

.dialog-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 14px 24px;
  border-top: 1px solid var(--line);
  background: transparent;
  font-size: 12px;
}

@media (max-width: 960px) {
  .input,
  .select {
    font-size: 16px;
  }
}

@media (max-width: 640px) {
  .overlay {
    place-items: end stretch;
    padding: 0;
  }

  .dialog {
    width: 100%;
    max-height: 90dvh;
    border-width: 1px 0 0;
    border-radius: var(--radius-xl) var(--radius-xl) 0 0;
    padding-bottom: var(--safe-bottom);
  }

  .grabber {
    display: block;
    width: 38px;
    height: 4px;
    margin: 9px auto 0;
    border-radius: 999px;
    background: var(--line-strong);
  }

  .dialog-enter-from,
  .dialog-leave-to {
    transform: translate3d(0, 100%, 0);
  }

  .dialog-head {
    padding: 12px 18px 10px;
  }

  .dialog-body {
    padding: 4px 18px 16px;
  }

  .form-grid {
    grid-template-columns: 1fr 1fr;
  }

  .form-grid .field:first-child {
    grid-column: 1 / -1;
  }

  .dialog-foot {
    flex-direction: column;
    align-items: stretch;
    padding: 12px 18px 14px;
  }

  .dialog-foot .row {
    display: grid;
    grid-template-columns: 1fr 1.4fr;
  }
}
</style>
