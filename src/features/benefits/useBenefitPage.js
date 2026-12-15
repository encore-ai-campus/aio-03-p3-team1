import { useEffect, useState } from 'react'
import { fetchBenefitPage } from '../../shared/backend.js'
import { addBenefit } from './benefitsData.js'

// 혜택 탐색 서버 페이지 조회 (20건씩). 백엔드가 검색·필터·정렬·판정을 처리한다.
export const PAGE_SIZE = 20

export function useBenefitPage({ enabled, kind, query, category, status, sort, page, refreshKey, consultationId }) {
  const [state, setState] = useState({ items: [], total: 0, loading: enabled, error: '' })
  // 검색어는 입력이 멈춘 뒤 0.3초 후에 보낸다.
  const [debounced, setDebounced] = useState(query)
  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(query.trim()), 300)
    return () => window.clearTimeout(timer)
  }, [query])

  useEffect(() => {
    if (!enabled) return
    let active = true
    setState((current) => ({ ...current, loading: true, error: '' }))
    fetchBenefitPage({ kind, query: debounced, category, status, sort, page, pageSize: PAGE_SIZE, consultationId })
      .then(({ items, total, conditions, scope, correctedQuery }) => {
        if (!active) return
        items.forEach(addBenefit)
        setState({ items, total, conditions, scope, correctedQuery, searched: debounced, loading: false, error: '' })
      })
      .catch((error) => {
        if (!active) return
        setState({ items: [], total: 0, loading: false, error: error.message || '공고를 불러오지 못했어요.' })
      })
    return () => {
      active = false
    }
  }, [enabled, kind, debounced, category, status, sort, page, refreshKey, consultationId])

  return state
}
