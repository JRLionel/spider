export interface VideoStream {
  url: string
  codec?: string | null
  quality?: string | null
  width?: number | null
  height?: number | null
  size?: number | null
  duration?: number | null
  backups?: string[]
}

export interface ImageItem {
  url: string
  file_id?: string | null
  width?: number | null
  height?: number | null
  fallback_url?: string | null
  variants?: Record<string, string>
  live_photo?: boolean
}

export interface MediaResult {
  input_url: string
  ok: boolean
  platform: string
  platform_label: string
  source: string
  kind: string
  title?: string | null
  desc?: string | null
  author?: string | null
  duration?: number | null
  transcript?: string | null
  summary?: string | null
  stats?: Record<string, string>
  video_urls?: string[]
  image_urls?: string[]
  cover?: string | null
  audio_url?: string | null
  item_id?: string | null
  item_url?: string | null
  error?: string | null
  video_streams?: VideoStream[]
  image_details?: ImageItem[]
  extra?: Record<string, unknown>
}

export interface AccessInfo {
  mode: 'full' | 'preview' | 'metadata_only'
  login_required: boolean
  membership_required: boolean
  message?: string | null
}

export interface ParseSummary {
  total: number
  ok: number
  elapsed: number
}

export interface ParseResponse {
  ok: boolean
  results: MediaResult[]
  summary: ParseSummary
}

export type TaskStatus = 'queued' | 'running' | 'done' | 'failed'
export type FileStatus = 'running' | 'done' | 'failed'

export interface TaskFile {
  key: string
  result_index?: number | null
  kind: string
  index?: number | null
  total?: number | null
  name: string
  url: string
  status: FileStatus
  bytes: number
  total_bytes: number
  path?: string | null
  error?: string | null
}

export interface TaskSnapshot {
  id: string
  status: TaskStatus
  created_at: number
  ended_at?: number | null
  titles: string[]
  planned_files: number
  done_files: number
  percent: number
  downloaded_bytes: number
  total_bytes: number
  files: TaskFile[]
  notes: string[]
  error?: string | null
  options: Record<string, unknown>
}

export interface AdapterInfo {
  name: string
  label: string
  domains: string[]
  login_free: boolean
  note: string
  auth_hint: string
}

export interface Health {
  ok: boolean
  version: string
  python: string
  frontend_built: boolean
  dist: string
  adapters: number
  asr?: AsrInfo
  summary?: SummaryInfo
}

export interface AsrInfo {
  enabled: boolean
  model: string
  ffmpeg: string | null
  key_set: boolean
  reason: string
}

export interface SummaryInfo {
  enabled: boolean
  model: string
  key_set: boolean
  reason: string
}

export interface SummaryResponse {
  ok: boolean
  summary: string
  model?: string | null
  usage?: Record<string, unknown> | null
}

export type AsrStatus = 'queued' | 'running' | 'done' | 'failed'
export type AsrStage = 'queued' | 'preparing' | 'transcribing' | 'done' | 'failed'

export interface AsrTask {
  id: string
  status: AsrStatus
  stage: AsrStage
  title: string
  created_at: number
  ended_at?: number | null
  transcript?: string | null
  usage?: Record<string, unknown> | null
  model?: string | null
  error?: string | null
}

export interface HistoryItem {
  id: number
  created_at: number
  parsed_at: number
  platform?: string | null
  platform_label?: string | null
  kind?: string | null
  item_id?: string | null
  input_url: string
  item_url?: string | null
  title?: string | null
  author?: string | null
  cover?: string | null
  duration?: number | null
  ok: boolean
  video_count: number
  image_count: number
  best_quality?: string | null
  download_count: number
  last_download_at?: number | null
  payload: MediaResult
}

export interface HistoryStats {
  all: number
  video: number
  audio: number
  note: number
  week: number
  platforms: Array<{ value: string; label: string; count: number }>
}

export interface HistoryListResponse {
  items: HistoryItem[]
  total: number
  stats: HistoryStats
}

export interface HistoryFile {
  name: string
  kind: string
  index?: number | null
  path?: string | null
  bytes?: number | null
  status: string
  error?: string | null
}

export interface HistoryDownload {
  id: number
  task_id: string
  created_at: number
  status: string
  out_dir?: string | null
  title?: string | null
  error?: string | null
  files: HistoryFile[]
}

export interface HistoryDetailResponse {
  item: HistoryItem
  downloads: HistoryDownload[]
}

export type PlatformLoginStatus =
  | 'logged_out'
  | 'logged_in'
  | 'saved'
  | 'expired'
  | 'error'
  | 'unsupported'

export interface PlatformAccount {
  id?: string | null
  name?: string | null
  avatar?: string | null
  level?: number | null
}

export interface PlatformAuthInfo {
  name: string
  label: string
  group: string
  requirement: 'required' | 'conditional' | 'optional'
  requirement_label: string
  benefit: string
  login_modes: string[]
  login_available: boolean
  login_url: string
  verify_supported: boolean
  session_saved: boolean
  stored_session: boolean
  logged_in: boolean
  status: PlatformLoginStatus
  status_label: string
  cookie_masked: string
  account?: PlatformAccount | null
  updated_at?: number | null
  verified_at?: number | null
  message?: string | null
}

export interface PlatformAuthResponse {
  platforms: PlatformAuthInfo[]
  storage_path: string
  native_browser_login?: boolean
  embedded_browser_login?: boolean
  summary: {
    saved: number
    logged_in: number
  }
}

export interface PlatformSessionRecord {
  platform?: string
  cookie: string
  remember: boolean
  status: string
  account?: PlatformAccount | null
  updated_at?: number | null
  verified_at?: number | null
  message?: string | null
  source?: string | null
}

export interface QrLoginStart {
  ok: boolean
  session_id: string
  qr_url: string
  status: 'waiting'
  message: string
  expires_in: number
}

export interface QrLoginPoll {
  status: 'waiting' | 'scanned' | 'confirmed' | 'expired' | 'error'
  message: string
  platform?: PlatformAuthInfo | null
  record?: PlatformSessionRecord | null
}

export interface BrowserLoginStart {
  ok: boolean
  session_id: string
  status: 'opening'
  message: string
  expires_in: number
}

export interface BrowserLoginPoll {
  status: 'opening' | 'waiting' | 'confirmed' | 'error' | 'cancelled'
  message: string
  platform?: PlatformAuthInfo | null
  record?: PlatformSessionRecord | null
}

export interface NeteaseLikedSong {
  id: string
  name: string
  artists: string[]
  album: string
  cover: string
  duration?: number | null
  fee?: number | null
  url: string
}

export interface NeteaseLikedResponse {
  ok: boolean
  account: {
    id: string
    name: string
  }
  playlist: {
    id: string
    name: string
    track_count: number
    url: string
  }
  total: number
  liked_total: number
  offset: number
  limit: number
  items: NeteaseLikedSong[]
  fetched_at: number
}
