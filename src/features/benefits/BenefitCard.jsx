import Icon from '../../shared/Icon.jsx'
import {
  dateLabel,
  dayCount,
  formatStamp,
  judge,
  usesPreviousData,
  verdictLabels,
} from './benefitsData.js'
import careerPoster from './posters/career.svg'
import culturePoster from './posters/culture.svg'
import digitalPoster from './posters/digital.svg'
import homePoster from './posters/home.svg'
import shopPoster from './posters/shop.svg'
import studyPoster from './posters/study.svg'

const posters = {
  career: [careerPoster, '가방'],
  culture: [culturePoster, '문화 이용권'],
  digital: [digitalPoster, '키오스크'],
  home: [homePoster, '집'],
  shop: [shopPoster, '가게'],
  study: [studyPoster, '책'],
}

export function StatusBadge({ verdict }) {
  const className = verdict === 'pass' ? 'status' : 'status ' + verdict
  return <span className={className}>{verdictLabels[verdict]}</span>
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
  const { verdict } = judge(item, profile)
  const stale = usesPreviousData(item, mode)
  const [poster, illustration] = posters[item.visual] ?? posters.career

  return (
    <article className="benefit-card">
      <div className="poster">
        <img
          src={poster}
          alt={illustration + ' 일러스트'}
          style={{
            width: '100%',
            height: '100%',
            display: 'block',
            objectFit: 'contain',
          }}
        />
        <span className="poster-tag">{item.category}</span>
        <button
          type="button"
          className="save-btn"
          data-save={item.id}
          aria-pressed={saved}
          aria-label={item.name + (saved ? ' 저장 해제' : ' 저장')}
          onClick={() => onSave(item.id)}
        >
          <Icon name="heart" />
        </button>
      </div>
      <div className="benefit-info">
        <div className="benefit-meta">
          <StatusBadge verdict={verdict} />
          <span>{item.source ? item.sourceName : '예시 공고'}</span>
        </div>
        <h3>{item.name}</h3>
        <p>{item.description}</p>
        <div className="benefit-value">
          {item.value}
          {!item.source && <small>예시</small>}
        </div>
        <div className="card-deadline">
          <span>
            <strong>
              {item.due ? 'D-' + dayCount(item.due) : '일정 확인 필요'}
            </strong>{' '}
            {item.due ? dateLabel(item.due) + ' 마감' : '공고별 확인'}
          </span>
          <span>{item.kind === 'business' ? '사업자' : '개인'} 지원</span>
        </div>
        <div className="card-buttons">
          <button
            type="button"
            className="detail-button"
            data-detail={item.id}
            onClick={() => onDetail(item.id)}
          >
            조건·서류 보기
          </button>
          <button
            type="button"
            className="plan-button"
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
        <div className={stale ? 'card-stamp stale' : 'card-stamp'}>
          {item.source
            ? '수집 · ' + formatStamp(item.dataAsOf)
            : stale
              ? '이전 자료 예시 · 12.09 03:10'
              : '수집 예시 · 12.10 03:00'}
        </div>
      </div>
    </article>
  )
}
