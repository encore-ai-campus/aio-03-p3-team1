export const initialProfile = {
  age: '29',
  region: '서울 관악구',
  job: 'seeking',
  income: 'unknown',
  household: 'one',
  housing: 'unknown',
  bizRegion: '서울 마포구',
  industry: 'food',
  years: '6',
  revenue: 'unknown',
  workers: 'unknown',
}

const labels = {
  job: { seeking: '구직 중', working: '재직 중', student: '학생' },
  income: {
    low: '중위소득 60% 이하',
    mid: '중위소득 61~100%',
    high: '중위소득 100% 초과',
  },
  household: { one: '1인 가구', family: '가족과 거주' },
  housing: { rent: '무주택 임차', own: '주택 소유' },
  industry: { food: '음식점업', retail: '소매업', other: '기타 업종' },
  revenue: { under: '연 매출 3억 원 미만', over: '연 매출 3억 원 이상' },
}
const units = { age: '세', years: '년', workers: '명' }

export function formatProfileValue(key, value) {
  if (value === '' || value === 'unknown' || value == null) return '확인 필요'
  return labels[key]?.[value] ?? String(value) + (units[key] ?? '')
}
