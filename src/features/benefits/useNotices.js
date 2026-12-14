import { useEffect, useState } from 'react'
import { apiBaseUrl, isDemoMode } from '../../shared/config.js'
import { demoBenefits, setBenefits } from './benefitsData.js'

// 백엔드 공고 API를 불러와 화면용 혜택 목록으로 바꾼다.
// API가 아직 없거나(404) 실패하면 예시 공고를 그대로 쓴다.
//
// 기대하는 응답 (백엔드 notice 테이블 칸 기준, 팀원에게 요청한 형식)
// GET /api/v1/notices?limit=300&sort=deadline
// { items: [{ id, source, source_id, title, agency, target, region, category,
//             summary, deadline_type, deadline_text, deadline_end, conditions,
//             url, data_as_of }], total, data_as_of }
// 배열만 돌려줘도 동작한다.

const pageSize = 300

// 정부24 서비스분야 · 기업마당 지원분야 → 화면의 분야
const categoryMap = [
  [/고용|창업|교육|보육|인력/, '취업·교육', 'study'],
  [/주거|자립/, '주거·생활', 'home'],
  [/문화|환경|여가/, '주거·생활', 'culture'],
  [/기술|디지털|정보/, '디지털 전환', 'digital'],
  [/금융|경영|자금|수출|내수|판로/, '경영·자금', 'shop'],
  [/./, '주거·생활', 'home'],
]

const sidoNames = {
  서울: '서울', 부산: '부산', 대구: '대구', 인천: '인천', 광주: '광주',
  대전: '대전', 울산: '울산', 세종: '세종', 경기: '경기', 강원: '강원',
  충청북: '충북', 충북: '충북', 충청남: '충남', 충남: '충남',
  전라북: '전북', 전북: '전북', 전라남: '전남', 전남: '전남',
  경상북: '경북', 경북: '경북', 경상남: '경남', 경남: '경남', 제주: '제주',
}

function sidoOf(region) {
  if (!region || /전국/.test(region)) return null
  const hit = Object.keys(sidoNames).find((name) => region.startsWith(name))
  return hit ? sidoNames[hit] : null
}

function isBusiness(notice) {
  return (
    notice.source === 'bizinfo' ||
    /소상공인|법인|기업|사업자/.test(notice.target ?? '')
  )
}

// 지원조건 코드(JA…) → 화면 판정 함수(judge)가 쓰는 조건
function conditionsOf(notice, business) {
  const codes = Array.isArray(notice.conditions)
    ? notice.conditions
    : Object.keys(notice.conditions ?? {})
  const rows = []
  const sido = sidoOf(notice.region)
  if (sido) rows.push([business ? 'bizRegion' : 'region', sido])
  if (codes.includes('JA0327')) rows.push(['job', 'seeking'])
  else if (codes.includes('JA0326')) rows.push(['job', 'working'])
  if (codes.includes('JA0404')) rows.push(['household', 'one'])
  if (codes.includes('JA0412')) rows.push(['housing', 'rent'])
  if (codes.includes('JA0201') && !codes.includes('JA0203'))
    rows.push(['income', 'low'])
  if (codes.includes('JA1201')) rows.push(['industry', 'food'])
  // 나머지 세부 요건은 원문에서 확인하도록 항상 표시
  rows.push(['original'])
  return rows
}

export function toBenefit(notice) {
  const business = isBusiness(notice)
  const [, category, visual] = categoryMap.find(([pattern]) =>
    pattern.test(notice.category ?? ''),
  )
  const summary = (notice.summary ?? '').replace(/\s+/g, ' ').trim()
  return {
    id: String(notice.id ?? `${notice.source}-${notice.source_id}`),
    kind: business ? 'business' : 'personal',
    name: notice.title,
    category,
    value: notice.deadline_type === '상시신청' ? '상시 신청' : '지원 내용 확인',
    description: summary.length > 60 ? summary.slice(0, 60) + '…' : summary,
    due: notice.deadline_end ?? null,
    visual,
    agency: notice.agency ?? '',
    conditions: conditionsOf(notice, business),
    docs: [],
    source: notice.source,
    sourceName: notice.source === 'bizinfo' ? '기업마당' : '정부24',
    target: notice.target ?? '',
    summary,
    url: notice.url,
    deadlineText: notice.deadline_text,
    dataAsOf: notice.data_as_of,
  }
}

export function useNotices() {
  const [state, setState] = useState({
    source: 'demo',
    loading: !isDemoMode,
    dataAsOf: null,
    total: demoBenefits.length,
  })

  useEffect(() => {
    if (isDemoMode) return
    const controller = new AbortController()
    fetch(
      `${apiBaseUrl.replace(/\/$/, '')}/api/v1/notices?limit=${pageSize}&sort=deadline`,
      { signal: controller.signal },
    )
      .then((response) => {
        if (!response.ok) throw new Error(String(response.status))
        return response.json()
      })
      .then((body) => {
        const items = Array.isArray(body) ? body : (body.items ?? [])
        if (!items.length) throw new Error('empty')
        setBenefits(items.map(toBenefit), 'api')
        setState({
          source: 'api',
          loading: false,
          dataAsOf: body.data_as_of ?? items[0].data_as_of ?? null,
          total: body.total ?? items.length,
        })
      })
      .catch((error) => {
        if (error.name === 'AbortError') return
        // API 준비 전(404)·연결 실패: 예시 공고 유지
        setBenefits(demoBenefits, 'demo')
        setState((current) => ({ ...current, source: 'demo', loading: false }))
      })
    return () => controller.abort()
  }, [])

  return state
}
