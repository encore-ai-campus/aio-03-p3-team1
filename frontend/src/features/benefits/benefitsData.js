import { fieldMap } from '../../shared/backend.js'

const demoDate = Date.parse('2026-12-10T00:00:00Z')
const dayMilliseconds = 86_400_000

// 남은 날짜 계산 기준일. 예시 공고는 시연 기준일(12/10), 실제 공고는 오늘.
let baseDate = demoDate

// 예시 공고. 백엔드 공고 API(GET /api/v1/notices)가 없거나 실패하면 이 목록을 쓴다.
export const demoBenefits = [
  {
    id: 'p1',
    kind: 'personal',
    name: '청년 구직활동 지원',
    category: '취업·교육',
    value: '월 50만 원',
    description: '새로운 일을 준비하는 시간을 응원해요.',
    due: '2026-12-18',
    visual: 'career',
    agency: '지역 청년지원기관 · 예시',
    conditions: [
      ['age', 19, 34],
      ['job', 'seeking'],
      ['income', 'low'],
    ],
    docs: ['구직활동계획서', '신분증 사본', '소득 구간 확인 자료'],
  },
  {
    id: 'p2',
    kind: 'personal',
    name: '청년 주거비 안심 지원',
    category: '주거·생활',
    value: '월 최대 20만 원',
    description: '혼자 사는 일상의 부담을 덜어봐요.',
    due: '2026-12-24',
    visual: 'home',
    agency: '지역 주거지원기관 · 예시',
    conditions: [
      ['age', 19, 39],
      ['region', '서울'],
      ['household', 'one'],
      ['housing', 'rent'],
      ['income', 'mid'],
    ],
    docs: ['임대차계약서', '가구 구성 확인 자료', '소득 구간 확인 자료'],
  },
  {
    id: 'p3',
    kind: 'personal',
    name: '새로운 직무 배우기',
    category: '취업·교육',
    value: '교육비 지원',
    description: '나에게 맞는 다음 직무를 준비해요.',
    due: '2026-12-28',
    visual: 'study',
    agency: '지역 직무교육기관 · 예시',
    conditions: [
      ['age', 18, 64],
      ['job', 'seeking'],
    ],
    docs: ['교육 신청서', '활동 상태 확인 자료'],
  },
  {
    id: 'p4',
    kind: 'personal',
    name: '일상 속 문화 이용권',
    category: '주거·생활',
    value: '연 15만 원',
    description: '마음에 여유를 더하는 작은 기회.',
    due: '2026-12-30',
    visual: 'culture',
    agency: '지역 문화지원기관 · 예시',
    conditions: [
      ['age', 19, 69],
      ['income', 'low'],
    ],
    docs: ['신분증 사본', '소득 구간 확인 자료'],
  },
  {
    id: 'p5',
    kind: 'personal',
    name: '중장년 새출발 교육',
    category: '취업·교육',
    value: '맞춤 교육 제공',
    description: '새로운 경력을 다시 그려보세요.',
    due: null,
    visual: 'study',
    agency: '지역 경력지원기관 · 예시',
    conditions: [
      ['age', 40, 64],
      ['job', 'seeking'],
    ],
    docs: ['교육 신청서', '경력 확인 자료'],
  },
  {
    id: 'b1',
    kind: 'business',
    name: '우리 가게 디지털 전환',
    category: '디지털 전환',
    value: '기기 도입 지원',
    description: '키오스크·테이블오더 도입 공고 예시.',
    due: '2026-12-22',
    visual: 'digital',
    agency: '소상공인 지원기관 · 예시',
    conditions: [
      ['bizRegion', '서울'],
      ['industry', 'food'],
      ['years', 1],
      ['revenue', 'under'],
      ['workers', 5],
      ['original'],
    ],
    docs: ['사업자등록증', '기기 견적서', '매출 증빙 자료'],
  },
  {
    id: 'b2',
    kind: 'business',
    name: '소상공인 경영안정 지원',
    category: '경영·자금',
    value: '자금 지원 공고',
    description: '지원 방식과 한도는 원문 확인 항목.',
    due: '2026-12-26',
    visual: 'shop',
    agency: '지역 소상공인 지원기관 · 예시',
    conditions: [
      ['industry', 'food'],
      ['years', 1],
      ['revenue', 'under'],
      ['workers', 5],
      ['original'],
    ],
    docs: ['사업자등록증', '매출 증빙 자료', '상시근로자 확인 자료'],
  },
  {
    id: 'b3',
    kind: 'business',
    name: '우리 동네 가게 환경 개선',
    category: '경영·자금',
    value: '시설 개선 지원',
    description: '사업장 환경 개선 관련 공고 예시.',
    due: '2026-12-29',
    visual: 'shop',
    agency: '지역 상권지원기관 · 예시',
    conditions: [['bizRegion', '서울'], ['years', 1], ['original']],
    docs: ['사업자등록증', '사업장 임대차계약서', '개선 비용 견적서'],
  },
]

