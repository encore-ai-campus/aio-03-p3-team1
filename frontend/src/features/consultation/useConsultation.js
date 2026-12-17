import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { findBenefit, judge } from '../benefits/benefitsData.js'
import { initialProfile } from '../profile/profileData.js'
import {
  consultationSamples,
  detectConsultationIntent,
  getFollowUp,
  getReviewMessage,
  getStartingProfile,
} from './consultationDemo.js'
import { toVerdict } from '../../shared/backend.js'

export function useConsultation({
  profile,
  setProfile,
  onConditionUpdates,
  navigate,
  setKind,
  onToast,
  // api가 있으면(백엔드 연결·로그인) LangGraph 상담 API를 쓰고, 없으면 예시 대본으로 동작
  api = null,
  sessionKey = null,
}) {
  const [intent, setIntent] = useState(null)
  const [messages, setMessages] = useState([])
  const [draft, setDraft] = useState(profile)
  const [phase, setPhase] = useState('welcome')
  const [reviewed, setReviewed] = useState(false)
  const [candidates, setCandidates] = useState([])
  const [input, setInput] = useState('')
  const previousTurn = useRef(null)
  const sending = useRef(false)
  const owner = useRef(sessionKey)
  const timer = useRef(null)
  const pending = useRef(0)

  useEffect(() => () => window.clearTimeout(timer.current), [])

  function cancelReview() {
    window.clearTimeout(timer.current)
    timer.current = null
  }

  // 로그인 계정이 바뀌면 이전 대화와 아직 도착하지 않은 응답을 비운다.
  useLayoutEffect(() => {
    if (owner.current !== sessionKey) {
      owner.current = sessionKey
      reset(false)
    }
  }, [sessionKey])

  async function loadTrace(requestId) {
    let traceUpdate
    try {
      const trace = await api.trace(requestId)
      traceUpdate = { steps: trace.steps }
    } catch {
      traceUpdate = { traceError: true }
    }
    setMessages((history) => history.map((message) =>
      message.trace?.requestId === requestId
        ? { ...message, trace: { ...message.trace, ...traceUpdate } }
        : message,
    ))
  }

  async function sendLive(text) {
    if (sending.current) return
    sending.current = true
    const ticket = ++pending.current
    setInput('')
    setPhase('sending')
    setMessages((history) => [...history, { role: 'user', text }])
    try {
      const turn = await api.sendTurn(text, previousTurn.current, profile)
      if (ticket !== pending.current) return
      previousTurn.current = turn.turn_id
      const message = { role: 'assistant', text: turn.message }
      // 추가 질문이면 빠른 답 버튼(지역, 현재 상태, '그냥 보여줘' 등)을 함께 보여 준다.
      if (turn.choices?.length) message.choices = turn.choices
      if (turn.kind === 'results') {
        message.search = { recommended: turn.recommended_count, review: turn.review_count, turnId: turn.turn_id, total: turn.total_count, scope: turn.result_scope, topic: turn.search_topic }
        const result = turn.result
        message.candidates = result.candidates.map((candidate) => ({
          id: candidate.benefit_id,
          title: candidate.title,
          verdict: toVerdict(candidate.verdict),
          sourceUrl: candidate.source_url,
          checks: candidate.checks,
          recommendationReasons: candidate.recommendation_reasons ?? [],
        }))
        message.trace = {
          requestId: result.request_id,
          status: result.status,
          answerMode: result.answer_mode,
        }
        setCandidates(message.candidates)
        const kind = result.sources.some((source) => source.source === 'bizinfo')
          ? 'business' : 'personal'
        setKind(kind)
        setIntent(kind)
      }
      setMessages((history) => [...history, message])
      if (message.trace) loadTrace(message.trace.requestId)
      if (turn.condition_updates) await onConditionUpdates(turn.condition_updates)
    } catch (error) {
      if (ticket !== pending.current) return
      const message = { role: 'assistant', text: error.message || '상담 요청에 실패했어요. 다시 보내주세요.' }
      if (error.requestId) message.trace = { requestId: error.requestId, status: 'failed' }
      setMessages((history) => [...history, message])
      if (message.trace) loadTrace(message.trace.requestId)
      setInput((current) => current || text)
    } finally {
      if (ticket === pending.current) {
        sending.current = false
        setPhase('ready')
      }
    }
  }

  function start(nextIntent, customText) {
    const sample = consultationSamples[nextIntent]
    if (!sample) return
    if (api) {
      navigate('chat')
      sendLive(customText || sample.question)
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
    previousTurn.current = null
    sending.current = false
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
    if (api) return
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

    if (api) {
      sendLive(text)
      return
    }
    if (phase === 'reviewing') {
      onToast('조건을 확인하고 있어요. 잠시 후 입력해 주세요.')
      return
    }

    setInput('')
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

  // 추가 질문의 선택 버튼을 누르면 그 답을 다음 메시지로 보낸다.
  function choose(text) {
    if (api) sendLive(text)
  }

  return {
    intent,
    messages,
    draft,
    phase,
    reviewed,
    candidates,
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
    choose,
  }
}
