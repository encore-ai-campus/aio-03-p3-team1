import { Navigate, Outlet, useLocation } from 'react-router'
import { useAuth } from '../../features/auth/AuthProvider.jsx'
import { paths } from '../routes.js'
import PageTransition from '../../shared/PageTransition.jsx'

// 사용자 영역: AI 상담, 혜택 탐색, 저장, 신청 준비 일정.
// 랜딩과 같은 상단 헤더·푸터를 쓰고 메뉴 항목만 다르다.
// 로그인 서버가 설정되어 있으면 로그인한 사람만 들어올 수 있다.
export default function UserLayout({ header, footer }) {
  const auth = useAuth()
  const location = useLocation()

  if (auth.enabled && auth.loading) {
    return (
      <div className="auth-page">
        <p className="auth-lead">로그인 상태를 확인하고 있어요…</p>
      </div>
    )
  }
  if (auth.enabled && !auth.user) {
    return (
      <Navigate
        to={paths.login}
        replace
        state={{ from: location.pathname + location.search }}
      />
    )
  }

  return (
    <div className="layout layout-user">
      {header}
      <main id="main">
        <PageTransition>
          <Outlet />
        </PageTransition>
      </main>
      {footer}
    </div>
  )
}
