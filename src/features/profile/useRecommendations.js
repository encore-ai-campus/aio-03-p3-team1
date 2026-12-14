import { useEffect, useState } from 'react'
import { fetchRecommendations } from '../../shared/backend.js'
import { addBenefit } from '../benefits/benefitsData.js'

// 추천 혜택 서버 조회. 순서는 백엔드가 정한 그대로 쓴다.
export function useRecommendations({ enabled, kinds, refreshKey }) {
  const [state, setState] = useState({ items: [], total: 0, loading: enabled, error: '' })
  const kindKey = kinds.join(',')

  useEffect(() => {
    if (!enabled) return
    let active = true
    setState((current) => ({ ...current, loading: true, error: '' }))
    fetchRecommendations({ kinds: kindKey.split(',') })
      .then(({ items, total }) => {
        if (!active) return
        items.forEach(addBenefit)
        setState({ items, total, loading: false, error: '' })
      })
      .catch((error) => {
        if (!active) return
        setState({ items: [], total: 0, loading: false, error: error.message || '추천 혜택을 불러오지 못했어요.' })
      })
    return () => {
      active = false
    }
  }, [enabled, kindKey, refreshKey])

  return state
}
