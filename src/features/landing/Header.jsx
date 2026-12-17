import { useEffect, useRef, useState } from 'react'
import Icon from '../../shared/Icon.jsx'
import { BrandMark, BrandName, brand } from '../../shared/Brand.jsx'

// 바깥을 누르거나 Esc를 누르면 열린 메뉴를 닫는다.
function useDismiss(open, close, refs) {
  useEffect(() => {
    if (!open) return

    function closeOutside(event) {
      if (!refs.some((ref) => ref.current?.contains(event.target))) close()
    }

    function closeOnEscape(event) {
      if (event.key === 'Escape') {
        close()
        refs[0].current?.focus()
      }
    }

    document.addEventListener('pointerdown', closeOutside)
    document.addEventListener('keydown', closeOnEscape)
    return () => {
      document.removeEventListener('pointerdown', closeOutside)
      document.removeEventListener('keydown', closeOnEscape)
    }
  }, [open, close, refs])
}

// 랜딩과 사용자 영역이 함께 쓰는 상단 헤더.
// items: 서비스 메뉴 [{ key, label, onClick, active, badge }]
// alerts: 신청 준비 알림 { count, items: [{ key, title, meta, urgent, onClick }], onViewAll, active }
// accountItems: 내 계정 메뉴 [{ key, label, icon, onClick, active, badge }]
export default function Header({
  items,
  alerts,
  accountItems = [],
  userEmail,
  onLogout,
  onHome,
  onLogin,
  onStart,
}) {
  // 한 번에 하나만 열린다: 'menu'(모바일) | 'alerts' | 'account' | null
  const [open, setOpen] = useState(null)
  const menu = useRef(null)
  const toggle = useRef(null)
  const alertsToggle = useRef(null)
  const alertsPanel = useRef(null)
  const accountToggle = useRef(null)
  const accountPanel = useRef(null)
  const [refs] = useState(() => ({
    menu: [toggle, menu],
    alerts: [alertsToggle, alertsPanel],
    account: [accountToggle, accountPanel],
  }))
  const [close] = useState(() => () => setOpen(null))

  useDismiss(open === 'menu', close, refs.menu)
  useDismiss(open === 'alerts', close, refs.alerts)
  useDismiss(open === 'account', close, refs.account)

  function flip(name) {
    setOpen((current) => (current === name ? null : name))
  }

  function run(action) {
    setOpen(null)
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

  // 데모 모드(로그인 없음)에서도 내 메뉴는 보여 준다.
  const hasAccount = Boolean(userEmail) || accountItems.length > 0
  const accountActive = accountItems.some((item) => item.active)
  const accountBadge = accountItems.reduce(
    (sum, item) => sum + (item.badge ?? 0),
    0,
  )

  function renderAccountItems(className) {
    return accountItems.map(({ key, label, icon, onClick, active, badge }) => (
      <button
        key={key}
        type="button"
        className={className + (active ? ' active' : '')}
        aria-current={active ? 'page' : undefined}
        onClick={() => run(onClick)}
      >
        {icon && <Icon name={icon} />}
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
            {alerts && (
              <div className="pop">
                <button
                  type="button"
                  ref={alertsToggle}
                  className={'bell' + (alerts.active ? ' active' : '')}
                  aria-label={`${alerts.title ?? '신청 준비 알림'} ${alerts.count}건`}
                  aria-haspopup="true"
                  aria-expanded={open === 'alerts'}
                  aria-controls="alertsMenu"
                  onClick={() => flip('alerts')}
                >
                  <Icon name="bell" />
                  {alerts.count > 0 && (
                    <span className="bell-count">
                      {alerts.count > 9 ? '9+' : alerts.count}
                    </span>
                  )}
                </button>
                <div
                  className="pop-panel alerts-panel"
                  id="alertsMenu"
                  ref={alertsPanel}
                  hidden={open !== 'alerts'}
                >
                  <p className="pop-title">
                    {alerts.title ?? '신청 준비 일정'} <span>{alerts.count}건</span>
                    {alerts.onReadAll && (
                      <button type="button" className="pop-read" onClick={() => run(alerts.onReadAll)}>
                        모두 읽음
                      </button>
                    )}
                  </p>
                  {alerts.items.length ? (
                    <ul className="alert-list">
                      {alerts.items.map((item) => (
                        <li key={item.key}>
                          <button
                            type="button"
                            className={item.urgent ? 'urgent' : item.fresh ? 'fresh' : undefined}
                            onClick={() => run(item.onClick)}
                          >
                            <strong>{item.title}</strong>
                            <span>{item.meta}</span>
                          </button>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="pop-empty">
                      일정에 담은 혜택이 없어요. 혜택 카드의 달력 버튼으로
                      담아 보세요.
                    </p>
                  )}
                  <button
                    type="button"
                    className="pop-more"
                    onClick={() => run(alerts.onViewAll)}
                  >
                    전체 일정 보기
                  </button>
                </div>
              </div>
            )}
            {hasAccount && (
              <div className="pop">
                <button
                  type="button"
                  ref={accountToggle}
                  className={'account-toggle' + (accountActive ? ' active' : '')}
                  aria-haspopup="true"
                  aria-expanded={open === 'account'}
                  aria-controls="accountMenu"
                  onClick={() => flip('account')}
                >
                  <span className="account-avatar" aria-hidden="true">
                    {userEmail ? (
                      userEmail[0].toUpperCase()
                    ) : (
                      <Icon name="person" />
                    )}
                  </span>
                  <span className="account-label">
                    {userEmail ? '내 계정' : '내 메뉴'}
                  </span>
                  {accountBadge > 0 && (
                    <span className="nav-count">{accountBadge}</span>
                  )}
                  <Icon name="chevron" />
                </button>
                <div
                  className="pop-panel account-menu"
                  id="accountMenu"
                  ref={accountPanel}
                  hidden={open !== 'account'}
                >
                  {userEmail && (
                    <p className="account-email" title={userEmail}>
                      {userEmail}
                    </p>
                  )}
                  {renderAccountItems('account-item')}
                  {onLogout && (
                    <button
                      type="button"
                      className="account-item logout"
                      onClick={() => run(onLogout)}
                    >
                      로그아웃
                    </button>
                  )}
                </div>
              </div>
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
              aria-label={open === 'menu' ? '메뉴 닫기' : '메뉴 열기'}
              aria-controls="mobileNav"
              aria-expanded={open === 'menu'}
              onClick={() => flip('menu')}
            >
              <Icon name="menu" />
            </button>
          </div>
        </div>
        <nav
          className={open === 'menu' ? 'mobile-nav open' : 'mobile-nav'}
          id="mobileNav"
          ref={menu}
          aria-label="모바일 메뉴"
        >
          {renderItems('')}
          {alerts && (
            <button type="button" onClick={() => run(alerts.onViewAll)}>
              <Icon name="bell" />
              신청 준비 일정
              {alerts.count > 0 && (
                <span className="nav-count">{alerts.count}</span>
              )}
            </button>
          )}
          {hasAccount && (
            <>
              <p className="mobile-nav-group" title={userEmail}>
                {userEmail ? '내 계정 · ' + userEmail : '내 메뉴'}
              </p>
              {renderAccountItems('')}
              {onLogout && (
                <button type="button" onClick={() => run(onLogout)}>
                  로그아웃
                </button>
              )}
            </>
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
