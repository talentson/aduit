import type { StateCreator } from 'zustand'

export type { StateCreator }

export const createSelectors = <T extends object>(store: T) => store

export const isDevelopment = import.meta.env.DEV

export const logMiddleware = <T>(f: StateCreator<T>): StateCreator<T> => (set, get, api) =>
  f(
    (args) => {
      if (import.meta.env.DEV) console.log('zustand:', args)
      set(args)
    },
    get,
    api,
  )

export function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === 'AbortError'
}

export interface AbortScope {
  id: number
  controller: AbortController
}

export function createAbortScopeFactory() {
  let nextIdValue = 0
  const controllers: Map<number, AbortController> = new Map()

  return {
    create(): AbortScope {
      nextIdValue++
      const controller = new AbortController()
      const id = nextIdValue
      controllers.set(id, controller)
      return { id, controller }
    },
    nextId(): number {
      return nextIdValue
    },
    abort(id: number) {
      const ctrl = controllers.get(id)
      if (ctrl) {
        ctrl.abort()
        controllers.delete(id)
      }
    },
    cleanup(id: number) {
      controllers.delete(id)
    },
  }
}