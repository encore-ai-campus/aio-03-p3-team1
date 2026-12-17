import { createContext, useContext, useEffect, useState } from 'react'
import { isDemoMode } from '../../shared/config.js'
import { apiFetch, publicApi } from '../../shared/apiClient.js'
import {
  clearSession,
  onSessionChange,
  readSession,
  saveSession,
} from '../../shared/session.js'

const AuthContext = createContext(null)

// 로그인 상태 관리. 모든 요청은 백엔드(/api/v1/auth/*, /api/v1/profile)로 보낸다.
// 백엔드 주소(VITE_API_BASE_URL)가 없으면 로그인 없이 데모 화면으로 동작한다.
export function AuthProvider({ children }) {
  const enabled = !isDemoMode
  const [session, setSession] = useState(() => (enabled ? readSession() : null))
  const [loading, setLoading] = useState(enabled && Boolean(readSession()))

  useEffect(() => onSessionChange(setSession), [])

  // 저장된 세션이 아직 유효한지 백엔드에 확인한다. (만료됐으면 apiFetch가 갱신)
  useEffect(() => {
    if (!enabled || !readSession()) return
    let active = true
    apiFetch('/api/v1/profile')
      .then((user) => {
        const current = readSession()
        if (active && current) setSession({ ...current, user })
      })
      .catch((error) => {
        if (error.status === 401) clearSession()
      })
      .finally(() => active && setLoading(false))
    return () => {
      active = false
    }
  }, [enabled])

  async function signIn(email, password) {
    const response = await publicApi('/api/v1/auth/login', {
      method: 'POST',
      body: { email, password },
    })
    saveSession(response)
  }

  // 이메일 인증이 켜져 있으면 confirmation_required → 메일 확인 안내
  async function signUp(email, password, displayName) {
    const response = await publicApi('/api/v1/auth/signup', {
      method: 'POST',
      body: {
        email,
        password,
        ...(displayName && { display_name: displayName }),
      },
    })
    if (response.status === 'signed_in' && response.session) {
      saveSession(response.session)
      return { needsConfirm: false }
    }
    return { needsConfirm: true }
  }

  async function signOut() {
    const current = readSession()
    if (current?.accessToken) {
      // 서버에서 리프레시 토큰을 폐기한다. 실패해도 브라우저에서는 지운다.
      await publicApi('/api/v1/auth/logout', {
        method: 'POST',
        token: current.accessToken,
      }).catch(() => {})
    }
    clearSession()
  }

  const value = {
    enabled,
    loading,
    session,
    user: session?.user ?? null,
    signIn,
    signUp,
    signOut,
  }
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  return useContext(AuthContext)
}
