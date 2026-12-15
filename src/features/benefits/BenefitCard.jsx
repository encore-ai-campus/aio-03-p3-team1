import Icon from '../../shared/Icon.jsx'
import {
  dateLabel,
  dayCount,
  judge,
  usesPreviousData,
  verdictLabels,
} from './benefitsData.js'

// 분야 → 아이콘과 색 (그림 대신 작은 아이콘 타일로 분야를 구분)
const visuals = {
  career: ['bag', 'tint-green'],
  study: ['book', 'tint-violet'],
  home: ['home', 'tint-blue'],
  culture: ['spark', 'tint-magenta'],
  digital: ['file', 'tint-aqua'],
  shop: ['shop', 'tint-orange'],
  startup: ['rocket', 'tint-violet'],
  money: ['coin', 'tint-yellow'],
  health: ['heart', 'tint-magenta'],
  care: ['person', 'tint-orange'],
  safety: ['shield', 'tint-slate'],
  farm: ['leaf', 'tint-green'],
  tech: ['chip', 'tint-aqua'],
  export: ['globe', 'tint-blue'],
  chart: ['chart', 'tint-slate'],
}

export function StatusBadge({ verdict }) {
  const className = verdict === 'pass' ? 'status' : 'status ' + verdict
  return <span className={className}>{verdictLabels[verdict]}</span>
}

// 마감 표시: 오늘·3일 이내는 빨강, 7일 이내는 주황, 그 밖은 회색
function deadline(item) {
  if (!item.due) {
    return item.value === '상시 신청'
      ? { text: '상시', tone: 'calm' }
      : { text: '일정 확인', tone: 'calm' }
  }
  const days = dayCount(item.due)
  if (days < 0) return { text: '마감', tone: 'closed' }
  if (days === 0) return { text: '오늘 마감', tone: 'urgent' }
  return {
    text: 'D-' + days,
    tone: days <= 3 ? 'urgent' : days <= 7 ? 'soon' : 'calm',
  }
}

// 판정표에서 눈에 띄는 조건 두 개를 태그로 (미충족 → 확인 필요 → 일치 순)
const tagOrder = { fail: 0, need: 1, pass: 2 }
const tagWord = { pass: '일치', need: '확인', fail: '미충족' }
function conditionTags(rows) {
  return [...rows]
    .sort((a, b) => tagOrder[a.status] - tagOrder[b.status])
    .slice(0, 2)
    .map((row) => ({
      key: row.label + row.status,
      tone: row.label === '원문 세부 요건' ? 'plain' : row.status,
      text:
        row.label === '원문 세부 요건'
          ? '원문 조건 확인'
          : row.label + ' ' + tagWord[row.status],
    }))
}

export default function BenefitCard({
  item,
  profile,
  saved,
  planned,
  mode,
  onSave,
  onPlan,
  onDetail,
}) {
  const { verdict, rows } = judge(item, profile)
  const stale = usesPreviousData(item, mode)
  const [icon, tint] = visuals[item.visual] ?? visuals.home
  const due = deadline(item)
  const tags = conditionTags(rows)
  const meta = [
    item.agency,
    item.source ? item.sourceName : '예시 공고',
  ].filter(Boolean)

  return (
    <article className={'benefit-card verdict-' + verdict}>
      <span className={'bc-icon ' + tint} aria-hidden="true">
        <Icon name={icon} />
      </span>
      <div className="bc-main">
        <p className="bc-meta">{meta.join(' · ')}</p>
        <h3>
          <button
            type="button"
            className="bc-title"
            data-detail={item.id}
            onClick={() => onDetail(item.id)}
          >
            {item.name}
          </button>
        </h3>
        {item.recommendationReasons?.length > 0 && (
          <p className="bc-meta">{item.recommendationReasons.join(' ')}</p>
        )}
        {item.recommendationReasons?.length > 0 && item.serverChecks?.some((check) => check.status === 'needs_review') && (
          <p className="bc-meta">{item.serverChecks.filter((check) => check.status === 'needs_review').map((check) => check.reason).join(' ')}</p>
        )}
        <div className="bc-tags">
          <StatusBadge verdict={verdict} />
          {tags.map((tag) => (
            <span key={tag.key} className={'bc-tag ' + tag.tone}>
              {tag.text}
            </span>
          ))}
          <span className="bc-tag plain">{item.category}</span>
          {stale && <span className="bc-tag stale">이전 수집 자료</span>}
        </div>
      </div>
      <div className="bc-side">
        <span
          className={'bc-due ' + due.tone}
          title={item.due ? dateLabel(item.due) + ' 마감' : undefined}
        >
          {due.text}
        </span>
        <div className="bc-actions">
          <button
            type="button"
            className="bc-act"
            data-save={item.id}
            aria-pressed={saved}
            aria-label={item.name + (saved ? ' 저장 해제' : ' 저장')}
            onClick={() => onSave(item.id)}
          >
            <Icon name="heart" />
          </button>
          <button
            type="button"
            className="bc-act"
            data-plan={item.id}
            aria-pressed={planned}
            aria-label={
              item.name + (planned ? ' 일정에서 빼기' : ' 일정에 담기')
            }
            onClick={() => onPlan(item.id)}
          >
            <Icon name={planned ? 'check' : 'calendar'} />
          </button>
        </div>
      </div>
    </article>
  )
}
