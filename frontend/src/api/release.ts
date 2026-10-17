import api from './client'

export interface CheckUpdateResponse {
  update_available: boolean
  version: string | null
  download_url: string | null
  changelog: string | null
  force_update: boolean
}

export const releaseAPI = {
  checkUpdate: (currentVersion: string) =>
    api.get<CheckUpdateResponse>('/release/check-update', {
      params: { current_version: currentVersion },
    }),
}
