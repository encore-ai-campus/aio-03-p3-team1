import { useEffect, useRef, useState } from 'react'
import { findBenefit, judge } from '../benefits/benefitsData.js'
import { initialProfile } from '../profile/profileData.js'
import {
  consultationSamples,
  detectConsultationIntent,
  getFollowUp,
  getReviewMessage,
  getStartingProfile,
} from './consultationDemo.js'
import { fromConditions, toVerdict } from '../../shared/backend.js'

export function useConsultation({
  profile,
  setProfile,
  navigate,
  setKind,
  onToast,
  // api가 있으면(백엔드 연결·로그인) LangGraph 상담 API를 쓰고, 없으면 예시 대본으로 동작
  api = null,
}) {
  const [intent, setIntent] = useState(null)
  const [messages, setMessages] = useState([])
  const [draft, setDraft] = useState(profile)
  const [phase, setPhase] = useState('welcome')
  const [reviewed, setReviewed] = useState(false)
  const [candidates, setCandidates] = useState([])
  const [input, setInput] = useState('')
  const [question, setQuestion] = useState('')
  const [trace, setTrace] = useState(null)
  const timer = useRef(null)
  const pending = useRef(0)

  useEffect(() => () => window.clearTimeout(timer.current), [])

  function cancelReview() {
    window.clearTimeout(timer.current)
    timer.current = null
  }

  // ── 백엔드(LangGraph) 상담 ───────────────────────────────
  // 1) 질문에서 조건 뽑기(conditions/extract) → 빠진 조건만 입력받기
  async function startLive(text) {
    cancelReview()
    const ticket = ++pending.current
    setQuestion(text)
    setReviewed(false)
    setCandidates([])
    setTrace(null)
    setInput('')
    setPhase('extracting')
    setMessages([{ role: 'user', text }])
    navigate('chat')
    try {
      const result = await api.extract(text, profile)
      if (ticket !== pending.current) return
      const conditions = { ...profile, ...fromConditions(result.suggested_conditions) }
      const nextIntent = result.scope === 'both' ? 'business' : 'personal'
      setKind(nextIntent)
      setProfile(conditions)
      setDraft(conditions)
      setIntent(nextIntent)
      setMessages((current) => [
        ...current,
        { role: 'assistant', text: result.message },
      ])
      setPhase('editing')
    } catch (error) {
      if (ticket !== pending.current) return
      setPhase(intent ? 'editing' : 'welcome')
      setMessages((current) => [
        ...current,
        {
          role: 'assistant',
          text: '지금은 상담 서버에 연결하지 못했어요. 잠시 후 다시 시도해 주세요.',
        },
      ])
      onToast(error.message || '상담 서버에 연결하지 못했어요.')
    }
  }

  // 2) 확인한 조건으로 상담(POST /api/v1/consultations) → 답변과 후보 혜택
  async function reviewLive(conditions) {
    const ticket = ++pending.current
    setReviewed(true)
    setCandidates([])
    setPhase('reviewing')
    try {
      const result = await api.consult(question, conditions)
      if (ticket !== pending.current) return
      setCandidates(
        result.candidates.map((candidate) => ({
          id: candidate.benefit_id ?? candidate.source + ':' + candidate.external_id,
          title: candidate.title,
          verdict: toVerdict(candidate.verdict),
          due: candidate.application_deadline,
        })),
      )
      setTrace({
        requestId: result.request_id,
        status: result.status,
        answerMode: result.answer_mode,
        sources: result.sources,
        missing: result.missing_fields,
        steps: null,
      })
      // 에이전트 처리 기록을 받아 단계별로 보여 준다 (실패해도 상담 결과는 그대로)
      if (api.trace) {
        api
          .trace(result.request_id)
          .then((detail) => {
            if (ticket !== pending.current) return
            setTrace((current) =>
              current ? { ...current, steps: detail.steps ?? [] } : current,
            )
          })
          .catch(() => {})
      }
      setMessages((current) => [
        ...current,
        { role: 'assistant', text: result.answer },
      ])
      setPhase('complete')
    } catch (error) {
      if (ticket !== pending.current) return
      setReviewed(false)
      setPhase('editing')
      onToast(error.message || '상담 결과를 받지 못했어요. 다시 시도해 주세요.')
    }
  }

  function start(nextIntent, customText) {
    const sample = consultationSamples[nextIntent]
    if (!sample) return
    if (api) {
      startLive(customText || sample.question)
      return
    }

    cancelReview()
    const conditions = getStartingProfile(
      nextIntent,
      customText,
      profile,
      initialProfile,
    )
    setKind(nextIntent === 'personal' ? 'personal' : 'business')
    setProfile(conditions)
    setDraft(conditions)
    setIntent(nextIntent)
    setReviewed(false)
    setCandidates([])
    setPhase('editing')
    setInput('')
    setMessages([
      { role: 'user', text: customText || sample.question },
      { role: 'assistant', text: sample.introduction },
    ])
    navigate('chat')
  }

  function reset(notify = true) {
    cancelReview()
    pending.current += 1
    setQuestion('')
    setTrace(null)
    setIntent(null)
    setPhase('welcome')
    setReviewed(false)
    setCandidates([])
    setMessages([])
    setInput('')
    if (notify) onToast('새 상담을 시작할 수 있어요. 저장한 혜택은 유지돼요.')
  }

  function edit(conditions = profile) {
    setDraft(conditions)
    setCandidates([])
    setPhase('editing')
  }

  function review(conditions = profile) {
    if (api) {
      if (intent && phase !== 'reviewing') reviewLive(conditions)
      return
    }
    if (!intent || timer.current !== null) return

    setReviewed(true)
    setCandidates([])
    setPhase('reviewing')
    const delay = window.matchMedia('(prefers-reduced-motion: reduce)').matches
      ? 100
      : 650
    timer.current = window.setTimeout(() => {
      timer.current = null
      const results = consultationSamples[intent].candidateIds.map((id) => {
        const item = findBenefit(id)
        return {
          id,
          title: item.name,
          verdict: judge(item, conditions).verdict,
        }
      })
      setCandidates(results)
      setMessages((current) => [
        ...current,
        { role: 'assistant', text: getReviewMessage(intent, conditions) },
      ])
      setPhase('complete')
    }, delay)
  }

  function updateDraft(field, value) {
    setDraft((previous) => ({ ...previous, [field]: value }))
  }

  function submit() {
    const conditions = Object.fromEntries(
      Object.entries(draft).map(([field, value]) => [
        field,
        typeof value === 'string' ? value.trim() : value,
      ]),
    )
    setProfile(conditions)
    review(conditions)
  }

  function send() {
    const text = input.trim()
    if (!text) return

    setInput('')
    if (phase === 'reviewing' || phase === 'extracting') {
      onToast('조건을 확인하고 있어요. 잠시 후 입력해 주세요.')
      return
    }

    // 백엔드 연결 시: 입력한 문장을 새 질문으로 상담을 시작한다.
    if (api) {
      startLive(text)
      return
    }

    const nextIntent = detectConsultationIntent(text)
    if (nextIntent) {
      start(nextIntent, text)
      return
    }

    const followUp = getFollowUp(intent, text)
    setMessages((current) => [
      ...current,
      { role: 'user', text },
      { role: 'assistant', text: followUp.message },
    ])
    if (followUp.updates) {
      const conditions = { ...profile, ...followUp.updates }
      setProfile(conditions)
      edit(conditions)
    }
  }

  return {
    intent,
    messages,
    draft,
    phase,
    reviewed,
    candidates,
    trace,
    live: Boolean(api),
    input,
    setInput,
    start,
    reset,
    edit,
    review,
    updateDraft,
    submit,
    send,
  }
}
