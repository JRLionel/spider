import type { PlatformSessionRecord } from '../api/types'
import { openDb, plain, requestToPromise, transactionDone } from '../utils/idb'

const memory = new Map<string, PlatformSessionRecord>()
let cache: Record<string, PlatformSessionRecord> = {}
let loaded = false

export async function loadPlatformSessions(): Promise<Record<string, PlatformSessionRecord>> {
  if (!loaded) {
    try {
      const db = await openDb()
      const tx = db.transaction('platform_sessions', 'readonly')
      const rows = (await requestToPromise(
        tx.objectStore('platform_sessions').getAll(),
      )) as PlatformSessionRecord[]
      cache = {}
      for (const row of rows) {
        if (row?.platform) cache[row.platform] = row
      }
    } catch {
      cache = {}
    }
    loaded = true
  }
  return { ...cache, ...Object.fromEntries(memory) }
}

export function platformRecords(): Record<string, PlatformSessionRecord> {
  return { ...cache, ...Object.fromEntries(memory) }
}

export async function persistPlatformRecord(
  platform: string,
  record: PlatformSessionRecord,
): Promise<void> {
  const normalized: PlatformSessionRecord = { ...plain(record), platform }
  if (record.remember) {
    memory.delete(platform)
    const db = await openDb()
    const tx = db.transaction('platform_sessions', 'readwrite')
    tx.objectStore('platform_sessions').put(normalized)
    await transactionDone(tx)
    cache[platform] = normalized
  } else {
    delete cache[platform]
    memory.set(platform, normalized)
    const db = await openDb()
    const tx = db.transaction('platform_sessions', 'readwrite')
    tx.objectStore('platform_sessions').delete(platform)
    await transactionDone(tx)
  }
}

export async function removePlatformRecord(platform: string): Promise<void> {
  memory.delete(platform)
  delete cache[platform]
  const db = await openDb()
  const tx = db.transaction('platform_sessions', 'readwrite')
  tx.objectStore('platform_sessions').delete(platform)
  await transactionDone(tx)
}
