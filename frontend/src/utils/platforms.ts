import { extractUrls } from './format'

export type PlatformKey = 'xhs' | 'bilibili' | 'douyin' | 'netease' | 'soda'

export interface PlatformOption {
  key: PlatformKey
  label: string
  kind: '视频笔记' | '音乐'
  mark: string
  color: string
  placeholder: string
}

export const PLATFORMS: PlatformOption[] = [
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

export const PLATFORM_GROUPS = [
  { label: '视频笔记', items: PLATFORMS.filter((item) => item.kind === '视频笔记') },
  { label: '音乐', items: PLATFORMS.filter((item) => item.kind === '音乐') },
]

export const PLATFORM_MARKS: Record<string, { mark: string; color: string }> =
  Object.fromEntries(PLATFORMS.map((item) => [item.key, { mark: item.mark, color: item.color }]))

function matchesHost(host: string, domain: string): boolean {
  return host === domain || host.endsWith(`.${domain}`)
}

export function detectPlatform(text: string): PlatformKey | '' {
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
