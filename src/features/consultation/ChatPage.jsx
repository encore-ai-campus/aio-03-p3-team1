import { Fragment, useEffect, useRef } from 'react'
import Markdown from 'react-markdown'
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
  if (step.node === 'PERSONAL' || step.node === 'BUSINESS') {
    const notes = [
      summary.attempt_count != null && `조회 ${summary.attempt_count}회`,
      summary.retry_error_code && '조회 장애 감지·재시도',
      summary.recovered === true && '재검증 통과',
      summary.research_count > 0 && `검증 요청에 따른 재검색 ${summary.research_count}회`,
      step.status === 'failed' && '공고 조회 실패',
      step.status !== 'failed' && summary.candidate_count != null && `${summary.candidate_count}건 찾음`,
    ]
    return notes.filter(Boolean).join(' · ')
  }
  if (step.node === 'VERIFY')
    return step.status === 'failed' ? '조회 결과를 검증할 수 없어요.' : summary.candidate_count != null
      ? summary.candidate_count + '건 검증 · 일치 ' + (summary.match_count ?? 0)
      : ''
  return ''
}

function AgentSteps({ trace }) {
  return (
    <details className="agent-flow" aria-label="AI 에이전트 처리 단계">
      <summary className="agent-flow-title">
        {trace.status === 'failed' ? '실패한 상담의 처리 기록' : '상담 처리 기록'}
      </summary>
      <p>
        요청 ID · {trace.requestId}
        {trace.answerMode && (trace.answerMode === 'rag' ? ' · AI 답변' : ' · 기본 안내')}
        {trace.status === 'partial' && ' · 일부 출처만 확인했거나 이전 자료를 사용했어요.'}
      </p>
      {!trace.steps && (
        <p>{trace.traceError ? '처리 기록을 불러오지 못했어요.' : '처리 기록을 불러오는 중이에요.'}</p>
      )}
      <ol>
        {(trace.steps ?? []).map((step, index) => {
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
                {step.summary?.decision_reason && <span>{step.summary.decision_reason}</span>}
                {step.summary?.rounds?.length > 1 && (
                  <details>
                    <summary>검색·검증 작업 전달 기록</summary>
                    {step.summary.rounds.map((round, roundIndex) => (
                      <p key={roundIndex}>
                        {roundIndex + 1}차 · {round.search_query || round.review_action}
                        {round.feedback && ' · ' + round.feedback}
                        {round.decision_reason && ' · ' + round.decision_reason}
                      </p>
                    ))}
                  </details>
                )}
              </div>
              <em>{stateText}</em>
            </li>
          )
        })}
      </ol>
    </details>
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

function TurnCards({ candidates, search, renderCard, onDetail, navigate }) {
  if (!candidates.length && !search) return null
  function showAll(status = 'all') {
    if (!search) return navigate('explore')
    const params = new URLSearchParams({
      consultation: search.turnId, kind: search.scope === 'business' ? 'business' : 'personal',
      q: search.topic ?? '', sort: 'match', status,
    })
    navigate('/app/explore?' + params)
  }
  return (
    <section className="chat-result" aria-label="추천 혜택">
      <h3>기본 조건이 맞는 추천 {search?.recommended ?? candidates.filter((item) => item.verdict === 'pass').length}건 · 추가 확인 후보 {search?.review ?? candidates.filter((item) => item.verdict !== 'pass').length}건</h3>
      <p>확인된 기본 조건을 기준으로 구분했어요. 최종 자격은 공고 원문과 기관 심사를 확인해 주세요.</p>
      <div className="chat-cards">
        {candidates.map(({ id, title, verdict, sourceUrl, checks, recommendationReasons }, index) => {
          const item = id && findBenefit(id)
          if (item && renderCard) {
            return (
              <Fragment key={id}>
                {(index === 0 || candidates[index - 1].verdict !== verdict) && <h4>{verdict === 'pass' ? '기본 조건이 맞는 추천' : '추가 확인이 필요한 후보'}</h4>}
                {renderCard({ ...item, name: title, serverVerdict: verdict, serverChecks: checks, recommendationReasons })}
              </Fragment>
            )
          }
          const reasons = [
            ...(recommendationReasons ?? []),
            ...(checks ?? [])
              .filter((check) => check.status === 'needs_review')
              .map((check) => check.reason),
          ]
          return (
            <Fragment key={id ?? sourceUrl}>
            {(index === 0 || candidates[index - 1].verdict !== verdict) && <h4>{verdict === 'pass' ? '기본 조건이 맞는 추천' : '추가 확인이 필요한 후보'}</h4>}
            <div className="chat-result-item">
              <div className="chat-result-main">
                {id
                  ? <button type="button" onClick={() => onDetail(id)}>{title}</button>
                  : <a href={sourceUrl} target="_blank" rel="noreferrer">{title}</a>}
                {reasons.length > 0 && (
                  <ul className="chat-result-reasons">
                    {reasons.map((reason, reasonIndex) => <li key={reasonIndex}>{reason}</li>)}
                  </ul>
                )}
              </div>
              <span className={`status ${verdict === 'pass' ? '' : verdict}`}>{verdictLabels[verdict]}</span>
            </div>
            </Fragment>
          )
        })}
      </div>
      {search?.recommended > 0 && <button type="button" className="btn soft small" onClick={() => showAll('pass')}>추천 {search.recommended}건 보기</button>}
      {search?.review > 0 && <button type="button" className="btn soft small" onClick={() => showAll('need')}>추가 확인 후보 {search.review}건 보기</button>}
      <button type="button" className="text-link" onClick={() => showAll()}>
        검색 후보 {search?.total ?? candidates.length}건 모두 보기
      </button>
    </section>
  )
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
  const stages = consultationSamples[chat.intent]?.stages ?? []
  const isReviewing =
    chat.phase === 'reviewing'
  const hasResults = chat.phase === 'complete'
  const profileKind = chat.intent === 'business' || chat.intent === 'kiosk' ? 'business' : 'personal'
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
  }, [chat.messages.length, chat.phase, chat.reviewed])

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
              {!chat.intent && chat.messages.length === 0 && (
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
                {chat.messages.map(({ role, text, candidates, trace, choices, search }, index) => (
                  <Fragment key={index}>
                    <div className={`message ${role}`}>
                      {role === 'assistant' && (
                        <span className="message-icon"><Icon name="spark" /></span>
                      )}
                      <div className="bubble">
                        {role === 'assistant' && <div className="assistant-label">{brand.name}</div>}
                        {role === 'assistant' ? (
                          // AI 답변의 마크다운(굵게·목록)을 그린다. 원문 HTML은 그리지 않는 기본 설정.
                          <div className="bubble-markdown">
                            <Markdown>{text}</Markdown>
                          </div>
                        ) : (
                          text
                        )}
                      </div>
                    </div>
                    {choices && index === chat.messages.length - 1 && chat.phase !== 'sending' && (
                      <div className="chat-choices" role="group" aria-label="빠른 답변">
                        {choices.map((choice) => (
                          <button
                            key={choice.label}
                            type="button"
                            className="chat-choice"
                            onClick={() => chat.choose(choice.message)}
                          >
                            {choice.label}
                          </button>
                        ))}
                      </div>
                    )}
                    {candidates && <TurnCards search={search} candidates={candidates} renderCard={renderCard} onDetail={onDetail} navigate={navigate} />}
                    {trace && <AgentSteps trace={trace} />}
                  </Fragment>
                ))}
                {chat.phase === 'sending' && <p role="status">답변을 준비하고 있어요…</p>}
              </div>
              <div id="chatFormHost">
                {!chat.live && chat.phase === 'editing' && (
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
                      입력한 조건은 예시 규칙에만 적용됩니다.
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
                {!chat.live && hasResults && (
                  <section className="chat-result">
                    <h3>
                      {chat.intent === 'kiosk' ? '지원 근거 확인이 필요해요' : '함께 살펴볼 예시 후보'}
                    </h3>
                    {chat.candidates.map(({ id, title, verdict }) => (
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
                      표시된 혜택은 시연 예시입니다.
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
                  disabled={chat.phase === 'sending'}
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
            <h3>{chat.live ? '저장된 내 조건' : '함께 확인하는 내 조건'}</h3>
            <div className="condition-summary" id="chatSummary">
              {(chat.intent || chat.live) ? (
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
