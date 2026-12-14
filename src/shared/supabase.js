import { createClient } from '@supabase/supabase-js'

// Supabase 로그인 설정. 백엔드는 이 로그인으로 받은 액세스 토큰을 확인한다.
// 주소나 공개 키가 없으면 로그인 없이 데모 화면으로 동작한다.
const url = (import.meta.env.VITE_SUPABASE_URL ?? '').trim()
const publishableKey = (
  import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY ?? ''
).trim()

export const isAuthConfigured = url !== '' && publishableKey !== ''

export const supabase = isAuthConfigured
  ? createClient(url, publishableKey, {
      auth: { persistSession: true, autoRefreshToken: true },
    })
  : null
