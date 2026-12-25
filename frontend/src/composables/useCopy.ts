import { copyText } from '../utils/format'
import { toast } from '../stores/toast'

/** 复制文本并给出统一的成功/失败提示。 */
export function useCopy() {
  return async function copy(value: string, message = '已复制'): Promise<void> {
    const ok = await copyText(value)
    toast(ok ? message : '复制失败，请手动选择文本', ok ? 'info' : 'error')
  }
}
