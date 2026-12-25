const DB_NAME = 'bagaoji'
const DB_VERSION = 1

let dbPromise: Promise<IDBDatabase> | null = null

export function openDb(): Promise<IDBDatabase> {
  if (!dbPromise) {
    dbPromise = new Promise((resolve, reject) => {
      const request = indexedDB.open(DB_NAME, DB_VERSION)
      request.onupgradeneeded = () => {
        const db = request.result
        if (!db.objectStoreNames.contains('history')) {
          const store = db.createObjectStore('history', {
            keyPath: 'id',
            autoIncrement: true,
          })
          store.createIndex('dedupe_key', 'dedupe_key', { unique: true })
          store.createIndex('parsed_at', 'parsed_at')
        }
        if (!db.objectStoreNames.contains('downloads')) {
          const store = db.createObjectStore('downloads', {
            keyPath: 'id',
            autoIncrement: true,
          })
          store.createIndex('history_id', 'history_id')
          store.createIndex('task_id', 'task_id')
        }
        if (!db.objectStoreNames.contains('platform_sessions')) {
          db.createObjectStore('platform_sessions', { keyPath: 'platform' })
        }
        if (!db.objectStoreNames.contains('pending_downloads')) {
          db.createObjectStore('pending_downloads', { keyPath: 'task_id' })
        }
      }
      request.onsuccess = () => resolve(request.result)
      request.onerror = () =>
        reject(request.error ?? new Error('无法打开浏览器本地数据库'))
    })
  }
  return dbPromise
}

export function requestToPromise<T>(request: IDBRequest<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    request.onsuccess = () => resolve(request.result)
    request.onerror = () =>
      reject(request.error ?? new Error('浏览器本地数据库操作失败'))
  })
}

export function transactionDone(tx: IDBTransaction): Promise<void> {
  return new Promise((resolve, reject) => {
    tx.oncomplete = () => resolve()
    tx.onerror = () => reject(tx.error ?? new Error('浏览器本地数据库事务失败'))
    tx.onabort = () => reject(tx.error ?? new Error('浏览器本地数据库事务中止'))
  })
}

export function plain<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T
}
