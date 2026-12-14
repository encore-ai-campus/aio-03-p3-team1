import Icon from '../../shared/Icon.jsx'
import { StatusBadge } from './BenefitCard.jsx'
import { dayCount, formatStamp, judge, usesPreviousData } from './benefitsData.js'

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
  const counts = rows.reduce(
    (sum, row) => ({ ...sum, [row.status]: (sum[row.status] ?? 0) + 1 }),
    {},
  )
  const days = item.due ? dayCount(item.due) : null
  const dueText =
    days == null
      ? item.value === '상시 신청'
        ? '상시 신청'
        : '마감일 원문 확인'
      : days < 0
        ? '마감됨'
        : days === 0
          ? '오늘 마감'
          : 'D-' + days + ' · ' + due + ' 마감'
  // 남은 '확인 필요'가 원문 세부 요건뿐이면, 내 조건이 아니라 원문 확인이 다음 할 일
  const onlyOriginal =
    verdict === 'need' &&
    rows.every((row) => row.status !== 'need' || row.original)
  const originalLink = real && item.url ? item.url : null
  const summaryLine = [
    counts.pass && `일치 ${counts.pass}개`,
    counts.need && `확인 필요 ${counts.need}개`,
    counts.fail && `미충족 ${counts.fail}개`,
  ]
    .filter(Boolean)
    .join(' · ')

  return (
    <>
      <p className="dialog-label">
        {[item.agency, real ? item.sourceName : '화면 시연용 공고', item.category]
          .filter(Boolean)
          .join(' · ')}
      </p>
      <h2 className="detail-title" id="detailTitle">
        {item.name}
      </h2>
      <div className="detail-head-tags">
        <StatusBadge verdict={verdict} />
        <span
          className={
            'bc-due ' +
            (days == null ? 'calm' : days < 0 ? 'closed' : days <= 3 ? 'urgent' : days <= 7 ? 'soon' : 'calm')
          }
        >
          {dueText}
        </span>
        {!real && <span className="bc-tag plain">{item.value} · 예시</span>}
      </div>
      <div className={'verdict-box ' + verdict}>
        <strong>
          {verdictSummary[verdict]}
          {summaryLine && <span> {summaryLine}</span>}
        </strong>
        <p>
          {onlyOriginal
            ? '입력한 조건으로 1차 대조를 마쳤어요. 공고마다 다른 세부 자격은 줍줍이 임의로 확정하지 않으니, 원문에서 최종 확인해 주세요.'
            : verdict === 'need'
            ? '모르는 조건은 임의로 확정하지 않아요. 내 조건을 채우면 바로 다시 판정해요.'
            : verdict === 'fail'
              ? '맞지 않는 조건이 있어요. 조건이 바뀌었다면 수정해 보세요.'
              : real
                ? '입력한 조건과 공고 조건의 대조 결과예요. 실제 선정은 기관 심사로 결정돼요.'
                : '예시 규칙과의 대조 결과이며 실제 선정·지급을 보장하지 않습니다.'}
        </p>
        {onlyOriginal && originalLink ? (
          <a
            className="verdict-fix"
            href={originalLink}
            target="_blank"
            rel="noopener noreferrer"
          >
            {item.sourceName} 원문에서 확인 ↗
          </a>
        ) : (
          verdict !== 'pass' && (
            <button type="button" className="verdict-fix" onClick={onProfile}>
              내 조건 채우기
            </button>
          )
        )}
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
                <td>
                  {row.original && originalLink ? (
                    <a
                      className="text-link"
                      href={originalLink}
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      원문에서 확인 ↗
                    </a>
                  ) : (
                    row.value
                  )}
                </td>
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
        {real && item.url && (
          <a
            className="btn"
            href={item.url}
            target="_blank"
            rel="noopener noreferrer"
          >
            원문 보고 신청하기
            <Icon name="chevron" className="icon link-arrow" />
          </a>
        )}
        <button
          type="button"
          className={real && item.url ? 'btn outline' : 'btn'}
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
