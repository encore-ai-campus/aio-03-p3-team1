import { useId } from 'react'
import { sidoList, sigunguBySido, splitRegion } from './benefitProfile.js'

const unknown = ['unknown', '확인이 필요해요']
const range = (from, to) => Array.from({ length: to - from + 1 }, (_, i) => from + i)
// 숫자 조건도 적지 않고 고르게 한다. 값은 숫자 그대로 저장해 판정에 쓴다.
const ageOptions = [['', '선택해 주세요'], ...range(0, 100).map((n) => [String(n), n + '세'])]
const yearOptions = [
  ['', '선택해 주세요'],
  ['0', '1년 미만'],
  ...range(1, 19).map((n) => [String(n), n + '년']),
  ['20', '20년 이상'],
]
const workerOptions = [
  unknown,
  ['0', '없음'],
  ...range(1, 4).map((n) => [String(n), n + '명']),
  ['5', '5~9명'],
  ['10', '10~49명'],
  ['50', '50~299명'],
  ['300', '300명 이상'],
]
const personal = [
  { name: 'age', label: '만 나이', numbers: ageOptions, required: true },
  { name: 'region', label: '거주 지역', region: true, required: true },
  {
    name: 'job',
    label: '현재 상태',
    options: [
      unknown,
      ['seeking', '구직 중'],
      ['working', '재직 중'],
      ['student', '학생'],
    ],
  },
  {
    name: 'household',
    label: '가구 형태',
    options: [unknown, ['one', '1인 가구'], ['family', '가족과 거주']],
  },
  {
    name: 'income',
    label: '가구 소득 구간',
    options: [
      ['unknown', '아직 잘 모르겠어요'],
      ['low', '기준 중위소득 60% 이하'],
      ['mid', '기준 중위소득 61~100%'],
      ['high', '기준 중위소득 100% 초과'],
    ],
  },
  {
    name: 'housing',
    label: '주거 상태',
    options: [unknown, ['rent', '무주택 임차'], ['own', '주택 소유']],
  },
]
const business = [
  { name: 'bizRegion', label: '사업장 소재지', region: true, required: true },
  {
    name: 'industry',
    label: '업종',
    options: [
      unknown,
      ['food', '음식점업'],
      ['retail', '소매업'],
      ['other', '기타 업종'],
    ],
  },
  { name: 'years', label: '영업 기간', numbers: yearOptions, required: true },
  {
    name: 'revenue',
    label: '연 매출',
    options: [unknown, ['under', '3억 원 미만'], ['over', '3억 원 이상']],
  },
  { name: 'workers', label: '상시근로자 수', numbers: workerOptions },
]

// 저장된 숫자가 목록 사이 값이면(예: 7명) 그 값을 포함하는 칸을 고른다.
function snap(value, options) {
  if (value === '' || value === 'unknown' || value == null) return ''
  const numbers = options.map(([key]) => key).filter((key) => /^\d+$/.test(key))
  const fit = numbers.filter((key) => Number(key) <= Number(value)).pop()
  return fit ?? numbers[0] ?? ''
}

// 지역: 시·도를 고르면 그 안의 시·군·구 목록이 나온다. "서울 관악구"처럼 합쳐 저장한다.
function RegionSelect({ id, name, value, required, onChange }) {
  const { sido, sigungu } = splitRegion(value)
  const list = sigunguBySido[sido] ?? []
  const options = sigungu && !list.includes(sigungu) ? [sigungu, ...list] : list
  return (
    <div className="field-pair">
      <select
        id={id}
        name={name}
        required={required}
        value={sido}
        aria-label="시·도"
        onChange={(event) => onChange(name, event.target.value)}
      >
        <option value="">시·도 선택</option>
        {sidoList.map((item) => (
          <option key={item} value={item}>
            {item}
          </option>
        ))}
      </select>
      <select
        name={name + '-sigungu'}
        value={sigungu}
        aria-label="시·군·구"
        disabled={!sido || !options.length}
        onChange={(event) =>
          onChange(name, [sido, event.target.value].join(' ').trim())
        }
      >
        <option value="">{sido && !options.length ? '전체' : '시·군·구 전체'}</option>
        {options.map((item) => (
          <option key={item} value={item}>
            {item}
          </option>
        ))}
      </select>
    </div>
  )
}

export default function ProfileFields({ kind, values, onChange }) {
  const groupId = useId()
  return (kind === 'business' ? business : personal).map((field) => {
    const id = groupId + '-' + field.name
    const value = values[field.name]
    const props = {
      id,
      name: field.name,
      required: field.required,
      onChange: (event) => onChange(field.name, event.target.value),
    }
    const options = field.options ?? field.numbers
    return (
      <div className={field.region ? 'field field-wide' : 'field'} key={field.name}>
        <label htmlFor={id}>{field.label}</label>
        {field.region ? (
          <RegionSelect
            id={id}
            name={field.name}
            value={value === 'unknown' ? '' : value}
            required={field.required}
            onChange={onChange}
          />
        ) : (
          <select
            {...props}
            value={field.numbers ? snap(value, options) || (field.required ? '' : 'unknown') : value || 'unknown'}
          >
            {options.map(([key, label]) => (
              <option key={key} value={key}>
                {label}
              </option>
            ))}
          </select>
        )}
      </div>
    )
  })
}
