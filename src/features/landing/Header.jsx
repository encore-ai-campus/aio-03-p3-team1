import { useEffect, useRef, useState } from 'react'
import Icon from '../../shared/Icon.jsx'

const mobileLinks = [
  ['explore', '혜택 탐색'],
  ['chat', 'AI 맞춤상담'],
  ['saved', '저장한 혜택'],
  ['plan', '신청 준비 일정'],
]

export default function Header({ view, savedCount, onNavigate, onScroll }) {
  const [openMenu, setOpenMenu] = useState(null)
  const desktopMenu = useRef(null)
  const desktopToggle = useRef(null)
  const mobileMenu = useRef(null)
  const mobileToggle = useRef(null)
  const mineIsOpen = openMenu === 'mine'
  const mobileIsOpen = openMenu === 'mobile'

  useEffect(() => {
    if (!openMenu) return

    const toggle = openMenu === 'mine' ? desktopToggle : mobileToggle
    const menu = openMenu === 'mine' ? desktopMenu : mobileMenu

    function closeOutside(event) {
      if (
        !toggle.current?.contains(event.target) &&
        !menu.current?.contains(event.target)
      ) {
        setOpenMenu(null)
      }
    }

    function closeOnEscape(event) {
      if (event.key === 'Escape') {
        setOpenMenu(null)
        toggle.current?.focus()
      }
    }

    document.addEventListener('pointerdown', closeOutside)
    document.addEventListener('keydown', closeOnEscape)
    return () => {
      document.removeEventListener('pointerdown', closeOutside)
      document.removeEventListener('keydown', closeOnEscape)
    }
  }, [openMenu])

  function navigate(nextView) {
    setOpenMenu(null)
    onNavigate(nextView)
  }

  function scrollToHow() {
    setOpenMenu(null)
    onScroll('how')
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
            style={{ background: 'none', padding: 0 }}
            aria-label="혜택지킴이 홈"
            onClick={() => navigate('home')}
          >
            <svg
              className="brand-mark"
              viewBox="0 0 36 41"
              fill="none"
              aria-hidden="true"
            >
              <path
                d="m18 2 15 6v10c0 9-9 16-15 20C12 34 3 27 3 18V8l15-6Z"
                fill="currentColor"
              />
              <path
                d="m11 20 5 5 10-12"
                stroke="#fff8ef"
                strokeWidth="3"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
            혜택지킴이 <small>AI</small>
          </button>
          <nav className="navigation" aria-label="주요 메뉴">
            <button
              type="button"
              className={view === 'explore' ? 'nav-btn active' : 'nav-btn'}
              aria-current={view === 'explore' ? 'page' : undefined}
              onClick={() => navigate('explore')}
            >
              혜택 탐색
            </button>
            <button
              type="button"
              className={view === 'chat' ? 'nav-btn active' : 'nav-btn'}
              aria-current={view === 'chat' ? 'page' : undefined}
              onClick={() => navigate('chat')}
            >
              AI 맞춤상담
            </button>
            <button type="button" className="nav-btn" onClick={scrollToHow}>
              이용 방법
            </button>
            <div className="mine-wrap">
              <button
                type="button"
                ref={desktopToggle}
                id="mineToggle"
                className={
                  view === 'saved' || view === 'plan'
                    ? 'nav-btn active'
                    : 'nav-btn'
                }
                aria-expanded={mineIsOpen}
                aria-controls="mineMenu"
                onClick={() => setOpenMenu(mineIsOpen ? null : 'mine')}
              >
                나의 혜택 <Icon name="chevron" />
              </button>
              <div
                className="mine-menu"
                id="mineMenu"
                ref={desktopMenu}
                hidden={!mineIsOpen}
              >
                <button
                  type="button"
                  aria-current={view === 'saved' ? 'page' : undefined}
                  onClick={() => navigate('saved')}
                >
                  <Icon name="heart" />
                  저장한 혜택{' '}
                  <span className="tiny-count" id="navSavedCount">
                    {savedCount}
                  </span>
                </button>
                <button
                  type="button"
                  aria-current={view === 'plan' ? 'page' : undefined}
                  onClick={() => navigate('plan')}
                >
                  <Icon name="calendar" /> 신청 준비 일정
                </button>
              </div>
            </div>
          </nav>
          <div className="header-end">
            <span className="demo-tag">화면 시연 · 예시 데이터</span>
            <button
              type="button"
              className="btn dark small"
              onClick={() => navigate('chat')}
            >
              상담 시작하기
            </button>
            <button
              type="button"
              ref={mobileToggle}
              id="mobileToggle"
              className="icon-btn menu-toggle"
              aria-label={mobileIsOpen ? '메뉴 닫기' : '메뉴 열기'}
              aria-controls="mobileNav"
              aria-expanded={mobileIsOpen}
              onClick={() => setOpenMenu(mobileIsOpen ? null : 'mobile')}
            >
              <Icon name="menu" />
            </button>
          </div>
        </div>
        <nav
          className={mobileIsOpen ? 'mobile-nav open' : 'mobile-nav'}
          id="mobileNav"
          ref={mobileMenu}
          aria-label="모바일 메뉴"
        >
          {mobileLinks.map(([linkView, label]) => (
            <button
              key={linkView}
              type="button"
              aria-current={view === linkView ? 'page' : undefined}
              onClick={() => navigate(linkView)}
            >
              {label}
            </button>
          ))}
        </nav>
      </header>
    </>
  )
}
