import type { PlatformAuthInfo } from '../api/types'
import { PLATFORM_MARKS } from './platforms'

export function visualOf(platform: PlatformAuthInfo): { mark: string; color: string } {
  return PLATFORM_MARKS[platform.name]
    || { mark: platform.label.slice(0, 1), color: '#61706a' }
}

export function statusTone(platform: PlatformAuthInfo): string {
  if (platform.status === 'logged_in') return 'pill-jade'
  if (platform.status === 'saved') return 'pill-line'
  if (platform.status === 'expired' || platform.status === 'error') return 'pill-amber'
  return 'pill-ash'
}

export function requirementTone(platform: PlatformAuthInfo): string {
  if (platform.requirement === 'required') return 'is-required'
  if (platform.requirement === 'conditional') return 'is-conditional'
  return 'is-optional'
}

export function accountText(platform: PlatformAuthInfo): string {
  if (!platform.login_available) {
    return platform.stored_session ? '旧会话已停用' : '客户端专用登录'
  }
  if (platform.account?.name) {
    return platform.account.level
      ? `${platform.account.name} · Lv.${platform.account.level}`
      : platform.account.name
  }
  return platform.session_saved ? platform.cookie_masked : '未保存平台会话'
}
