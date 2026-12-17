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

// ── 오늘의 줍줍 브리핑 ──────────────────────────────────────
// 지난번에 본 추천 목록을 이 브라우저에 기억해 두고, 새로 내 조건에 맞게 된 공고만 골라 알린다.
const seenKey = (userId) => 'jupjup-briefing-seen-v1:' + userId

function readSeen(userId) {
  try {
    return JSON.parse(window.localStorage.getItem(seenKey(userId)) ?? 'null')
  } catch {
    return null
  }
}

export function useBriefing({ enabled, userId, kinds, refreshKey }) {
  const recommended = useRecommendations({ enabled, kinds, refreshKey })
  const [seen, setSeen] = useState(() => (userId ? readSeen(userId) : null))

  useEffect(() => {
    setSeen(userId ? readSeen(userId) : null)
  }, [userId])

  const firstVisit = !seen
  // 기본 조건이 모두 맞는(pass) 공고만 '맞는 지원'으로 알린다.
  const fresh = recommended.items.filter(
    (item) => item.serverVerdict === 'pass' && (firstVisit || !seen.ids.includes(item.id)),
  )

  function markSeen() {
    if (!userId) return
    const next = { ids: recommended.items.map((item) => item.id), at: Date.now() }
    try {
      window.localStorage.setItem(seenKey(userId), JSON.stringify(next))
    } catch {
      // 저장할 수 없으면 이번 방문 동안만 기억한다.
    }
    setSeen(next)
  }

  return {
    loading: recommended.loading,
    error: recommended.error,
    items: recommended.items,
    fresh,
    firstVisit,
    lastSeenAt: seen?.at ?? null,
    markSeen,
  }
}
