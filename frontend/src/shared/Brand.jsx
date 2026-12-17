// 서비스 이름: 줍줍 (12/14 팀 확정). 이름을 바꿀 때는 이 파일과 index.html의 <title>만 고친다.
export const brand = {
  name: '줍줍',
  suffix: 'AI',
  // 부동산 '줍줍(무순위 청약)'과 헷갈리지 않게 무엇을 줍는지 함께 적는다.
  tagline: '흩어진 정부 지원금, 내 것만 골라 줍줍',
}

// 로고: 몸을 앞으로 숙여 바닥의 동전을 줍는 사람 (옆모습). 배경색은 .brand-mark가 칠한다.
// 같은 그림이 public/favicon.svg(브라우저 탭 아이콘)에도 있다.
export function BrandMark() {
  return (
    <span className="brand-mark" aria-hidden="true">
      <svg viewBox="0 0 40 40" fill="none">
        <path
          d="M6 33.5h28"
          stroke="#fff"
          strokeOpacity=".35"
          strokeWidth="1.4"
          strokeLinecap="round"
        />
        {/* 머리 */}
        <circle cx="26.6" cy="12.8" r="3.8" fill="#fff" />
        {/* 앞으로 숙인 등 */}
        <path
          d="M12 22Q15.5 15.5 23 15"
          stroke="#fff"
          strokeWidth="4.8"
          strokeLinecap="round"
        />
        {/* 다리 */}
        <path
          d="M12 22.2 10.8 32.4M12 22.2l4.4 10.2"
          stroke="#fff"
          strokeWidth="3.8"
          strokeLinecap="round"
        />
        {/* 동전으로 뻗은 팔 */}
        <path
          d="M22 16.2 25.6 27.6"
          stroke="#fff"
          strokeWidth="3.4"
          strokeLinecap="round"
        />
        <circle cx="26.8" cy="31" r="3" fill="#ffd34d" />
      </svg>
    </span>
  )
}

export function BrandName({ suffix = brand.suffix }) {
  return (
    <>
      {brand.name} <small>{suffix}</small>
    </>
  )
}
