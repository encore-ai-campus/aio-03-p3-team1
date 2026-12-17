import { apiBaseUrl } from './config.js'
import { clearSession, readSession, saveSession } from './session.js'

function url(path) {
  return apiBaseUrl.replace(/\/$/, '') + path
}

async function send(path, { body, token, method = 'GET', headers } = {}) {
  let response
  try {
    response = await fetch(url(path), {
      method,
      headers: {
        ...(body !== undefined && { 'Content-Type': 'application/json' }),
        ...(token && { Authorization: `Bearer ${token}` }),
        ...headers,
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    const error = new Error(
      '서버에 연결하지 못했어요. 잠시 후 다시 시도해 주세요.',
    )
    error.status = 0
    throw error
  }
  const data = response.status === 204 ? null : await response.json().catch(() => null)
  if (!response.ok) {
    // 백엔드는 { error: { code, message } } 형식으로 한국어 메시지를 준다.
    const error = new Error(
      data?.error?.message ?? `요청을 처리하지 못했어요. (${response.status})`,
    )
    error.status = response.status
    error.code = data?.error?.code
    error.requestId = data?.request_id
    throw error
  }
  return data
}

// 갱신 요청이 동시에 여러 번 나가지 않도록 하나로 묶는다.
let refreshing = null
export function refreshSession() {
  const session = readSession()
  if (!session?.refreshToken) return Promise.reject(new Error('no session'))
  refreshing ??= send('/api/v1/auth/refresh', {
    method: 'POST',
    body: { refresh_token: session.refreshToken },
  })
    .then(saveSession)
    .catch((error) => {
      if (error.status === 401) clearSession()
      throw error
    })
    .finally(() => {
      refreshing = null
    })
  return refreshing
}

// 로그인 없이 부르는 API (로그인, 회원가입 등)
export function publicApi(path, options) {
  return send(path, options)
}

// 로그인이 필요한 API. 토큰을 붙이고, 만료됐으면 한 번 갱신한 뒤 다시 보낸다.
export async function apiFetch(path, options = {}) {
  let session = readSession()
  if (session && session.expiresAt - Date.now() < 30_000) {
    session = await refreshSession().catch(() => readSession())
  }
  try {
    return await send(path, { ...options, token: session?.accessToken })
  } catch (error) {
    if (error.status !== 401 || !session?.refreshToken) throw error
    const renewed = await refreshSession()
    return send(path, { ...options, token: renewed.accessToken })
  }
}
