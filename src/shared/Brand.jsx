// 서비스 이름은 확정 전이다. 이름을 바꿀 때는 이 파일과 index.html의 <title>만 고친다.
export const brand = {
  name: '혜택지킴이',
  suffix: 'AI',
  tagline: '내 일상에 필요한 지원, 혜택지킴이 AI',
}

export function BrandMark() {
  return (
    <span className="brand-mark" aria-hidden="true">
      <svg viewBox="0 0 36 41" fill="none">
        <path
          d="m18 2 15 6v10c0 9-9 16-15 20C12 34 3 27 3 18V8l15-6Z"
          fill="currentColor"
        />
        <path
          d="m11 20 5 5 10-12"
          stroke="var(--primary)"
          strokeWidth="3.4"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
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
