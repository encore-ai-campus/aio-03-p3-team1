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

export function useConsultation({
  profile,
  setProfile,
  navigate,
  setKind,
  onToast,
}) {
  const [intent, setIntent] = useState(null)
  const [messages, setMessages] = useState([])
  const [draft, setDraft] = useState(profile)
  const [phase, setPhase] = useState('welcome')
  const [reviewed, setReviewed] = useState(false)
  const [candidates, setCandidates] = useState([])
  const [input, setInput] = useState('')
  const timer = useRef(null)

  useEffect(() => () => window.clearTimeout(timer.current), [])

  function cancelReview() {
    window.clearTimeout(timer.current)
    timer.current = null
  }

  function start(nextIntent, customText) {
    const sample = consultationSamples[nextIntent]
    if (!sample) return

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
    if (phase === 'reviewing') {
      onToast('예시 조건을 확인하고 있어요. 잠시 후 입력해 주세요.')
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
