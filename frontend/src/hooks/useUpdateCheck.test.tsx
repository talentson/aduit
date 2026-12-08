import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const { checkUpdate } = vi.hoisted(() => ({ checkUpdate: vi.fn() }))

vi.mock('../api/release', () => ({ releaseAPI: { checkUpdate } }))

import { useUpdateCheck } from './useUpdateCheck'

function Harness() {
  const { checkUpdate: triggerCheck } = useUpdateCheck()
  return <button onClick={() => void triggerCheck()}>检查更新</button>
}

describe('useUpdateCheck', () => {
  beforeEach(() => {
    localStorage.clear()
    checkUpdate.mockReset()
    checkUpdate.mockResolvedValue({
      update_available: true,
      force_update: false,
      version: 'synthetic-newer-version',
      changelog: 'synthetic',
      download_url: '',
    })
  })

  it('非强制更新显示稍后提醒，并记录忽略版本', async () => {
    const user = userEvent.setup()
    render(<Harness />)
    await user.click(screen.getByRole('button', { name: '检查更新' }))

    const later = await screen.findByRole('button', { name: '稍后提醒' })
    expect(screen.getByRole('button', { name: '下载更新' })).toBeInTheDocument()
    await user.click(later)

    expect(localStorage.getItem('update_dismissed_version')).toBe('synthetic-newer-version')
  })
})
