import { apiFetch } from './apiClient.js'
import { readSession } from './session.js'

// 백엔드 API 연결 모음. 화면 데이터 형식 ↔ 백엔드 형식 변환도 여기서 한다.
// 백엔드 문서: aio-03-p3-1team-backend README (/api/v1/benefits, /api/v1/me, /api/v1/consultations)

export function isLoggedIn() {
  return Boolean(readSession()?.accessToken)
}

// ── 조건: 화면 profile ↔ 백엔드 ConfirmedConditions ──────────────────────
const known = (value) =>
  value === '' || value == null || value === 'unknown' ? undefined : value
const number = (value) => {
  const parsed = Number.parseInt(value, 10)
  return Number.isInteger(parsed) && parsed >= 0 ? parsed : undefined
}
const compact = (object) => {
  const entries = Object.entries(object).filter(([, value]) => value !== undefined)
  return entries.length ? Object.fromEntries(entries) : null
}

// 기준 중위소득 구간 코드(정부24) → 화면의 세 구간
export const incomeBands = {
  JA0201: 'low',
  JA0202: 'mid',
  JA0203: 'mid',
  JA0204: 'high',
  JA0205: 'high',
}

// 자세한 소득 구간을 알면 함께 보내 상담에서 다시 묻지 않게 한다.
// 조건 창에서 넓은 구간만 바꿔 서로 맞지 않으면 예전 코드를 지운다(null).
function incomeCode(profile) {
  if (known(profile.income) === undefined) return undefined
  if (incomeBands[profile.incomeCode] === profile.income) return profile.incomeCode
  return profile.income === 'low' ? 'JA0201' : null
}

export function toConditions(profile) {
  return {
    personal: compact({
      residence: known(profile.region?.trim()),
      age_years: number(profile.age),
      income_band: known(profile.income),
      income_code: incomeCode(profile),
      employment_status: known(profile.job),
      household_type: known(profile.household),
      housing_status: known(profile.housing),
    }),
    business: compact({
      location: known(profile.bizRegion?.trim()),
      industry: known(profile.industry),
      operating_years: number(profile.years),
      employee_count: number(profile.workers),
      annual_revenue_band: known(profile.revenue),
    }),
  }
}

export function fromConditions(conditions) {
  const personal = conditions?.personal ?? {}
  const business = conditions?.business ?? {}
  const text = (value) => (value == null ? undefined : String(value))
  return Object.fromEntries(
    Object.entries({
      region: personal.residence,
      age: text(personal.age_years),
      income: incomeBands[personal.income_code] ?? personal.income_band,
      incomeCode: personal.income_code ?? (personal.income_band ? null : undefined),
      job: personal.employment_status,
      household: personal.household_type,
      housing: personal.housing_status,
      bizRegion: business.location,
      industry: business.industry,
      years: text(business.operating_years),
      workers: text(business.employee_count),
      revenue: business.annual_revenue_band,
    }).filter(([key, value]) => (key === 'incomeCode' && value === null) || (value != null && value !== '')),
  )
}

// ── 혜택: 백엔드 BenefitItem → 화면 카드 형식 ───────────────────────────
const verdictMap = { match: 'pass', not_match: 'fail', needs_review: 'need' }
export const toVerdict = (verdict) => verdictMap[verdict] ?? 'need'

// 백엔드 조건 칸 → 화면 조건 칸 (판정표의 '내 정보' 표시용)
export const fieldMap = {
  age_years: 'age',
  residence: 'region',
  income_band: 'income',
  employment_status: 'job',
  household_type: 'household',
  housing_status: 'housing',
  location: 'bizRegion',
  industry: 'industry',
  operating_years: 'years',
  employee_count: 'workers',
  annual_revenue_band: 'revenue',
  annual_revenue_krw: 'revenue',
}

