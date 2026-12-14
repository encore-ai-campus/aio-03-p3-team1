// 로그인 세션(백엔드가 준 토큰과 사용자 정보)을 브라우저에 보관한다.
// 프런트는 Supabase를 직접 부르지 않고, 백엔드 /api/v1/auth/* 응답만 저장한다.
const storageKey = 'benefit-guardian-session-v1'
const listeners = new Set()

function storage() {
  try {
    return window.localStorage
  } catch {
    return null
  }
}

export function readSession() {
  try {
    return JSON.parse(storage()?.getItem(storageKey) ?? 'null')
  } catch {
    return null
  }
}

// 로그인·갱신 응답(LoginResponse)을 저장 형식으로 바꿔 보관한다.
export function saveSession(response) {
  const session = {
    accessToken: response.access_token,
    refreshToken: response.refresh_token,
    expiresAt: Date.now() + response.expires_in * 1000,
    user: response.user,
  }
  try {
    storage()?.setItem(storageKey, JSON.stringify(session))
  } catch {
    // 저장소를 쓸 수 없으면 이번 방문 동안만 유지된다.
  }
  listeners.forEach((listener) => listener(session))
  return session
}

export function clearSession() {
  try {
    storage()?.removeItem(storageKey)
  } catch {
    // 무시
  }
  listeners.forEach((listener) => listener(null))
}

// 세션이 바뀌면(로그인, 갱신, 만료, 로그아웃) 알려 준다.
export function onSessionChange(listener) {
  listeners.add(listener)
  return () => listeners.delete(listener)
}
