import { Outlet } from 'react-router'

// 사용자 영역: AI 상담, 혜택 탐색, 저장, 신청 준비 일정.
// 랜딩과 같은 상단 헤더·푸터를 쓰고 메뉴 항목만 다르다.
export default function UserLayout({ header, footer }) {
  return (
    <div className="layout layout-user">
      {header}
      <main id="main">
        <Outlet />
      </main>
      {footer}
    </div>
  )
}
