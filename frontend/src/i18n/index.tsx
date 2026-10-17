import i18n from 'i18next'
import { initReactI18next } from 'react-i18next'
import zhCN from '../locales/zh-CN/translation.json'
import enUS from '../locales/en-US/translation.json'
import jaJP from '../locales/ja-JP/translation.json'
import koKR from '../locales/ko-KR/translation.json'
import zhTW from '../locales/zh-TW/translation.json'

const STORAGE_KEY = 'app_language'

i18n
  .use(initReactI18next)
  .init({
    resources: {
      'zh-CN': { translation: zhCN },
      'en-US': { translation: enUS },
      'ja-JP': { translation: jaJP },
      'ko-KR': { translation: koKR },
      'zh-TW': { translation: zhTW },
    },
    lng: (typeof localStorage !== 'undefined' && localStorage.getItem(STORAGE_KEY)) || 'zh-CN',
    fallbackLng: 'zh-CN',
    interpolation: { escapeValue: false },
    initImmediate: false,
  })

export default i18n
