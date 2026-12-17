import { NavLink } from 'react-router'
import { isDemoMode } from '../../shared/config.js'
import { paths } from '../routes.js'

const areas = [
  [paths.home, '랜딩'],
  [paths.app, '사용자 화면'],
  [paths.admin, '관리자 화면'],
]

// 시연용 영역 전환 바. 백엔드가 연결되면(데모 모드가 아니면) 표시하지 않는다.
export default function DemoSwitcher() {
  if (!isDemoMode) return null

  return (
    <div className="demo-switcher">
      <div className="demo-switcher-inner">
        <span className="demo-switcher-label">
          데모 모드 · 모든 데이터는 예시입니다
        </span>
        <nav aria-label="시연 영역 전환">
          {areas.map(([to, label]) => (
            <NavLink
              key={to}
              to={to}
              end={to === paths.home}
              className="demo-switcher-tab"
            >
              {label}
            </NavLink>
          ))}
        </nav>
      </div>
    </div>
  )
}
