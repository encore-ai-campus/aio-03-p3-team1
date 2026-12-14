import { useState } from 'react'
import {
  completeness,
  profileOptions,
  sidoList,
  sigunguBySido,
} from './benefitProfile.js'
import './myProfile.css'

function Chips({ options, value, onChange, multiple = false, label }) {
  const selected = (code) =>
    multiple ? value.includes(code) : value === code
  function pick(code) {
    if (!multiple) return onChange(value === code ? '' : code)
    onChange(
      value.includes(code)
        ? value.filter((item) => item !== code)
        : [...value, code],
    )
  }
  return (
    <div className="mp-chips" role="group" aria-label={label}>
      {options.map(([code, text]) => (
        <button
          key={code}
          type="button"
          className={selected(code) ? 'mp-chip on' : 'mp-chip'}
          aria-pressed={selected(code)}
          onClick={() => pick(code)}
        >
          {text}
        </button>
      ))}
    </div>
  )
}

function Field({ title, note, children }) {
  return (
    <div className="mp-field">
      <h3>
        {title}
        {note && <small>{note}</small>}
      </h3>
      {children}
    </div>
  )
}

export default function MyProfilePage({ profile, email, onSave, onCancel }) {
  const [draft, setDraft] = useState(profile)
  const [error, setError] = useState('')
  const set = (key) => (value) => {
    setError('')
    setDraft((current) => ({ ...current, [key]: value }))
  }
  const { filled, total } = completeness(draft)
  const sidoOptions = sidoList.map((name) => [name, name])

  function submit(event) {
    event.preventDefault()
    const age = Number(draft.age)
    if (!draft.age || !Number.isInteger(age) || age < 0 || age > 120) {
      setError('만 나이를 0~120 사이 숫자로 입력해 주세요.')
      return
    }
    if (!draft.sido) {
      setError('거주 지역(시 · 도)을 골라 주세요.')
      return
    }
    if (draft.isBusiness && (!draft.bizType || !draft.bizSido)) {
      setError('사업자 정보에서 기업 유형과 사업장 지역을 골라 주세요.')
      return
    }
    onSave({ ...draft, sigungu: draft.sigungu.trim() })
  }

  return (
    <div className="view active" id="view-profile">
      <div className="container page-wrap mp-wrap">
        <form className="mp-card" onSubmit={submit} noValidate>
          <div className="mp-head">
            <div>
              <h1>👤 내 프로필</h1>
              <p>
                {email} · 누르면 바로 바뀌고, 저장을 눌러야 반영돼요.
              </p>
            </div>
            <div className="mp-meter" aria-label={`프로필 ${filled}/${total} 채움`}>
              <span>
                {filled}/{total} 채움
              </span>
              <i style={{ width: `${(filled / total) * 100}%` }} />
            </div>
          </div>
          <p className="mp-lead">
            기본 정보를 채워 두면 혜택을 따로 찾지 않아도{' '}
            <b>맞춤 추천</b>으로 보여드려요. 모르는 항목은 비워 둬도 괜찮아요.
          </p>

          <section className="mp-section">
            <h2>🙂 나에 대해</h2>
            <Field title="🪪 만 나이 · 성별" note="(나이는 필수)">
              <div className="mp-inline">
                <label className="mp-input">
                  <input
                    type="number"
                    inputMode="numeric"
                    min="0"
                    max="120"
                    value={draft.age}
                    onChange={(event) => set('age')(event.target.value)}
                    aria-label="만 나이"
                  />
                  세
                </label>
                <span className="mp-dot">·</span>
                <Chips
                  label="성별"
                  options={profileOptions.gender}
                  value={draft.gender}
                  onChange={set('gender')}
                />
              </div>
            </Field>
            <Field title="📍 거주 지역" note="(시 · 도는 필수)">
              <Chips
                label="거주 시도"
                options={sidoOptions}
                value={draft.sido}
                onChange={(sido) => {
                  setError('')
                  setDraft((current) => ({
                    ...current,
                    sido,
                    sigungu: sido === current.sido ? current.sigungu : '',
                  }))
                }}
              />
              <label className="mp-input wide">
                시 · 군 · 구
                <select
                  value={draft.sigungu}
                  disabled={!draft.sido || !sigunguBySido[draft.sido]?.length}
                  onChange={(event) => set('sigungu')(event.target.value)}
                >
                  <option value="">전체</option>
                  {draft.sigungu &&
                    !sigunguBySido[draft.sido]?.includes(draft.sigungu) && (
                      <option value={draft.sigungu}>{draft.sigungu}</option>
                    )}
                  {(sigunguBySido[draft.sido] ?? []).map((name) => (
                    <option key={name} value={name}>
                      {name}
                    </option>
                  ))}
                </select>
              </label>
            </Field>
            <Field title="💼 지금 하고 있는 일" note="(여러 개 선택)">
              <Chips
                label="현재 상태"
                multiple
                options={profileOptions.status}
                value={draft.status}
                onChange={set('status')}
              />
            </Field>
            <Field title="🏠 가구 상황" note="(여러 개 선택)">
              <Chips
                label="가구 상황"
                multiple
                options={profileOptions.household}
                value={draft.household}
                onChange={set('household')}
              />
            </Field>
            <Field title="💰 가구 소득 구간" note="(기준 중위소득 대비 · 금액은 받지 않아요)">
              <Chips
                label="가구 소득 구간"
                options={profileOptions.income}
                value={draft.income}
                onChange={set('income')}
              />
            </Field>
            <Field
              title="🤝 특별한 상황"
              note="(선택 · 민감 정보라 이 기기에만 저장해요)"
            >
              <Chips
                label="특별한 상황"
                multiple
                options={profileOptions.special}
                value={draft.special}
                onChange={set('special')}
              />
            </Field>
          </section>

          <section className="mp-section">
            <div className="mp-biz-toggle">
              <div>
                <h2>🏪 사업자 정보</h2>
                <p>가게나 회사를 운영하고 있다면 켜 주세요. 사장님 지원도 함께 추천해요. 사업자등록증 없이도 추천받을 수 있어요.</p>
              </div>
              <button
                type="button"
                role="switch"
                aria-checked={draft.isBusiness}
                aria-label="사업자 정보 입력"
                className={draft.isBusiness ? 'mp-switch on' : 'mp-switch'}
                onClick={() => set('isBusiness')(!draft.isBusiness)}
              >
                <i />
              </button>
            </div>
            {draft.isBusiness && (
              <>
                <Field title="🏢 기업 유형" note="(필수)">
                  <Chips
                    label="기업 유형"
                    options={profileOptions.bizType}
                    value={draft.bizType}
                    onChange={set('bizType')}
                  />
                </Field>
                <Field title="📍 사업장 지역" note="(필수)">
                  <Chips
                    label="사업장 시도"
                    options={sidoOptions}
                    value={draft.bizSido}
                    onChange={set('bizSido')}
                  />
                </Field>
                <Field title="🚀 사업 단계">
                  <Chips
                    label="사업 단계"
                    options={profileOptions.bizStage}
                    value={draft.bizStage}
                    onChange={set('bizStage')}
                  />
                </Field>
                <Field title="🍽️ 업종">
                  <Chips
                    label="업종"
                    options={profileOptions.industry}
                    value={draft.industry}
                    onChange={set('industry')}
                  />
                </Field>
                <Field
                  title="📊 업력 · 연 매출 · 상시근로자"
                  note="(선택 · 공고마다 기준이 달라 '확인 필요'로 안내해요)"
                >
                  <div className="mp-sub">
                    <span>업력</span>
                    <Chips
                      label="업력"
                      options={profileOptions.bizYears}
                      value={draft.bizYears}
                      onChange={set('bizYears')}
                    />
                  </div>
                  <div className="mp-sub">
                    <span>연 매출</span>
                    <Chips
                      label="연 매출"
                      options={profileOptions.revenue}
                      value={draft.revenue}
                      onChange={set('revenue')}
                    />
                  </div>
                  <div className="mp-sub">
                    <span>근로자</span>
                    <Chips
                      label="상시근로자"
                      options={profileOptions.workers}
                      value={draft.workers}
                      onChange={set('workers')}
                    />
                  </div>
                </Field>
              </>
            )}
          </section>

          <div className="mp-foot">
            <p className="mp-error" role="alert">
              {error}
            </p>
            <button type="button" className="btn outline" onClick={onCancel}>
              취소
            </button>
            <button type="submit" className="btn">
              저장하고 추천 보기
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
