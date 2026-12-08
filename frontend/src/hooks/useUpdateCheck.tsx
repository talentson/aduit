import { useCallback, useEffect, useRef, useState } from 'react'
import { Modal } from 'antd'
import { releaseAPI, type CheckUpdateResponse } from '../api/release'
import { APP_VERSION } from '../config/version'

const CHECK_INTERVAL_MS = 60 * 60 * 1000 // 每小时检查一次
const STORAGE_KEY = 'last_update_check_time'
const DISMISSED_KEY = 'update_dismissed_version'

export function useUpdateCheck() {
  const [checking, setChecking] = useState(false)
  const [updateInfo, setUpdateInfo] = useState<CheckUpdateResponse | null>(null)
  const modalShownRef = useRef(false)

  const checkUpdate = useCallback(async (silent = true) => {
    // 如果已经显示了强制更新弹窗，不再重复检查
    if (modalShownRef.current && updateInfo?.force_update) return

    setChecking(true)
    try {
      const result = await releaseAPI.checkUpdate(APP_VERSION)
      setUpdateInfo(result)

      if (result.update_available && result.version) {
        // 检查是否已被用户忽略（仅非强制更新）
        if (!result.force_update) {
          const dismissed = localStorage.getItem(DISMISSED_KEY)
          if (dismissed === result.version) return
        }

        if (result.force_update) {
          Modal.warning({
            title: '发现重要更新',
            content: (
              <div>
                <p>检测到新版本 <strong>{result.version}</strong>，此版本包含重要更新，必须升级后才能继续使用。</p>
                {result.changelog && (
                  <pre style={{
                    maxHeight: 200,
                    overflow: 'auto',
                    background: '#f5f5f5',
                    padding: 12,
                    borderRadius: 6,
                    fontSize: 13,
                    whiteSpace: 'pre-wrap',
                  }}>
                    {result.changelog}
                  </pre>
                )}
              </div>
            ),
            okText: '立即下载',
            closable: false,
            maskClosable: false,
            onOk: () => {
              if (result.download_url) {
                window.open(result.download_url, '_blank')
              }
            },
          })
          modalShownRef.current = true
        } else if (!modalShownRef.current) {
          Modal.confirm({
            title: '发现新版本',
            content: (
              <div>
                <p>检测到新版本 <strong>{result.version}</strong>，建议尽快更新以获得更好的体验。</p>
                {result.changelog && (
                  <pre style={{
                    maxHeight: 200,
                    overflow: 'auto',
                    background: '#f5f5f5',
                    padding: 12,
                    borderRadius: 6,
                    fontSize: 13,
                    whiteSpace: 'pre-wrap',
                  }}>
                    {result.changelog}
                  </pre>
                )}
              </div>
            ),
            okText: '下载更新',
            cancelText: '稍后提醒',
            onOk: () => {
              if (result.download_url) {
                window.open(result.download_url, '_blank')
              }
            },
            onCancel: () => {
              // 记录用户忽略的版本，避免重复提示
              if (result.version) {
                localStorage.setItem(DISMISSED_KEY, result.version)
              }
            },
          })
          modalShownRef.current = true
        }
      }
    } catch {
      // 静默失败，不影响正常使用
      if (!silent) {
        // 非静默模式下可以提示用户检查失败
      }
    } finally {
      setChecking(false)
      // 记录检查时间
      localStorage.setItem(STORAGE_KEY, String(Date.now()))
    }
  }, [updateInfo])

  useEffect(() => {
    // 启动时检查是否到了该检查更新的时间
    const lastCheck = Number(localStorage.getItem(STORAGE_KEY) || '0')
    const now = Date.now()

    if (now - lastCheck >= CHECK_INTERVAL_MS) {
      // 延迟 3 秒后检查，避免影响首屏加载
      const timer = setTimeout(() => checkUpdate(true), 3000)
      return () => clearTimeout(timer)
    }
  }, [checkUpdate])

  return {
    checking,
    updateInfo,
    checkUpdate: () => checkUpdate(false),
  }
}
