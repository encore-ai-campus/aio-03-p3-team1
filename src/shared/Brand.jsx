// 서비스 이름: 줍줍 (12/14 팀 확정). 이름을 바꿀 때는 이 파일과 index.html의 <title>만 고친다.
export const brand = {
  name: '줍줍',
  suffix: 'AI',
  // 부동산 '줍줍(무순위 청약)'과 헷갈리지 않게 무엇을 줍는지 함께 적는다.
  tagline: '흩어진 정부 지원금, 내 것만 골라 줍줍',
}

// 로고: 허리를 숙여 바닥의 동전을 줍는 사람 (옆모습). 배경색은 .brand-mark가 칠한다.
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
        <path
          d="M14 19Q19 13.5 24.5 17"
          stroke="#fff"
          strokeWidth="3.6"
          strokeLinecap="round"
        />
        <path
          d="M14 19l1 6.5-2 6.5M14 19l4 6.5v6.5"
          stroke="#fff"
          strokeWidth="3"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <circle cx="28" cy="19.6" r="3.5" fill="#fff" />
        <path
          d="M23.5 17.6l1.8 5.4.9 4.8"
          stroke="#fff"
          strokeWidth="2.6"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <circle cx="27.2" cy="31" r="2.7" fill="#ffd34d" />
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
