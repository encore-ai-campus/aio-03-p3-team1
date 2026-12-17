import { Link, Outlet } from 'react-router'
import { paths } from '../routes.js'
import PageTransition from '../../shared/PageTransition.jsx'

// 비로그인 공개 영역: 브랜드 랜딩
export default function PublicLayout({ header, footer }) {
  return (
    <div className="layout layout-public">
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

export function NotFoundPage() {
  return (
    <section className="container not-found">
      <h1>페이지를 찾을 수 없어요</h1>
      <p>주소가 바뀌었거나 없는 페이지입니다.</p>
      <Link className="btn dark" to={paths.home}>
        홈으로 가기
      </Link>
    </section>
  )
}
