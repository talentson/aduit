/**
 * NPS 调查触发逻辑 Hook
 *
 * 触发时机：
 *  - 用户首次登录后7天
 *  - 每30天提醒一次
 *  - 完成重要操作后（如创建项目、生成报告）
 *
 * 使用 localStorage 记录首次登录时间和上次调查时间
 */

import { useCallback, useEffect, useRef, useState } from 'react'

// localStorage 键名
const FIRST_LOGIN_KEY = 'nps_first_login_time'
const LAST_SURVEY_KEY = 'nps_last_survey_time'
const DISMISSED_KEY = 'nps_dismissed_time'

// 触发间隔配置
const SEVEN_DAYS_MS = 7 * 24 * 60 * 60 * 1000
const THIRTY_DAYS_MS = 30 * 24 * 60 * 60 * 1000
const DISMISS_COOLDOWN_MS = 7 * 24 * 60 * 60 * 1000 // 关闭后7天内不再提示

export interface UseNPSSurveyReturn {
  visible: boolean
  showSurvey: () => void
  hideSurvey: () => void
  handleSubmit: () => void
  submitting: boolean
  /** 手动触发调查（如完成重要操作后调用） */
  triggerSurvey: () => void
}

export function useNPSSurvey(): UseNPSSurveyReturn {
  const [visible, setVisible] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const autoCheckDoneRef = useRef(false)

  // 记录首次登录时间
  const ensureFirstLogin = useCallback(() => {
    const existing = localStorage.getItem(FIRST_LOGIN_KEY)
    if (!existing) {
      localStorage.setItem(FIRST_LOGIN_KEY, String(Date.now()))
    }
  }, [])

  // 判断是否应该显示调查
  const shouldShowSurvey = useCallback((): boolean => {
    const firstLogin = Number(localStorage.getItem(FIRST_LOGIN_KEY) || '0')
    const lastSurvey = Number(localStorage.getItem(LAST_SURVEY_KEY) || '0')
    const dismissed = Number(localStorage.getItem(DISMISSED_KEY) || '0')
    const now = Date.now()

    // 首次登录后7天才提示
    if (now - firstLogin < SEVEN_DAYS_MS) return false

    // 30天内已提交过调查，不再提示
    if (now - lastSurvey < THIRTY_DAYS_MS) return false

    // 关闭后7天内不再提示
    if (now - dismissed < DISMISS_COOLDOWN_MS) return false

    return true
  }, [])

  // 自动检查是否应该显示调查（应用启动时）
  useEffect(() => {
    if (autoCheckDoneRef.current) return
    autoCheckDoneRef.current = true

    ensureFirstLogin()

    // 延迟检查，避免影响首屏加载
    const timer = setTimeout(() => {
      if (shouldShowSurvey()) {
        setVisible(true)
      }
    }, 5000) // 5秒后检查

    return () => clearTimeout(timer)
  }, [ensureFirstLogin, shouldShowSurvey])

  const showSurvey = useCallback(() => {
    setVisible(true)
  }, [])

  const hideSurvey = useCallback(() => {
    setVisible(false)
    // 记录关闭时间，7天内不再提示
    localStorage.setItem(DISMISSED_KEY, String(Date.now()))
  }, [])

  const handleSubmit = useCallback(() => {
    setSubmitting(true)
    // 提交成功后记录时间（由 NPSSurvey 组件调用 API，这里只更新状态）
    // 实际提交逻辑在 NPSSurvey 组件中，这里只负责关闭和记录
    localStorage.setItem(LAST_SURVEY_KEY, String(Date.now()))
    setVisible(false)
    setSubmitting(false)
  }, [])

  const triggerSurvey = useCallback(() => {
    // 手动触发（如完成重要操作后）
    if (shouldShowSurvey()) {
      setVisible(true)
    }
  }, [shouldShowSurvey])

  return {
    visible,
    showSurvey,
    hideSurvey,
    handleSubmit,
    submitting,
    triggerSurvey,
  }
}

export default useNPSSurvey
