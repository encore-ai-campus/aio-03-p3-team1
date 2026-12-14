import { useEffect, useRef } from 'react'
import Icon from '../../shared/Icon.jsx'
import { brand } from '../../shared/Brand.jsx'
import ProfileFields from '../profile/ProfileFields.jsx'
import { formatProfileValue } from '../profile/profileData.js'
import { consultationSamples } from './consultationDemo.js'
import { findBenefit } from '../benefits/benefitsData.js'

// LangGraph 에이전트 단계 (백엔드 trace의 node 값)
const agentLabels = {
  PLAN: ['계획', '질문을 보고 찾을 곳을 정해요'],
  PERSONAL: ['개인 혜택 탐색', '정부24 혜택에서 찾아요'],
  BUSINESS: ['사업자 지원 탐색', '기업마당 공고에서 찾아요'],
  VERIFY: ['자격 검증', '내 조건과 하나씩 대조해요'],
  RESPONSE: ['답변 작성', '근거와 함께 정리해요'],
}
const stepState = {
  succeeded: ['done', '완료'],
  running: ['run', '진행 중'],
  fallback: ['warn', '대체 처리'],
  failed: ['fail', '실패'],
}

function stepNote(step) {
  const summary = step.summary ?? {}
  if (step.node === 'PERSONAL' || step.node === 'BUSINESS')
    return summary.candidate_count != null ? summary.candidate_count + '건 찾음' : ''
  if (step.node === 'VERIFY')
    return summary.candidate_count != null
      ? summary.candidate_count + '건 검증 · 일치 ' + (summary.match_count ?? 0)
      : ''
  return ''
}

// 진행 중에는 예상 단계를, 끝나면 실제 처리 기록을 보여 준다.
function AgentSteps({ chat, waiting }) {
  const business = chat.intent && chat.intent !== 'personal'
  const planned = ['PLAN', 'PERSONAL', ...(business ? ['BUSINESS'] : []), 'VERIFY', 'RESPONSE']
  const order = ['PLAN', 'PERSONAL', 'BUSINESS', 'VERIFY', 'RESPONSE']
  const steps = chat.trace?.steps
    ? [...chat.trace.steps].sort((a, b) => order.indexOf(a.node) - order.indexOf(b.node))
    : planned.map((node) => ({ node, status: waiting ? 'running' : 'succeeded' }))
  return (
    <div className="agent-flow" aria-label="AI 에이전트 처리 단계">
      <p className="agent-flow-title">
        {waiting
          ? 'AI 에이전트들이 나눠서 찾고 있어요…'
          : 'AI 에이전트가 이렇게 찾았어요'}
      </p>
      <ol>
        {steps.map((step, index) => {
          const [label, desc] = agentLabels[step.node] ?? [step.node, '']
          const [tone, stateText] = stepState[step.status] ?? stepState.succeeded
          const note = stepNote(step)
          return (
            <li key={step.task_id ?? step.node + index} className={'agent-step ' + tone}>
              <span className="agent-dot" aria-hidden="true">
                <Icon name={tone === 'done' ? 'check' : tone === 'run' ? 'refresh' : 'info'} />
              </span>
              <div>
                <strong>{label}</strong>
                <span>{note || desc}</span>
              </div>
              <em>{stateText}</em>
            </li>
          )
        })}
      </ol>
    </div>
  )
}

const personalSummary = [
  ['age', '만 나이'],
  ['region', '거주지'],
  ['job', '현재 상태'],
  ['income', '가구 소득'],
]

const businessSummary = [
  ['bizRegion', '사업장'],
  ['industry', '업종'],
  ['years', '영업 기간'],
  ['revenue', '연 매출'],
  ['workers', '근로자 수'],
]

const verdictLabels = {
  pass: '기본 조건 일치',
  need: '확인 필요',
  fail: '조건 미충족',
}

