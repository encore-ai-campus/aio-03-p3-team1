import { useState } from 'react'
import { Link } from 'react-router'
import { BrandMark, BrandName } from '../../shared/Brand.jsx'
import { isDemoMode } from '../../shared/config.js'
import { paths } from '../../app/routes.js'

// 로그인 화면. 인증 서버가 아직 없으므로 실제 로그인은 처리하지 않는다.
// 3단계에서 데모 인증, 백엔드 준비 후 실제 인증으로 연결한다.
export default function LoginPage() {
  const [message, setMessage] = useState('')

  function submit(event) {
    event.preventDefault()
    setMessage(
      '아직 인증 서버가 연결되지 않아 로그인할 수 없어요. 아래 데모 화면으로 둘러봐 주세요.',
    )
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
        <h1>로그인</h1>
        <p className="auth-lead">상담 기록과 저장한 혜택을 이어서 확인하세요.</p>
        <form className="auth-form" onSubmit={submit}>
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
              autoComplete="current-password"
              required
            />
          </label>
          <button type="submit" className="btn">
            로그인
          </button>
          {message && (
            <p className="auth-message" role="alert">
              {message}
            </p>
          )}
        </form>
        {isDemoMode && (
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
