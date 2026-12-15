import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router'
import Icon from '../../shared/Icon.jsx'
import { BrandMark, BrandName } from '../../shared/Brand.jsx'
import PageTransition from '../../shared/PageTransition.jsx'

// 사용자·관리자 영역이 함께 쓰는 틀: 사이드바 + 상단바 + 본문.
// 900px 이하에서는 사이드바가 메뉴 버튼으로 여닫는 서랍이 된다.
export default function AppShell({
  tone,
  brandSuffix,
  homeTo,
  label,
  nav,
  sideFooter,
  topEnd,
}) {
  const [menuOpen, setMenuOpen] = useState(false)
  const { pathname } = useLocation()
  const current = nav.find(({ to, end }) =>
    end ? pathname === to : pathname.startsWith(to),
  )

  useEffect(() => setMenuOpen(false), [pathname])

  useEffect(() => {
    if (!menuOpen) return
    function closeOnEscape(event) {
      if (event.key === 'Escape') setMenuOpen(false)
    }
    document.addEventListener('keydown', closeOnEscape)
    return () => document.removeEventListener('keydown', closeOnEscape)
  }, [menuOpen])

  const sideId = tone + 'Side'

  return (
    <div className={'layout app-shell ' + tone}>
      <a className="skip" href="#main">
        본문으로 바로 가기
      </a>
      <aside className={menuOpen ? 'app-side open' : 'app-side'} id={sideId}>
        <Link className="brand app-brand" to={homeTo}>
          <BrandMark />
          <span>
            <BrandName suffix={brandSuffix} />
          </span>
        </Link>
        <nav className="app-nav" aria-label={label}>
          {nav.map(({ to, label: text, icon, end, badge }) => (
            <NavLink key={to} to={to} end={end} className="app-link">
              <Icon name={icon} />
              <span>{text}</span>
              {badge != null && <span className="app-badge">{badge}</span>}
            </NavLink>
          ))}
        </nav>
        {sideFooter && <div className="app-side-footer">{sideFooter}</div>}
      </aside>
      {menuOpen && (
        <button
          type="button"
          className="app-backdrop"
          aria-label="메뉴 닫기"
          onClick={() => setMenuOpen(false)}
        />
      )}
      <div className="app-body">
        <header className="app-top">
          <button
            type="button"
            className="icon-btn app-menu-toggle"
            aria-label={menuOpen ? '메뉴 닫기' : '메뉴 열기'}
            aria-controls={sideId}
            aria-expanded={menuOpen}
            onClick={() => setMenuOpen((open) => !open)}
          >
            <Icon name="menu" />
          </button>
          <strong className="app-title">{current?.label}</strong>
          <div className="app-top-end">{topEnd}</div>
        </header>
        <main id="main" className="app-main">
          <PageTransition>
            <Outlet />
          </PageTransition>
        </main>
      </div>
    </div>
  )
}