export default function ChatPage({
  chat,
  profile,
  onProfile,
  onDetail,
  navigate,
  renderCard,
}) {
  const chatBody = useRef(null)
  const conditionForm = useRef(null)
  const stages = chat.intent ? consultationSamples[chat.intent].stages : []
  const isReviewing =
    chat.phase === 'reviewing' || chat.phase === 'extracting'
  const hasResults = chat.phase === 'complete'
  const profileKind = chat.intent === 'personal' ? 'personal' : 'business'
  const summaryRows =
    profileKind === 'personal' ? personalSummary : businessSummary

  useEffect(() => {
    const body = chatBody.current
    if (!body) return

    if (chat.phase === 'editing') {
      if (chat.reviewed) {
        conditionForm.current?.scrollIntoView({ block: 'nearest' })
      } else {
        body.scrollTop = 0
      }
    } else if (chat.messages.length > 0) {
      body.scrollTop = body.scrollHeight
    }
  }, [chat.messages, chat.phase, chat.reviewed])

  function sendMessage(event) {
    event.preventDefault()
    chat.send()
  }

  function handleComposerKey(event) {
    if (
      event.key === 'Enter' &&
      !event.shiftKey &&
      !event.nativeEvent.isComposing
    ) {
      sendMessage(event)
    }
  }

  return (
    <div className="view active" id="view-chat">
      <div className="container page-wrap">
        <div className="page-top">
          <div>
            <p className="page-eyebrow">AI PERSONAL GUIDE</p>
            <h1 className="page-title">어떤 이야기를 들려주실 건가요?</h1>
            <p className="page-subtitle">
              현재 상황을 알려주시면, 필요한 조건부터 함께 정리할게요.
            </p>
          </div>
          <button
            type="button"
            className="btn outline small"
            onClick={() => navigate('explore')}
          >
            혜택 직접 둘러보기
          </button>
        </div>
        <div className="chat-layout">
          <section className="chat-panel">
            <div className="chat-panel-head">
              <strong>
                <Icon name="spark" />
                {brand.name}과 이야기하기
              </strong>
              <button type="button" id="newChat" onClick={() => chat.reset()}>
                새 상담
              </button>
            </div>
            <div className="chat-body" id="chatBody" ref={chatBody}>
              {!chat.intent && chat.messages.length === 0 && (
                <div className="chat-welcome" id="chatWelcome">
                  <h2>
                    안녕하세요.
                    <br />
                    당신의 다음 시작을 함께할게요.
                  </h2>
                  <p>
                    아래 상황을 골라 체험하거나,
                    <br />
                    지금의 고민을 편하게 적어주세요.
                  </p>
                </div>
              )}
              {!chat.intent && (
                <div className="quick-questions" id="quickQuestions">
                  {Object.entries(consultationSamples).map(
                    ([intent, sample]) => (
                      <button
                        key={intent}
                        type="button"
                        className="quick-question"
                        onClick={() => chat.start(intent)}
                      >
                        <Icon name={sample.icon} />
                        {sample.label}
                      </button>
                    ),
                  )}
                </div>
              )}
              <div className="message-list" id="messages" aria-live="polite">
                {chat.messages.map(({ role, text }, messageIndex) => (
                  <div className={`message ${role}`} key={messageIndex}>
                    {role === 'assistant' && (
                      <span className="message-icon">
                        <Icon name="spark" />
                      </span>
                    )}
                    <div className="bubble">
                      {role === 'assistant' && (
                        <div className="assistant-label">{brand.name}</div>
                      )}
                      {text}
                    </div>
                  </div>
                ))}
              </div>
              <div id="chatFormHost">
                {chat.phase === 'editing' && (
                  <form
                    className="chat-profile-form"
                    id="inlineProfileForm"
                    ref={conditionForm}
                    onSubmit={(event) => {
                      event.preventDefault()
                      chat.submit()
                    }}
                  >
                    <h3>필요한 조건만 조금 더 알려주세요.</h3>
                    <p>
                      모르는 항목은 확인 필요로 남겨도 괜찮아요.
                      {chat.live
                        ? ' 입력한 조건은 내 조건으로 저장돼 다음 상담에도 쓰여요.'
                        : ' 입력한 조건은 예시 규칙에만 적용됩니다.'}
                    </p>
                    <div className="fields-grid">
                      <ProfileFields
                        kind={profileKind}
                        values={chat.draft}
                        onChange={chat.updateDraft}
                      />
                    </div>
                    <div className="form-foot">
                      <span>
                        소득·가구·원문 요건은
                        <br />
                        임의로 확정하지 않아요.
                      </span>
                      <button type="submit" className="btn small">
                        {chat.reviewed
                          ? '조건 다시 확인하기'
                          : '이 조건으로 살펴보기'}
                      </button>
                    </div>
                  </form>
                )}
              </div>
              <div id="chatProcess">
                {chat.live && (isReviewing || hasResults) && chat.phase !== 'extracting' && (
                  <AgentSteps chat={chat} waiting={isReviewing} />
                )}
                {!chat.live && (isReviewing || hasResults) && (
                  <div className="chat-process" aria-label="상담 검토 단계">
                    {stages.map((stage, index) => {
                      const done = hasResults || index === 0
                      return (
                        <span key={stage} className={done ? 'done' : undefined}>
                          <Icon name={done ? 'check' : 'clock'} />
                          {stage}
                        </span>
                      )
                    })}
                  </div>
                )}
              </div>
              <div id="chatResults">
                {hasResults && (
                  <section className="chat-result">
                    <h3>
                      {chat.live
                        ? chat.candidates.length
                          ? `찾은 혜택 ${chat.candidates.length}건`
                          : '조건에 맞는 혜택을 찾지 못했어요'
                        : chat.intent === 'kiosk'
                          ? '지원 근거 확인이 필요해요'
                          : '함께 살펴볼 예시 후보'}
                    </h3>
                    {chat.live && renderCard && (
                      <div className="chat-cards">
                        {chat.candidates.map(({ id, title, verdict }) => {
                          const item = findBenefit(id)
                          return item ? (
                            renderCard(item)
                          ) : (
                            <div className="chat-result-item" key={id}>
                              <button type="button" onClick={() => onDetail(id)}>
                                {title}
                              </button>
                              <span className={`status ${verdict === 'pass' ? '' : verdict}`}>
                                {verdictLabels[verdict]}
                              </span>
                            </div>
                          )
                        })}
                      </div>
                    )}
                    {!(chat.live && renderCard) && chat.candidates.map(({ id, title, verdict }) => (
                      <div className="chat-result-item" key={id}>
                        <button type="button" onClick={() => onDetail(id)}>
                          {title}
                        </button>
                        <span
                          className={`status ${verdict === 'pass' ? '' : verdict}`}
                        >
                          {verdictLabels[verdict]}
                        </span>
                      </div>
                    ))}
                    <button
                      type="button"
                      className="btn soft small"
                      onClick={() => navigate('explore')}
                    >
                      조건과 혜택 더 살펴보기
                    </button>
                    <button
                      type="button"
                      className="text-link"
                      id="chatRevise"
                      style={{ margin: '13px 0 0 14px' }}
                      onClick={() => chat.edit()}
                    >
                      조건 보완하기
                    </button>
                    <p>
                      실제 선정 여부는 해당 기관의 심사를 통해 결정됩니다.
                      {chat.live
                        ? chat.trace &&
                          ` 요청 ${String(chat.trace.requestId).slice(0, 8)} · ${
                            chat.trace.answerMode === 'rag'
                              ? 'AI 답변'
                              : '기본 안내 문구'
                          }${chat.trace.status === 'partial' ? ' · 일부 출처 조회 실패' : ''}`
                        : ' 표시된 혜택은 시연 예시입니다.'}
                    </p>
                  </section>
                )}
              </div>
            </div>
            <div className="composer-area">
              <form
                className="composer"
                id="chatComposer"
                onSubmit={sendMessage}
              >
                <textarea
                  id="chatInput"
                  aria-label="상담할 내용"
                  maxLength={1200}
                  placeholder="지금의 상황이나 궁금한 혜택을 알려주세요."
                  value={chat.input}
                  onChange={(event) => chat.setInput(event.target.value)}
                  onKeyDown={handleComposerKey}
                />
                <button
                  className="send-button"
                  type="submit"
                  aria-label="상담 내용 보내기"
                >
                  <Icon name="send" />
                </button>
              </form>
              <p className="composer-note">
                {chat.live
                  ? 'AI 에이전트가 정부24·기업마당 공고에서 찾아 답해요. 실제 신청은 각 기관에서 해요.'
                  : '예시 시나리오로 동작하는 화면 시연입니다. 실제 AI 상담·기관 조회가 이루어지지 않아요.'}
              </p>
            </div>
          </section>
          <aside className="chat-side">
            <h3>함께 확인하는 내 조건</h3>
            <div className="condition-summary" id="chatSummary">
              {chat.intent ? (
                summaryRows.map(([field, label]) => (
                  <div key={field}>
                    <span>{label}</span>
                    <strong>{formatProfileValue(field, profile[field])}</strong>
                  </div>
                ))
              ) : (
                <p style={{ fontSize: 14, color: '#8595b4' }}>
                  상담을 시작하면 확인한 조건을 여기에 모아드릴게요.
                </p>
              )}
            </div>
            <div className="side-note">
              <Icon name="shield" />
              모르는 조건은 확인 필요로 남겨요.
              <br />
              월소득만으로 소득 구간을 확정하지 않아요.
            </div>
            <button
              type="button"
              className="btn outline small"
              onClick={() => onProfile()}
            >
              내 조건 보완하기
            </button>
          </aside>
        </div>
      </div>
    </div>
  )
}