// 정부24 서비스분야 · 기업마당 지원분야 → 화면의 분야와 그림
// (분야 이름은 필터와 맞춰 그대로 두고, 그림만 원래 분류에 맞게 세분)
const categoryMap = [
  [/보육|교육/, '취업·교육', 'study'],
  [/고용|인력/, '취업·교육', 'career'],
  [/창업/, '취업·교육', 'startup'],
  [/주거|자립/, '주거·생활', 'home'],
  [/문화|환경|여가/, '주거·생활', 'culture'],
  [/생활안정/, '주거·생활', 'money'],
  [/보건|의료/, '주거·생활', 'health'],
  [/임신|출산|보호|돌봄/, '주거·생활', 'care'],
  [/행정|안전/, '주거·생활', 'safety'],
  [/농림|축산|어업/, '주거·생활', 'farm'],
  [/기술|디지털|정보/, '디지털 전환', 'tech'],
  [/수출/, '경영·자금', 'export'],
  [/금융|자금/, '경영·자금', 'money'],
  [/내수|판로/, '경영·자금', 'shop'],
  [/경영/, '경영·자금', 'chart'],
  [/./, '주거·생활', 'home'],
]

// 공공 API 값의 '||' 구분자를 화면용 ' · '로 바꾼다.
const clean = (value) =>
  value
    ? String(value)
        .split('||')
        .map((part) => part.trim())
        .filter(Boolean)
        .join(' · ')
    : ''

const submitDocuments = (item) =>
  (item.documents ?? []).filter((document) => (document.kind ?? 'submit') === 'submit')

export function toBenefit(item) {
  const [, category, visual] = categoryMap.find(([pattern]) =>
    pattern.test(item.category ?? ''),
  ) ?? categoryMap.at(-1)
  const summary = (item.summary ?? '').replace(/\s+/g, ' ').trim()
  return {
    id: item.benefit_id,
    kind: item.kind,
    name: item.title,
    category,
    value:
      item.deadline_type === '상시신청'
        ? '상시 신청'
        : clean(item.apply_method) || '지원 내용 확인',
    description: summary.length > 60 ? summary.slice(0, 60) + '…' : summary,
    due: item.application_deadline ?? null,
    visual,
    agency: item.agency ?? '',
    // 화면 판정 함수(judge)는 serverChecks가 있으면 백엔드 판정을 그대로 쓴다.
    conditions: [],
    serverVerdict: toVerdict(item.verdict),
    serverChecks: item.checks ?? [],
    recommendationReasons: item.recommendation_reasons ?? [],
    // 직접 내야 하는 서류만 체크리스트로, 공무원이 확인하는 서류는 따로 보여 준다.
    documents: (item.documents ?? []).map((document) => ({
      id: document.id,
      title: document.title,
      kind: document.kind ?? 'submit',
      group: document.group ?? null,
      optional: Boolean(document.optional),
      url: document.url ?? null,
    })),
    docs: submitDocuments(item).map((document) => document.title),
    documentIds: submitDocuments(item).map((document) => document.id),
    // 해당되는 사람만 내는 서류 표시 (docs와 같은 순서)
    docOptional: submitDocuments(item).map((document) => Boolean(document.optional)),
    applyUrl: item.apply_url ?? null,
    source: item.source,
    sourceName: item.source === 'bizinfo' ? '기업마당' : '정부24',
    target: clean(item.target),
    summary,
    url: item.source_url,
    deadlineText: item.application_period,
    applyMethod: clean(item.apply_method),
    freshness: item.freshness,
    closed: item.is_closed,
    dataAsOf: item.collected_at,
  }
}

// ── API 호출 ─────────────────────────────────────────────────────────
// 로그인했으면 토큰을 붙여서 내 조건 기준 판정을 받고, 아니면 판정 없이 받는다.
function call(path, options) {
  return apiFetch(path, options)
}

export async function fetchBenefits({ pageSize = 100 } = {}) {
  const query = (kind) =>
    call(`/api/v1/benefits?kind=${kind}&sort=deadline&page_size=${pageSize}`)
  const pages = await Promise.all([query('personal'), query('business')])
  return {
    items: pages.flatMap((page) => page.items).map(toBenefit),
    total: pages.reduce((sum, page) => sum + page.total, 0),
    totals: { personal: pages[0].total, business: pages[1].total },
    sources: pages.flatMap((page) => page.sources ?? []),
  }
}