// 화면이 읽는 공고 목록. ES 모듈의 live binding이라 setBenefits로 바꾸면
// 이 값을 import한 모든 화면이 다음 렌더링부터 새 목록을 읽는다.
export let benefits = demoBenefits
export let byId = Object.fromEntries(
  benefits.map((benefit) => [benefit.id, benefit]),
)

const demoById = Object.fromEntries(
  demoBenefits.map((benefit) => [benefit.id, benefit]),
)

// id로 공고 찾기. 실제 공고에 없으면 예시 공고에서 찾는다.
// (예시 상담 대본·예전에 저장한 예시 공고가 깨지지 않게)
export function findBenefit(id) {
  return byId[id] ?? demoById[id]
}

// 목록에 없던 공고 하나를 추가 (상담 결과에서 연 상세 등)
export function addBenefit(benefit) {
  byId = { ...byId, [benefit.id]: benefit }
}

// 실제 공고로 교체 (useBenefits에서 호출). source: 'api' | 'demo'
export function setBenefits(list, source = 'api') {
  benefits = list
  byId = Object.fromEntries(list.map((benefit) => [benefit.id, benefit]))
  if (source === 'api') {
    const today = new Date()
    baseDate = Date.UTC(today.getFullYear(), today.getMonth(), today.getDate())
  } else {
    baseDate = demoDate
  }
}

const valueLabels = {
  job: { seeking: '구직 중', working: '재직 중', student: '학생' },
  income: {
    low: '중위소득 50% 이하',
    mid: '중위소득 51~100%',
    high: '중위소득 100% 초과',
  },
  household: { one: '1인 가구', family: '가족과 거주' },
  housing: { rent: '무주택 임차', own: '주택 소유' },
  industry: { food: '음식점업', retail: '소매업', other: '기타 업종' },
  revenue: { under: '연 매출 3억 원 미만', over: '연 매출 3억 원 이상' },
}

const fieldLabels = {
  age: '연령',
  region: '거주지',
  job: '현재 상태',
  income: '가구 소득',
  household: '가구 형태',
  housing: '주거 상태',
  bizRegion: '사업장 소재지',
  industry: '업종',
  years: '영업 기간',
  revenue: '연 매출',
  workers: '상시근로자',
}

export const verdictLabels = {
  pass: '기본 조건 일치',
  need: '확인 필요',
  fail: '조건 미충족',
}

const valueUnits = { age: '세', years: '년', workers: '명' }

export function isUnknown(value) {
  return value == null || value === '' || value === 'unknown'
}

export function valueText(field, value) {
  if (isUnknown(value)) return '확인 필요'
  return (
    valueLabels[field]?.[value] ?? String(value) + (valueUnits[field] ?? '')
  )
}

