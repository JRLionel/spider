import { reactive } from 'vue'
import type { MediaResult } from '../api/types'
import type { OnlyMode } from './settings'

export const downloadDialog = reactive({
  open: false,
  results: [] as MediaResult[],
  presetOnly: null as OnlyMode | null,
})

export function openDownload(results: MediaResult[], only?: OnlyMode): void {
  const usable = results.filter(
    (r) =>
      r.ok &&
      ((r.video_streams?.length || 0) > 0 ||
        (r.image_details?.length || 0) > 0 ||
        Boolean(r.audio_url)),
  )
  if (!usable.length) return
  downloadDialog.results = usable
  downloadDialog.presetOnly = only || null
  downloadDialog.open = true
}

export function closeDownload(): void {
  downloadDialog.open = false
}
