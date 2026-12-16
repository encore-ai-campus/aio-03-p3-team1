import Icon from '../../shared/Icon.jsx'
import { isDemoMode } from '../../shared/config.js'
import { CardSkeletons } from '../../shared/Skeleton.jsx'
import { StatusBadge } from '../benefits/BenefitCard.jsx'
import {
  dateLabel,
  dayCount,
  findBenefit,
  judge,
} from '../benefits/benefitsData.js'
import { downloadCalendar } from './calendar.js'

function EmptyList({ title, text, onExplore }) {
  return (
    <div className="empty">
      <Icon name="search" />
      <h3>{title}</h3>
      <p>{text}</p>
      <button className="btn soft" type="button" onClick={onExplore}>
        혜택 둘러보기
      </button>
    </div>
  )
}

// 담아 둔 혜택 중 아직 화면에 없는 것: 불러오는 중이거나, 끝났는데도 없으면 불러오지 못한 것
function MissingItems({ count, loading }) {
  if (count <= 0) return null
  return loading ? (
    <>
      <span className="sr-only" role="status">
        담아 둔 혜택을 불러오고 있어요.
      </span>
      <CardSkeletons count={Math.min(count, 8)} />
    </>
  ) : (
    <p className="small-note" role="status">
      담아 둔 혜택 {count}건의 정보를 불러오지 못했어요. 공고가 내려갔거나
      일시적인 문제일 수 있어요.
    </p>
  )
}

export function SavedPage({
  items,
  total,
  loading,
  online,
  renderCard,
  onExplore,
}) {
  return (
    <div className="view active" id="view-saved">
      <div className="container page-wrap">
        <div className="page-top">
          <div>
            <p className="page-eyebrow">MY OPPORTUNITIES</p>
            <h1 className="page-title">다시 살펴보고 싶은 혜택</h1>
            <p className="page-subtitle">
              관심 있는 기회를 모아두고, 준비할 때 꺼내 보세요.
            </p>
          </div>
          <button className="btn outline" type="button" onClick={onExplore}>
            혜택 더 찾아보기
          </button>
        </div>
        <div className="benefit-grid" id="savedCards">
          {total ? (
            <>
              {items.map(renderCard)}
              <MissingItems count={total - items.length} loading={loading} />
            </>
          ) : (
            <EmptyList
              title="아직 저장한 혜택이 없어요."
              text="혜택 카드의 하트를 눌러 관심 있는 기회를 모아보세요."
              onExplore={onExplore}
            />
          )}
        </div>
        <p className="small-note">
          {online
            ? '저장한 항목은 내 계정에 보관됩니다.'
            : '저장한 항목은 이 브라우저에만 보관됩니다.'}{' '}
          실제 신청 상태가 아닙니다.
        </p>
      </div>
    </div>
  )
}

export function PlanPage({
  savedData,
  loading,
  profile,
  onDetail,
  onPlan,
  onSaved,
  onExplore,
  onToast,
}) {
  const items = savedData.scheduled
    .map((id) => findBenefit(id))
    .filter(Boolean)
    .sort((first, second) => dayCount(first.due) - dayCount(second.due))

  function exportPlan() {
    const downloaded = downloadCalendar(items)
    onToast(
      downloaded
        ? '일정 파일을 만들었어요.'
        : '마감일이 있는 혜택을 먼저 담아주세요.',
    )
  }

  return (
    <div className="view active" id="view-plan">
      <div className="container page-wrap">
        <div className="page-top">
          <div>
            <p className="page-eyebrow">READY FOR YOUR NEXT STEP</p>
            <h1 className="page-title">하나씩, 신청을 준비해요</h1>
            <p className="page-subtitle">
              마감이 가까운 혜택부터 서류와 확인할 내용을 챙겨보세요.
            </p>
          </div>
          <button
            className="btn outline"
            type="button"
            id="exportPlan"
            disabled={!items.some((item) => item.due)}
            onClick={exportPlan}
          >
            일정 파일 받기
          </button>
        </div>
        <div className="plan-layout">
          <div className="timeline-list" id="planList">
            <MissingItems
              count={savedData.scheduled.length - items.length}
              loading={loading}
            />
            {savedData.scheduled.length ? (
              items.map((item) => {
                // 상세 화면과 같이 '필수' 서류만 센다 ('해당되면' 서류 제외)
                const requiredIndexes = item.docs
                  .map((_, index) => index)
                  .filter((index) => !item.docOptional?.[index])
                const total = requiredIndexes.length
                const count = requiredIndexes.filter(
                  (index) =>
                    savedData.docs[item.id]?.[item.documentIds?.[index] ?? index],
                ).length
                const { verdict } = judge(item, profile)
                return (
                  <article className="schedule-row" key={item.id}>
                    <div className="date-box">
                      <strong>
                        {item.due ? Number(item.due.slice(8, 10)) : '?'}
                      </strong>
                      <span>
                        {item.due
                          ? Number(item.due.slice(5, 7)) + '월'
                          : '일정 확인 필요'}
                      </span>
                    </div>
                    <div className="schedule-copy">
                      <h3>{item.name}</h3>
                      <p>
                        <StatusBadge verdict={verdict} />{' '}
                        {item.due
                          ? '마감 ' + dateLabel(item.due) + (isDemoMode ? ' · 예시 일정' : '')
                          : '기한은 공고별 확인이 필요해요.'}
                      </p>
                      <div className="schedule-actions">
                        <button
                          className="btn outline small"
                          type="button"
                          onClick={() => onDetail(item.id)}
                        >
                          서류 준비 확인
                        </button>
                        <button
                          className="text-link"
                          type="button"
                          onClick={() => onPlan(item.id)}
                        >
                          일정에서 빼기
                        </button>
                      </div>
                      <div className="progress-track">
                        <i
                          style={{
                            width:
                              (total
                                ? Math.round((count / total) * 100)
                                : 0) + '%',
                          }}
                        />
                      </div>
                      <div className="progress-copy">
                        {total
                          ? `필수 서류 ${count} / ${total}개 준비`
                          : '서류는 공고 원문에서 확인'}
                      </div>
                    </div>
                  </article>
                )
              })
            ) : (
              <EmptyList
                title="아직 담아둔 일정이 없어요."
                text="혜택 카드의 달력 버튼을 눌러 준비할 혜택을 일정에 담아보세요."
                onExplore={onExplore}
              />
            )}
          </div>
          <aside className="plan-side">
            <h3>
              준비한 만큼,
              <br />
              다음 단계가 쉬워져요.
            </h3>
            <p>
              조건 확인이 필요한 항목은 먼저 원문을 확인해 주세요. 서류는 혜택
              상세 화면에서 체크할 수 있어요.
            </p>
            <button className="btn soft" type="button" onClick={onSaved}>
              저장한 혜택 보기
            </button>
            <p className="small-note">
              일정을 담거나 서류를 체크해도 기관에 신청이 접수되지 않습니다.
            </p>
          </aside>
        </div>
      </div>
    </div>
  )
}