// 수집 시각(ISO) → '2026.12.13 12:49' (한국 시간)
export function formatStamp(iso) {
  if (!iso) return '확인 필요'
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return '확인 필요'
  const parts = new Intl.DateTimeFormat('ko-KR', {
    timeZone: 'Asia/Seoul',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).formatToParts(date)
  const get = (type) => parts.find((part) => part.type === type)?.value
  return `${get('year')}.${get('month')}.${get('day')} ${get('hour')}:${get('minute')}`
}

export function dateLabel(due) {
  if (!due) return '일정 확인 필요'
  const [, month, day] = due.split('-')
  return Number(month) + '.' + Number(day)
}

export function dayCount(due) {
  return due
    ? Math.round((Date.parse(due + 'T00:00:00Z') - baseDate) / dayMilliseconds)
    : 9999
}

function conditionText(field, expected, upperBound) {
  switch (field) {
    case 'age':
      return expected + '~' + upperBound + '세'
    case 'region':
      return expected + ' 거주'
    case 'bizRegion':
      return expected + ' 소재'
    case 'years':
      return expected + '년 이상'
    case 'workers':
      return expected + '명 미만'
    case 'income':
      return expected === 'low' ? '중위소득 50% 이하' : '중위소득 100% 이하'
    default:
      return valueText(field, expected)
  }
}

function matchesCondition(field, value, expected, upperBound) {
  switch (field) {
    case 'age':
      return Number(value) >= expected && Number(value) <= upperBound
    case 'region':
    case 'bizRegion':
      return String(value).includes(expected)
    case 'years':
      return Number(value) >= expected
    case 'workers':
      return Number(value) < expected
    case 'income':
      return value === 'low' || (expected === 'mid' && value === 'mid')
    default:
      return value === expected
  }
}

// 원문 세부 요건 안내: 줍줍은 찾아서 1차로 거르고, 최종 자격은 원문(공식 창구)에서 확인
const originalNote = '줍줍이 찾은 공고예요. 세부 자격은 원문에서 최종 확인해 주세요.'

// 백엔드 판정(checks)을 화면 판정표 형식으로 바꾼다.
const serverStatus = { match: 'pass', not_match: 'fail', needs_review: 'need' }
function judgeFromServer(item, profile) {
  const rows = item.serverChecks.map((check) => {
    // 추천 혜택에서 백엔드가 확인한 신청 대상(개인·가구)
    if (check.field === 'target') {
      return {
        label: '신청 대상',
        condition: check.reason,
        value: '개인·가구',
        status: serverStatus[check.status] ?? 'need',
      }
    }
    // 장애인·산재근로자 등 내 조건만으로는 알 수 없는 대상
    if (check.field === 'special_group') {
      return {
        label: '신청 대상',
        condition: check.reason,
        value: '확인 필요',
        status: serverStatus[check.status] ?? 'need',
      }
    }
    const field = fieldMap[check.field]
    return {
      label: field ? fieldLabels[field] : '원문 세부 요건',
      condition: field ? check.reason : originalNote,
      value: field ? valueText(field, profile[field]) : '공고 원문에서 확인',
      status: serverStatus[check.status] ?? 'need',
      original: !field,
    }
  })
  return { rows, verdict: item.serverVerdict ?? 'need' }
}

export function judge(item, profile) {
  if (item.serverChecks) return judgeFromServer(item, profile)
  const rows = item.conditions.map(([field, expected, upperBound]) => {
    if (field === 'original') {
      return {
        label: '원문 세부 요건',
        condition: item.source ? originalNote : '공고별 세부 조건 확인',
        value: item.source ? '공고 원문에서 확인' : '아직 연결되지 않음',
        status: 'need',
        original: true,
      }
    }

    const value = profile[field]
    let status = 'need'
    if (!isUnknown(value)) {
      status = matchesCondition(field, value, expected, upperBound)
        ? 'pass'
        : 'fail'
    }
    return {
      label: fieldLabels[field],
      condition: conditionText(field, expected, upperBound),
      value: valueText(field, value),
      status,
    }
  })

  if (rows.some((row) => row.status === 'fail'))
    return { rows, verdict: 'fail' }
  if (rows.some((row) => row.status === 'need'))
    return { rows, verdict: 'need' }
  return { rows, verdict: 'pass' }
}

export function usesPreviousData(item, mode) {
  // 실제 공고: 백엔드가 이전 수집 자료를 줬는지(freshness)로 판단
  if (item.freshness) return item.freshness === 'previous'
  return mode === 'fallback' && item.kind === 'business'
}

const verdictRank = { pass: 0, need: 1, fail: 2 }

export function filterBenefits({ kind, mode, filters, profile }) {
  if (mode === 'empty' || (mode === 'error' && kind === 'business')) return []

  const query = filters.query.trim()
  const selected = benefits
    .filter((item) => item.kind === kind)
    .filter(
      (item) =>
        filters.category === '전체' || item.category === filters.category,
    )
    .filter(
      (item) =>
        !query ||
        (item.name + item.category + item.description).includes(query),
    )
    .map((item) => ({ item, verdict: judge(item, profile).verdict }))
    .filter(
      ({ verdict }) => filters.status === 'all' || filters.status === verdict,
    )

  return selected
    .sort((a, b) => {
      if (filters.sort === 'name')
        return a.item.name.localeCompare(b.item.name, 'ko')
      const byDue = dayCount(a.item.due) - dayCount(b.item.due)
      return filters.sort === 'match'
        ? verdictRank[a.verdict] - verdictRank[b.verdict] || byDue
        : byDue
    })
    .map(({ item }) => item)
}
