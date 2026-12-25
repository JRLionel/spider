import type {
  AdapterInfo,
  AsrTask,
  BrowserLoginPoll,
  BrowserLoginStart,
  Health,
  MediaResult,
  NeteaseLikedResponse,
  ParseResponse,
  PlatformAuthInfo,
  PlatformAuthResponse,
  PlatformSessionRecord,
  QrLoginPoll,
  QrLoginStart,
  SummaryResponse,
  TaskSnapshot,
} from './types'

export class ApiError extends Error {
  status: number

  constructor(message: string, status: number) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

export const API_BASE = import.meta.env.BASE_URL.replace(/\/$/, '')

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(API_BASE + path, {
      ...init,
      headers: {
        'Content-Type': 'application/json',
        ...(init?.headers || {}),
      },
    })
  } catch {
    throw new ApiError('无法连接本地服务，请确认 python3 -m bagaoji.server 正在运行', 0)
  }
  const text = await res.text()
  let data: unknown = null
  if (text) {
    try {
      data = JSON.parse(text)
    } catch {
      data = null
    }
  }
  if (!res.ok) {
    const message =
      data && typeof data === 'object' && 'error' in data
        ? String((data as { error: unknown }).error)
        : `请求失败（HTTP ${res.status}）`
    throw new ApiError(message, res.status)
  }
  if (data === null) {
    throw new ApiError(
      '本地服务返回了非 JSON 响应，可能是服务版本过旧，请重启 python3 -m bagaoji.server',
      res.status,
    )
  }
  return data as T
}

export interface DownloadOptions {
  results: MediaResult[]
  out_dir: string
  media_dir?: string | null
  only?: 'video' | 'audio' | 'image' | null
  workers?: number
  all_videos?: boolean
  timeout?: number
}

export const api = {
  health: () => request<Health>('/api/health'),

  parse: (body: {
    urls: string[]
    engine?: string | null
    img_mode?: string
    cookie?: string | null
    cookies?: Record<string, string>
  }) =>
    request<ParseResponse>('/api/parse', {
      method: 'POST',
      body: JSON.stringify(body),
    }),

  download: (body: DownloadOptions) =>
    request<{ ok: boolean; task_id: string; task: TaskSnapshot }>('/api/download', {
      method: 'POST',
      body: JSON.stringify(body),
    }),

  transcribe: (result: MediaResult) =>
    request<{ ok: boolean; task_id: string; task: AsrTask }>('/api/transcribe', {
      method: 'POST',
      body: JSON.stringify({ result }),
    }),

  asrTask: (id: string) => request<AsrTask>(`/api/transcribe/${id}`),

  summarize: (result: MediaResult) =>
    request<SummaryResponse>('/api/summarize', {
      method: 'POST',
      body: JSON.stringify({ result }),
    }),

  tasks: () => request<{ tasks: TaskSnapshot[] }>('/api/tasks'),

  task: (id: string) => request<TaskSnapshot>(`/api/tasks/${id}`),

  deleteTask: (id: string) =>
    request<{ ok: boolean }>(`/api/tasks/${id}`, { method: 'DELETE' }),

  adapters: () =>
    request<{ adapters: AdapterInfo[]; user_adapter_dir: string }>('/api/adapters'),

  platformAuth: (records: Record<string, PlatformSessionRecord>) =>
    request<PlatformAuthResponse>('/api/platform-auth', {
      method: 'POST',
      body: JSON.stringify({ records }),
    }),

  savePlatformCookie: (platform: string, cookie: string, remember: boolean) =>
    request<{ ok: boolean; platform: PlatformAuthInfo; record: PlatformSessionRecord }>(
      '/api/platform-auth/cookie',
      {
        method: 'POST',
        body: JSON.stringify({ platform, cookie, remember }),
      },
    ),

  startQrLogin: (platform: string, remember: boolean) =>
    request<QrLoginStart>(
      `/api/platform-auth/${encodeURIComponent(platform)}/qr/start`,
      {
        method: 'POST',
        body: JSON.stringify({ remember }),
      },
    ),

  pollQrLogin: (platform: string, sessionId: string) =>
    request<QrLoginPoll>(
      `/api/platform-auth/${encodeURIComponent(platform)}/qr/${encodeURIComponent(sessionId)}`,
    ),

  startBrowserLogin: (platform: string, remember: boolean) =>
    request<BrowserLoginStart>(
      `/api/platform-auth/${encodeURIComponent(platform)}/browser/start`,
      {
        method: 'POST',
        body: JSON.stringify({ remember }),
      },
    ),

  pollBrowserLogin: (platform: string, sessionId: string) =>
    request<BrowserLoginPoll>(
      `/api/platform-auth/${encodeURIComponent(platform)}/browser/${encodeURIComponent(sessionId)}`,
    ),

  cancelBrowserLogin: (platform: string, sessionId: string) =>
    request<{ ok: boolean; status: string; message: string }>(
      `/api/platform-auth/${encodeURIComponent(platform)}/browser/${encodeURIComponent(sessionId)}`,
      { method: 'DELETE' },
    ),

  sendBrowserInput: (
    platform: string,
    sessionId: string,
    event: Record<string, unknown>,
  ) =>
    request<{ ok: boolean }>(
      `/api/platform-auth/${encodeURIComponent(platform)}/browser/${encodeURIComponent(sessionId)}/input`,
      {
        method: 'POST',
        body: JSON.stringify({ event }),
      },
    ),

  browserFramesUrl: (platform: string, sessionId: string) =>
    `${API_BASE}/api/platform-auth/${encodeURIComponent(platform)}/browser/${encodeURIComponent(sessionId)}/frames`,

  verifyPlatform: (platform: string, record: PlatformSessionRecord) =>
    request<{ ok: boolean; platform: PlatformAuthInfo; record: PlatformSessionRecord }>(
      `/api/platform-auth/${encodeURIComponent(platform)}/verify`,
      { method: 'POST', body: JSON.stringify({ record }) },
    ),

  refreshPlatformAuth: (records: Record<string, PlatformSessionRecord>) =>
    request<
      { ok: boolean; records: Record<string, PlatformSessionRecord> } & PlatformAuthResponse
    >('/api/platform-auth/refresh', {
      method: 'POST',
      body: JSON.stringify({ records }),
    }),

  logoutPlatform: (platform: string) =>
    request<{ ok: boolean; platform: PlatformAuthInfo }>(
      `/api/platform-auth/${encodeURIComponent(platform)}/logout`,
      { method: 'POST', body: '{}' },
    ),

  neteaseLiked: (body: {
    offset?: number
    limit?: number
    keyword?: string
    cookie?: string
  }) =>
    request<NeteaseLikedResponse>('/api/netease/liked', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
}
