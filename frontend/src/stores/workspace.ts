import { reactive } from 'vue'
import type { MediaResult, ParseSummary } from '../api/types'

/** 工作台状态放在模块级，切换页签不销毁；整页刷新才会重置。 */
export const workspaceState = reactive({
  draft: '',
  engine: '',
  parsing: false,
  results: [] as MediaResult[],
  summary: null as ParseSummary | null,
  error: '',
})
