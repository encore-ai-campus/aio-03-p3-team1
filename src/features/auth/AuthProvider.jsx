import { createContext, useContext, useEffect, useState } from 'react'
import { isAuthConfigured, supabase } from '../../shared/supabase.js'

const AuthContext = createContext(null)

// Supabase 오류를 사용자에게 보여줄 문장으로 바꾼다.
function authMessage(error) {
  const text = error?.message ?? ''
  if (/Invalid login credentials/i.test(text))
    return '이메일 또는 비밀번호가 맞지 않아요.'
  if (/Email not confirmed/i.test(text))
    return '이메일 인증이 아직 안 됐어요. 받은 메일의 링크를 눌러 주세요.'
  if (/already registered|already exists/i.test(text))
    return '이미 가입된 이메일이에요. 로그인해 주세요.'
  if (/Password should be/i.test(text))
    return '비밀번호는 6자 이상으로 정해 주세요.'
  if (/rate limit/i.test(text))
    return '요청이 많아 잠시 막혔어요. 조금 뒤에 다시 시도해 주세요.'
  if (/fetch|network/i.test(text))
    return '로그인 서버에 연결하지 못했어요. 잠시 후 다시 시도해 주세요.'
  return '로그인 처리 중 문제가 생겼어요. 잠시 후 다시 시도해 주세요.'
}

export function AuthProvider({ children }) {
  const [session, setSession] = useState(null)
  const [loading, setLoading] = useState(isAuthConfigured)

  useEffect(() => {
    if (!supabase) return
    let active = true
    supabase.auth.getSession().then(({ data }) => {
      if (!active) return
      setSession(data.session)
      setLoading(false)
    })
    const { data } = supabase.auth.onAuthStateChange((_event, next) => {
      setSession(next)
    })
    return () => {
      active = false
      data.subscription.unsubscribe()
    }
  }, [])

  async function signIn(email, password) {
    const { error } = await supabase.auth.signInWithPassword({
      email,
      password,
    })
    if (error) throw new Error(authMessage(error))
  }

  // 이메일 인증을 켜 두면 session이 없이 돌아온다 → 메일 확인 안내
  async function signUp(email, password) {
    const { data, error } = await supabase.auth.signUp({ email, password })
    if (error) throw new Error(authMessage(error))
    return { needsConfirm: !data.session }
  }

  async function signOut() {
    await supabase?.auth.signOut()
  }

  const value = {
    enabled: isAuthConfigured,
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

// 백엔드 API 호출 시 로그인 토큰을 붙인다. (예: /api/v1/consultations)
export async function authHeaders() {
  if (!supabase) return {}
  const { data } = await supabase.auth.getSession()
  const token = data.session?.access_token
  return token ? { Authorization: `Bearer ${token}` } : {}
}
