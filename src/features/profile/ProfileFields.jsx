import { useId } from 'react'

const unknown = ['unknown', '확인이 필요해요']
const personal = [
  { name: 'age', label: '만 나이', type: 'number', max: 120, required: true },
  { name: 'region', label: '거주 지역', required: true },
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
  { name: 'bizRegion', label: '사업장 소재지', required: true },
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
  {
    name: 'years',
    label: '영업 기간 (년)',
    type: 'number',
    max: 1000,
    required: true,
  },
  {
    name: 'revenue',
    label: '연 매출',
    options: [unknown, ['under', '3억 원 미만'], ['over', '3억 원 이상']],
  },
  { name: 'workers', label: '상시근로자 수 (명)', type: 'number', max: 1000 },
]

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
    return (
      <div className="field" key={field.name}>
        <label htmlFor={id}>{field.label}</label>
        {field.options ? (
          <select {...props} value={value || 'unknown'}>
            {field.options.map(([key, label]) => (
              <option key={key} value={key}>
                {label}
              </option>
            ))}
          </select>
        ) : (
          <input
            {...props}
            type={field.type ?? 'text'}
            min={field.type === 'number' ? 0 : undefined}
            max={field.max}
            maxLength={field.type === 'number' ? undefined : 50}
            value={
              field.type === 'number' && value === 'unknown'
                ? ''
                : (value ?? '')
            }
          />
        )}
      </div>
    )
  })
}
