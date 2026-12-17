import { useState } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router'
import { BrandMark, BrandName } from '../../shared/Brand.jsx'
import { isDemoMode } from '../../shared/config.js'
import { paths } from '../../app/routes.js'
import { useAuth } from './AuthProvider.jsx'

// 로그인 · 회원가입 화면. 백엔드(/api/v1/auth/*)로 요청하고,
// 백엔드 주소가 없으면 데모 화면만 안내한다.
export default function LoginPage() {
  const auth = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [mode, setMode] = useState('login')
  const [message, setMessage] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const next = location.state?.from ?? paths.app
  const signup = mode === 'signup'

  if (auth.enabled && !auth.loading && auth.user) {
    return <Navigate to={next} replace />
  }

  function switchMode(nextMode) {
    setMode(nextMode)
    setMessage('')
    setNotice('')
  }

  async function submit(event) {
    event.preventDefault()
    setMessage('')
    setNotice('')
    if (!auth.enabled) {
      setMessage(
        '아직 로그인 서버가 연결되지 않았어요. 아래 데모 화면으로 둘러봐 주세요.',
      )
      return
    }
    const form = new FormData(event.currentTarget)
    const email = String(form.get('email')).trim()
    const password = String(form.get('password'))
    if (signup && password.length < 8) {
      setMessage('비밀번호는 8자 이상으로 정해 주세요.')
      return
    }
    if (signup && password !== String(form.get('confirm'))) {
      setMessage('비밀번호 확인이 일치하지 않아요.')
      return
    }
    setBusy(true)
    try {
      if (signup) {
        const { needsConfirm } = await auth.signUp(
          email,
          password,
          String(form.get('name') ?? '').trim(),
        )
        if (needsConfirm) {
          setNotice(
            `${email}로 인증 메일을 보냈어요. 메일의 링크를 누른 뒤 로그인해 주세요.`,
          )
          setMode('login')
          return
        }
      } else {
        await auth.signIn(email, password)
      }
      navigate(next, { replace: true })
    } catch (error) {
      setMessage(error.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="auth-page">
      <div className="auth-card">
        <Link className="brand auth-brand" to={paths.home}>
          <BrandMark />
          <span>
            <BrandName />
          </span>
        </Link>
        <h1>{signup ? '회원가입' : '로그인'}</h1>
        <p className="auth-lead">
          {signup
            ? '가입하면 내 조건과 저장한 혜택을 어느 기기에서든 이어서 볼 수 있어요.'
            : '상담 기록과 저장한 혜택을 이어서 확인하세요.'}
        </p>
        <form className="auth-form" onSubmit={submit}>
          {signup && (
            <label>
              이름 (선택)
              <input
                type="text"
                name="name"
                autoComplete="name"
                maxLength={80}
                placeholder="화면에 보일 이름"
              />
            </label>
          )}
          <label>
            이메일
            <input
              type="email"
              name="email"
              autoComplete="email"
              placeholder="name@example.com"
              required
            />
          </label>
          <label>
            비밀번호
            <input
              type="password"
              name="password"
              autoComplete={signup ? 'new-password' : 'current-password'}
              minLength={signup ? 8 : undefined}
              placeholder={signup ? '8자 이상' : undefined}
              required
            />
          </label>
          {signup && (
            <label>
              비밀번호 확인
              <input
                type="password"
                name="confirm"
                autoComplete="new-password"
                required
              />
            </label>
          )}
          <button type="submit" className="btn" disabled={busy}>
            {busy ? '확인 중…' : signup ? '가입하기' : '로그인'}
          </button>
          {message && (
            <p className="auth-message" role="alert">
              {message}
            </p>
          )}
          {notice && (
            <p className="auth-message auth-notice" role="status">
              {notice}
            </p>
          )}
        </form>
        {auth.enabled && (
          <p className="auth-switch">
            {signup ? '이미 계정이 있나요?' : '처음이신가요?'}{' '}
            <button
              type="button"
              className="text-link"
              onClick={() => switchMode(signup ? 'login' : 'signup')}
            >
              {signup ? '로그인' : '회원가입'}
            </button>
          </p>
        )}
        {isDemoMode && !auth.enabled && (
          <div className="auth-demo">
            <p>
              <strong>데모로 둘러보기</strong>
              <span>로그인 없이 예시 데이터로 화면을 확인할 수 있어요.</span>
            </p>
            <div>
              <Link className="btn outline small" to={paths.explore}>
                사용자 화면
              </Link>
              <Link className="btn outline small" to={paths.admin}>
                관리자 화면
              </Link>
            </div>
          </div>
        )}
        <Link className="auth-back" to={paths.home}>
          ← 홈으로 돌아가기
        </Link>
      </div>
    </div>
  )
}
