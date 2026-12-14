import { useEffect, useRef, useState } from 'react'
import Icon from '../../shared/Icon.jsx'
import { BrandMark, BrandName, brand } from '../../shared/Brand.jsx'

// 랜딩과 사용자 영역이 함께 쓰는 상단 헤더. 메뉴 항목만 영역별로 다르다.
// items: [{ key, label, onClick, active, badge }]
export default function Header({
  items,
  onHome,
  onLogin,
  onStart,
  userEmail,
  onLogout,
}) {
  const [menuOpen, setMenuOpen] = useState(false)
  const menu = useRef(null)
  const toggle = useRef(null)

  useEffect(() => {
    if (!menuOpen) return

    function closeOutside(event) {
      if (
        !toggle.current?.contains(event.target) &&
        !menu.current?.contains(event.target)
      ) {
        setMenuOpen(false)
      }
    }

    function closeOnEscape(event) {
      if (event.key === 'Escape') {
        setMenuOpen(false)
        toggle.current?.focus()
      }
    }

    document.addEventListener('pointerdown', closeOutside)
    document.addEventListener('keydown', closeOnEscape)
    return () => {
      document.removeEventListener('pointerdown', closeOutside)
      document.removeEventListener('keydown', closeOnEscape)
    }
  }, [menuOpen])

  function run(action) {
    setMenuOpen(false)
    action()
  }

  function renderItems(className) {
    return items.map(({ key, label, onClick, active, badge }) => (
      <button
        key={key}
        type="button"
        className={className + (active ? ' active' : '')}
        aria-current={active ? 'page' : undefined}
        onClick={() => run(onClick)}
      >
        {label}
        {badge != null && <span className="nav-count">{badge}</span>}
      </button>
    ))
  }

  return (
    <>
      <a className="skip" href="#main">
        본문으로 바로 가기
      </a>
      <header className="header">
        <div className="container header-inner">
          <button
            type="button"
            className="brand"
            aria-label={brand.name + ' ' + brand.suffix + ' 홈'}
            onClick={() => run(onHome)}
          >
            <BrandMark />
            <span>
              <BrandName />
            </span>
          </button>
          <nav className="navigation" aria-label="주요 메뉴">
            {renderItems('nav-btn')}
          </nav>
          <div className="header-end">
            {userEmail && (
              <span className="header-user" title={userEmail}>
                {userEmail}
              </span>
            )}
            {onLogout && (
              <button
                type="button"
                className="btn outline small"
                onClick={() => run(onLogout)}
              >
                로그아웃
              </button>
            )}
            {onLogin && (
              <button
                type="button"
                className="btn outline small"
                onClick={() => run(onLogin)}
              >
                로그인
              </button>
            )}
            <button
              type="button"
              className="btn small"
              onClick={() => run(onStart)}
            >
              AI 상담 시작
            </button>
            <button
              type="button"
              ref={toggle}
              className="icon-btn menu-toggle"
              aria-label={menuOpen ? '메뉴 닫기' : '메뉴 열기'}
              aria-controls="mobileNav"
              aria-expanded={menuOpen}
              onClick={() => setMenuOpen((open) => !open)}
            >
              <Icon name="menu" />
            </button>
          </div>
        </div>
        <nav
          className={menuOpen ? 'mobile-nav open' : 'mobile-nav'}
          id="mobileNav"
          ref={menu}
          aria-label="모바일 메뉴"
        >
          {renderItems('')}
          {onLogout && (
            <button type="button" onClick={() => run(onLogout)}>
              로그아웃
            </button>
          )}
          {onLogin && (
            <button type="button" onClick={() => run(onLogin)}>
              로그인
            </button>
          )}
          <button type="button" onClick={() => run(onStart)}>
            AI 상담 시작
          </button>
        </nav>
      </header>
    </>
  )
}
