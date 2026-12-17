import { useCallback, useEffect, useState } from 'react'
import { isDemoMode } from '../../shared/config.js'
import { fetchBenefit, fetchBenefits } from '../../shared/backend.js'
import { addBenefit, demoBenefits, setBenefits } from './benefitsData.js'

// 백엔드 혜택 API(GET /api/v1/benefits)를 불러와 화면 목록을 실제 공고로 바꾼다.
// 백엔드가 꺼져 있거나 실패하면 예시 공고를 그대로 쓴다.
// 로그인했으면 내 조건 기준 판정(verdict·checks)이 함께 온다.
export function useBenefits(userKey) {
  const [state, setState] = useState({
    source: 'demo',
    loading: !isDemoMode,
    // 목록을 새로 불러온 횟수. 목록이 바뀌면 따로 추가한 혜택이 지워지므로 다시 채울 때 쓴다.
    loads: 0,
    total: demoBenefits.length,
    sources: [],
  })
  const [version, setVersion] = useState(0)

  useEffect(() => {
    if (isDemoMode) return
    let active = true
    fetchBenefits()
      .then(({ items, total, totals, sources }) => {
        if (!active) return
        if (!items.length) throw new Error('empty')
        setBenefits(items, 'api')
        setState((current) => ({
          source: 'api',
          loading: false,
          loads: current.loads + 1,
          total,
          totals,
          sources,
        }))
      })
      .catch(() => {
        if (!active) return
        setBenefits(demoBenefits, 'demo')
        setState((current) => ({
          ...current,
          source: 'demo',
          loading: false,
          loads: current.loads + 1,
        }))
      })
    return () => {
      active = false
    }
    // 로그인 사용자가 바뀌거나(userKey) 조건을 저장하면(version) 다시 판정받는다.
  }, [userKey, version])

  const reload = useCallback(() => setVersion((value) => value + 1), [])

  // 목록에 없는 혜택(상담 결과 등)은 상세를 따로 불러와 추가한다.
  const ensure = useCallback(async (id) => {
    if (isDemoMode || !id || !id.includes('.')) return null
    const benefit = await fetchBenefit(id)
    addBenefit(benefit)
    setState((current) => ({ ...current }))
    return benefit
  }, [])

  return { ...state, version, reload, ensure }
}
