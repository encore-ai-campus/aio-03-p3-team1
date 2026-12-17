// 데이터를 기다리는 동안 실제 화면과 같은 모양의 회색 자리를 보여 준다.
// 빙글 도는 아이콘보다 화면이 덜 흔들리고, 무엇이 나올지 미리 알 수 있다.

// 혜택 카드 모양 자리 (benefit-grid 안에 그대로 넣는다)
export function CardSkeletons({ count = 4 }) {
  return Array.from({ length: count }, (_, index) => (
    <div key={index} className="benefit-card skeleton-card" aria-hidden="true">
      <div className="bc-icon skeleton-block" />
      <div className="bc-main skeleton-body">
        <div className="skeleton-line short" />
        <div className="skeleton-line title-line" />
        <div className="skeleton-line" />
      </div>
      <div className="bc-side skeleton-side">
        <div className="skeleton-line pill" />
        <div className="skeleton-line pill wide-pill" />
      </div>
    </div>
  ))
}

// 화면 파일을 내려받는 동안 보여 주는 자리 (화면 전환 중 잠깐 보일 수 있음)
export function PageSkeleton() {
  return (
    <section
      className="container page-skeleton"
      role="status"
      aria-busy="true"
      aria-label="화면을 불러오는 중"
    >
      <div className="skeleton-line title" />
      <div className="skeleton-line wide" />
      <div className="benefit-grid">
        <CardSkeletons count={4} />
      </div>
    </section>
  )
}
