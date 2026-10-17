/**
 * 离线缓存工具 - 使用 IndexedDB 实现
 * 用于缓存知识库数据和项目数据，提升离线体验
 */

const DB_NAME = 'audit-offline-cache'
const DB_VERSION = 1
const STORE_KNOWLEDGE = 'knowledge'
const STORE_PROJECTS = 'projects'

interface CacheEntry<T> {
  data: T
  timestamp: number
  key: string
}

class OfflineCache {
  private db: IDBDatabase | null = null

  /**
   * 初始化 IndexedDB
   */
  async init(): Promise<void> {
    if (this.db) return

    return new Promise((resolve, reject) => {
      const request = indexedDB.open(DB_NAME, DB_VERSION)

      request.onerror = () => {
        console.error('IndexedDB 初始化失败:', request.error)
        reject(request.error)
      }

      request.onsuccess = () => {
        this.db = request.result
        resolve()
      }

      request.onupgradeneeded = (event) => {
        const db = (event.target as IDBOpenDBRequest).result

        // 创建知识库存储
        if (!db.objectStoreNames.contains(STORE_KNOWLEDGE)) {
          db.createObjectStore(STORE_KNOWLEDGE, { keyPath: 'key' })
        }

        // 创建项目库存储
        if (!db.objectStoreNames.contains(STORE_PROJECTS)) {
          db.createObjectStore(STORE_PROJECTS, { keyPath: 'key' })
        }
      }
    })
  }

  /**
   * 缓存知识库数据
   */
  async cacheKnowledge<T>(key: string, data: T): Promise<void> {
    await this.init()
    if (!this.db) throw new Error('IndexedDB 未初始化')

    const entry: CacheEntry<T> = {
      key,
      data,
      timestamp: Date.now(),
    }

    return new Promise((resolve, reject) => {
      const transaction = this.db!.transaction([STORE_KNOWLEDGE], 'readwrite')
      const store = transaction.objectStore(STORE_KNOWLEDGE)
      const request = store.put(entry)

      request.onerror = () => {
        console.error('缓存知识库数据失败:', request.error)
        reject(request.error)
      }

      request.onsuccess = () => {
        resolve()
      }
    })
  }

  /**
   * 获取缓存的知识库数据
   */
  async getCachedKnowledge<T>(key: string, maxAgeMs?: number): Promise<T | null> {
    await this.init()
    if (!this.db) return null

    return new Promise((resolve, reject) => {
      const transaction = this.db!.transaction([STORE_KNOWLEDGE], 'readonly')
      const store = transaction.objectStore(STORE_KNOWLEDGE)
      const request = store.get(key)

      request.onerror = () => {
        console.error('获取缓存数据失败:', request.error)
        reject(request.error)
      }

      request.onsuccess = () => {
        const entry = request.result as CacheEntry<T> | undefined

        if (!entry) {
          resolve(null)
          return
        }

        // 检查是否过期
        if (maxAgeMs && Date.now() - entry.timestamp > maxAgeMs) {
          resolve(null)
          return
        }

        resolve(entry.data)
      }
    })
  }

  /**
   * 缓存项目数据
   */
  async cacheProject<T>(key: string, data: T): Promise<void> {
    await this.init()
    if (!this.db) throw new Error('IndexedDB 未初始化')

    const entry: CacheEntry<T> = {
      key,
      data,
      timestamp: Date.now(),
    }

    return new Promise((resolve, reject) => {
      const transaction = this.db!.transaction([STORE_PROJECTS], 'readwrite')
      const store = transaction.objectStore(STORE_PROJECTS)
      const request = store.put(entry)

      request.onerror = () => {
        console.error('缓存项目数据失败:', request.error)
        reject(request.error)
      }

      request.onsuccess = () => {
        resolve()
      }
    })
  }

  /**
   * 获取缓存的项目数据
   */
  async getCachedProject<T>(key: string, maxAgeMs?: number): Promise<T | null> {
    await this.init()
    if (!this.db) return null

    return new Promise((resolve, reject) => {
      const transaction = this.db!.transaction([STORE_PROJECTS], 'readonly')
      const store = transaction.objectStore(STORE_PROJECTS)
      const request = store.get(key)

      request.onerror = () => {
        console.error('获取缓存数据失败:', request.error)
        reject(request.error)
      }

      request.onsuccess = () => {
        const entry = request.result as CacheEntry<T> | undefined

        if (!entry) {
          resolve(null)
          return
        }

        // 检查是否过期
        if (maxAgeMs && Date.now() - entry.timestamp > maxAgeMs) {
          resolve(null)
          return
        }

        resolve(entry.data)
      }
    })
  }

  /**
   * 清除所有缓存
   */
  async clearAll(): Promise<void> {
    await this.init()
    if (!this.db) return

    return new Promise((resolve, reject) => {
      const transaction = this.db!.transaction([STORE_KNOWLEDGE, STORE_PROJECTS], 'readwrite')

      const knowledgeStore = transaction.objectStore(STORE_KNOWLEDGE)
      const projectStore = transaction.objectStore(STORE_PROJECTS)

      const knowledgeRequest = knowledgeStore.clear()
      const projectRequest = projectStore.clear()

      knowledgeRequest.onerror = () => reject(knowledgeRequest.error)
      projectRequest.onerror = () => reject(projectRequest.error)

      transaction.oncomplete = () => resolve()
    })
  }

  /**
   * 检查是否支持 IndexedDB
   */
  static isSupported(): boolean {
    return typeof indexedDB !== 'undefined'
  }
}

// 导出单例
export const offlineCache = new OfflineCache()
