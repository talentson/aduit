import i18n from 'i18next'
import { initReactI18next } from 'react-i18next'
import zhCN from '../locales/zh-CN/translation.json'
import enUS from '../locales/en-US/translation.json'

const STORAGE_KEY = 'app_language'

i18n
  .use(initReactI18next)
  .init({
    resources: {
      'zh-CN': { translation: zhCN },
      'en-US': { translation: enUS },
    },
    lng: (typeof localStorage !== 'undefined' && localStorage.getItem(STORAGE_KEY)) || 'zh-CN',
    fallbackLng: 'zh-CN',
    interpolation: { escapeValue: false },
  })

export default i18n
