import { Suspense } from 'react'
import { useLocation } from 'react-router'
import { PageSkeleton } from './Skeleton.jsx'
import RouteErrorBoundary from './RouteErrorBoundary.jsx'

// 메뉴로 화면을 옮길 때마다 새 화면이 살짝 떠오르며 나타나게 한다.
// 주소(pathname)가 바뀌면 key가 바뀌어 등장 애니메이션이 다시 실행된다.
// 화면 파일을 아직 내려받는 중이면 같은 자리에서 PageSkeleton을 보여 준다.
// 움직임 줄이기 설정(prefers-reduced-motion)을 켠 사용자에게는 효과가 꺼진다(styles.css).
export default function PageTransition({ children }) {
  const { pathname } = useLocation()
  return (
    <div key={pathname} className="page-transition">
      <RouteErrorBoundary>
        <Suspense fallback={<PageSkeleton />}>{children}</Suspense>
      </RouteErrorBoundary>
    </div>
  )
}
