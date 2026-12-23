import { reactive } from 'vue'

export type ToastKind = 'info' | 'error'

export interface ToastItem {
  id: number
  message: string
  kind: ToastKind
}

export const toastState = reactive({ items: [] as ToastItem[] })

let seq = 0

export function toast(message: string, kind: ToastKind = 'info'): void {
  const id = ++seq
  toastState.items.push({ id, message, kind })
  window.setTimeout(() => dismiss(id), kind === 'error' ? 5200 : 2800)
}

export function dismiss(id: number): void {
  const index = toastState.items.findIndex((t) => t.id === id)
  if (index >= 0) toastState.items.splice(index, 1)
}
