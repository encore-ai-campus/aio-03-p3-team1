import { Link } from 'react-router'
import AppShell from './AppShell.jsx'
import RequestState from '../../shared/RequestState.jsx'
import { adminPaths, paths } from '../routes.js'

const nav = [
  { to: adminPaths.overview, label: '운영 요약', icon: 'home', end: true },
  { to: adminPaths.runs, label: '실행 이력·오류', icon: 'file' },
  { to: adminPaths.system, label: '서버·API 상태', icon: 'shield' },
  { to: adminPaths.deployments, label: '배포 이력', icon: 'refresh' },
]

// 관리자 운영 영역. 접근 제어는 3단계(인증)에서 연결한다.
export default function AdminLayout() {
  return (
    <AppShell
      tone="admin"
      brandSuffix="Admin"
      homeTo={adminPaths.overview}
      label="관리자 메뉴"
      nav={nav}
      sideFooter={<Link to={paths.home}>서비스 화면으로</Link>}
      topEnd={
        <span className="app-api-state">API 미연결 · 연동 준비 중</span>
      }
    />
  )
}

// 운영 화면 자리. 5단계에서 실제 화면으로 바뀐다.
export function AdminPending({ title }) {
  return (
    <section className="page-section">
      <h1 className="page-heading">{title}</h1>
      <RequestState
        status="disconnected"
        message="백엔드 API가 아직 연결되지 않아 표시할 실제 운영 데이터가 없습니다."
      />
    </section>
  )
}
