import { reactive } from 'vue'
import type { MediaResult } from '../api/types'

export const downloadDialog = reactive({
  open: false,
  results: [] as MediaResult[],
})

export function openDownload(results: MediaResult[]): void {
  const usable = results.filter(
    (r) =>
      r.ok &&
      ((r.video_streams?.length || 0) > 0 ||
        (r.image_details?.length || 0) > 0 ||
        Boolean(r.audio_url)),
  )
  if (!usable.length) return
  downloadDialog.results = usable
  downloadDialog.open = true
}

export function closeDownload(): void {
  downloadDialog.open = false
}
