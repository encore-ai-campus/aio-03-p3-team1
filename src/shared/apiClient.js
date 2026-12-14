import { apiBaseUrl } from './config.js'
import { authHeaders } from '../features/auth/AuthProvider.jsx'

// 백엔드 호출. 로그인 토큰을 자동으로 붙이고, 오류는 백엔드 메시지로 던진다.
export async function apiFetch(path, options = {}) {
  const response = await fetch(apiBaseUrl.replace(/\/$/, '') + path, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...(await authHeaders()),
      ...options.headers,
    },
  })
  const body = await response.json().catch(() => null)
  if (!response.ok) {
    const error = new Error(
      body?.error?.message ?? `요청을 처리하지 못했어요. (${response.status})`,
    )
    error.status = response.status
    throw error
  }
  return body
}
