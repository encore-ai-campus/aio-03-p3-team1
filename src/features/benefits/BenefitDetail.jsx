import Icon from '../../shared/Icon.jsx'
import { StatusBadge } from './BenefitCard.jsx'
import { formatStamp, judge, usesPreviousData } from './benefitsData.js'

const verdictSummary = {
  pass: '확인한 기본 조건이 일치해요.',
  need: '추가로 확인할 조건이 있어요.',
  fail: '현재 조건과 맞지 않는 항목이 있어요.',
}

const conditionStatus = {
  pass: { className: 'matched', label: '일치' },
  need: { className: 'missing', label: '확인 필요' },
  fail: { className: 'failed', label: '미충족' },
}

export default function BenefitDetail({
  item,
  profile,
  saved,
  planned,
  checked = {},
  mode,
  onPlan,
  onSave,
  onProfile,
  onDocument,
}) {
  const { rows, verdict } = judge(item, profile)
  const business = item.kind === 'business'
  const stale = usesPreviousData(item, mode)
  const due = item.due?.replaceAll('-', '.')
  // 실제 공고는 서류 id, 예시 공고는 순서 번호로 체크 상태를 저장한다.
  const docKey = (index) => item.documentIds?.[index] ?? index
  const checkedCount = item.docs.filter((_, index) => checked[docKey(index)]).length
  const real = Boolean(item.source)

  return (
    <>
      <p className="dialog-label">
        {item.category} · {real ? item.sourceName + ' 공고' : '화면 시연용 공고'}
      </p>
      <StatusBadge verdict={verdict} />
      <h2 className="detail-title" id="detailTitle">
        {item.name}
      </h2>
      <div className="detail-value">
        {item.value}
        {!real && <small>예시 금액·내용</small>}
      </div>
      <div className="detail-info">
        <strong>{verdictSummary[verdict]}</strong>
        {verdict === 'need'
          ? '모르는 정보와 원문 확인이 필요한 내용은 임의로 확정하지 않아요.'
          : real
            ? '아래 내용은 입력한 조건과 공고 조건의 대조 결과이며, 실제 선정은 기관 심사로 결정돼요.'
            : '아래 내용은 예시 규칙과의 대조 결과이며 실제 선정·지급을 보장하지 않습니다.'}
      </div>
      <section className="detail-section">
        <h3>내 조건과 하나씩 대조</h3>
        <table className="condition-table">
          <thead>
            <tr>
              <th scope="col">확인 조건</th>
              <th scope="col">내 정보</th>
              <th scope="col">결과</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.label}>
                <td>
                  {row.label}
                  <small>{row.condition}</small>
                </td>
                <td>{row.value}</td>
                <td className={conditionStatus[row.status].className}>
                  {conditionStatus[row.status].label}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <button
          type="button"
          className="text-link"
          data-open-profile=""
          style={{ marginTop: 13 }}
          onClick={onProfile}
        >
          조건 보완하기
        </button>
      </section>
      <section className="detail-section">
        <h3>{real ? '공고 정보' : business ? '공고 항목 예시' : '지원 안내 예시'}</h3>
        {real ? (
          <>
            <div className="detail-fields">
              <span>공고명</span>
              <strong>{item.name}</strong>
              <span>대상</span>
              <strong>{item.target || '원문 확인'}</strong>
              <span>소관기관</span>
              <strong>{item.agency || '원문 확인'}</strong>
              <span>신청기간</span>
              <strong>{item.deadlineText || due || '원문 확인'}</strong>
            </div>
            {item.summary && (
              <blockquote className="detail-quote">
                {item.summary}
                <small>공고 원문 · 출처: {item.sourceName}</small>
              </blockquote>
            )}
          </>
        ) : business ? (
          <>
            <div className="detail-fields">
              <span>공고명</span>
              <strong>{item.name} [시연용]</strong>
              <span>대상</span>
              <strong>소상공인 · 예시</strong>
              <span>소관기관</span>
              <strong>{item.agency}</strong>
              <span>신청기간</span>
              <strong>2026.12.01 ~ {due ?? '공고별 확인'}</strong>
            </div>
            <p style={{ marginTop: 12 }}>
              공고 항목을 그대로 제공하는 화면 구조입니다. 실제 공고 원문이나
              인용 문구는 연결되지 않았어요.
            </p>
          </>
        ) : (
          <p>
            개인 혜택 안내를 위한 예시입니다. 실제 모집 내용과 지원 규모는 해당
            기관의 공고에서 확인해야 해요.
          </p>
        )}
      </section>
      <section className="detail-section">
        <h3>준비할 서류</h3>
        <div className="doc-list">
          {item.docs.map((document, index) => (
            <label key={document}>
              <input
                type="checkbox"
                data-doc={index}
                checked={Boolean(checked[docKey(index)])}
                onChange={(event) =>
                  onDocument(docKey(index), event.target.checked)
                }
              />
              <span>{document}</span>
            </label>
          ))}
        </div>
        <p className="progress-copy" style={{ marginTop: 10 }}>
          {item.docs.length
            ? `${checkedCount} / ${item.docs.length}개 준비${real ? '' : ' · 예시 체크리스트'}`
            : '필요한 서류는 공고 원문에서 확인해 주세요.'}
        </p>
      </section>
      <div className="detail-actions">
        <button
          type="button"
          className="btn"
          data-plan={item.id}
          onClick={() => onPlan(item.id)}
        >
          <Icon name={planned ? 'check' : 'calendar'} />
          {planned ? '일정에서 빼기' : '신청 준비 일정에 담기'}
        </button>
        <button
          type="button"
          className="btn outline"
          data-save={item.id}
          aria-pressed={saved}
          onClick={() => onSave(item.id)}
        >
          <Icon name="heart" />
          {saved ? '저장 해제' : '혜택 저장'}
        </button>
      </div>
      <div className="detail-source">
        {real ? (
          <>
            <p>
              자료 수집: {formatStamp(item.dataAsOf)} · 마감일:{' '}
              {due || item.deadlineText || '원문 확인 필요'}
            </p>
            {item.url && (
              <a href={item.url} target="_blank" rel="noopener noreferrer">
                {item.sourceName} 공고 원문 보기
              </a>
            )}
          </>
        ) : (
          <>
        <p>
          자료 수집 예시:{' '}
          {stale
            ? '2026.12.09 03:10 · 오늘 갱신 실패 · 원문 재확인 필요'
            : '2026.12.10 03:00'}
          <br />
          공고 수정 시각: 실제 연동 후 확인 · 마감일:{' '}
          {due ? due + ' (예시)' : '원문 확인 필요'}
        </p>
        <p>아래 링크는 개별 공고가 아닌 기관 홈페이지입니다.</p>
        <a
          href={business ? 'https://www.bizinfo.go.kr/' : 'https://www.gov.kr/'}
          target="_blank"
          rel="noopener noreferrer"
        >
          {business ? '기업마당' : '정부24'} 기관 홈 보기
        </a>
          </>
        )}
      </div>
    </>
  )
}