export async function fetchBenefit(id) {
  return toBenefit(await call(`/api/v1/benefits/${encodeURIComponent(id)}`))
}

export const getConditions = () => call('/api/v1/me/conditions')

export const saveConditions = (profile) =>
  call('/api/v1/me/conditions', { method: 'PATCH', body: toConditions(profile) })

export function saveChatConditions(updates) {
  const body = {}
  for (const [group, fields] of Object.entries(updates)) {
    if (fields) body[group] = Object.fromEntries(Object.entries(fields).filter(([, value]) => value != null))
  }
  return call('/api/v1/me/conditions', { method: 'PATCH', body })
}

// 저장·일정·서류 체크 상태 → 화면 savedData 형식
export async function getBenefitStates() {
  const { items } = await call('/api/v1/me/benefits')
  return {
    saved: items.filter((item) => item.saved).map((item) => item.benefit_id),
    scheduled: items
      .filter((item) => item.planned)
      .map((item) => item.benefit_id),
    docs: Object.fromEntries(
      items
        .filter((item) => Object.keys(item.document_checks ?? {}).length)
        .map((item) => [item.benefit_id, item.document_checks]),
    ),
  }
}

export const patchBenefitState = (id, patch) =>
  call(`/api/v1/me/benefits/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    body: patch,
  })

export const sendConsultationTurn = (message, previousTurnId, profile) =>
  call('/api/v1/consultations/turns', {
    method: 'POST',
    body: {
      message,
      ...(previousTurnId
        ? { previous_turn_id: previousTurnId }
        : { confirmed_conditions: toConditions(profile) }),
    },
  })

// 상담 처리 기록 (에이전트 단계: PLAN → PERSONAL/BUSINESS → VERIFY → RESPONSE)
export const getTrace = (requestId) =>
  call(`/api/v1/consultations/${encodeURIComponent(requestId)}/trace`)

// 혜택 탐색 한 페이지 (검색·분야·판정·정렬은 백엔드가 처리)
const sortMap = { due: 'deadline', match: 'match', name: 'name' }
const verdictParam = { pass: 'match', need: 'needs_review', fail: 'not_match' }
export async function fetchBenefitPage({ kind, query, category, status, sort, page, pageSize, consultationId }) {
  const params = new URLSearchParams({
    kind,
    sort: sortMap[sort] ?? 'deadline',
    page: String(page),
    page_size: String(pageSize),
  })
  if (query || consultationId) params.set('q', query ?? '')
  if (category && category !== '전체') params.set('category', category)
  if (status && status !== 'all') params.set('verdict', verdictParam[status])
  const endpoint = consultationId
    ? '/api/v1/consultations/turns/' + encodeURIComponent(consultationId) + '/benefits'
    : '/api/v1/benefits'
  const result = await call(endpoint + '?' + params)
  return {
    items: result.items.map(toBenefit),
    total: result.total,
    conditions: result.conditions,
    scope: result.scope,
    correctedQuery: result.corrected_query ?? '',
  }
}

// 백엔드 분야 값(정부24 서비스분야 · 기업마당 지원분야) — 탐색 화면 분야 선택에 쓴다.
export const serverCategories = {
  personal: ['생활안정', '주거·자립', '보육·교육', '고용·창업', '보건·의료', '임신·출산', '보호·돌봄', '문화·환경', '행정·안전', '농림축산어업'],
  business: ['금융', '기술', '인력', '수출', '내수', '창업', '경영', '기타'],
}

// 추천 혜택: 로그인했으면 백엔드가 내 조건(지역·대상)으로 거르고
// 지역 일치 → 조건 키워드 → 마감 임박 순으로 정렬해 준다. 마감된 공고는 빠진다.
export async function fetchRecommendations({ kinds, pageSize = 100 }) {
  const pages = await Promise.all(
    kinds.map((kind) =>
      call(`/api/v1/benefits?kind=${kind}&recommended=true&page_size=${pageSize}`),
    ),
  )
  return {
    items: pages.flatMap((page) => page.items).map(toBenefit),
    total: pages.reduce((sum, page) => sum + page.total, 0),
  }
}
