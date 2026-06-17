import { createContext, useContext, type ReactNode } from 'react'

interface I18nContextType {
  locale: string
  t: (key: string) => string
}

const I18nContext = createContext<I18nContextType>({
  locale: 'zh-CN',
  t: (key: string) => key,
})

export function I18nProvider({ children }: { children: ReactNode }) {
  return (
    <I18nContext.Provider value={{ locale: 'zh-CN', t: (k) => k }}>
      {children}
    </I18nContext.Provider>
  )
}

export function useI18n(): I18nContextType {
  return useContext(I18nContext)
}