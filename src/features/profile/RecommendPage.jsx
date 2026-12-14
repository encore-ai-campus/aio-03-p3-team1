import { benefits, dayCount, judge } from '../benefits/benefitsData.js'
import { completeness, profileChips } from './benefitProfile.js'
import './myProfile.css'

// 내 프로필로 고른 추천 혜택. 조건이 안 맞는 혜택은 빼고,
// 조건이 맞는 것 → 확인이 필요한 것 순서로, 같은 그룹 안에서는 마감이 가까운 순서로 보여준다.
export default function RecommendPage({
  myProfile,
  judgeProfile,
  renderCard,
  onEdit,
  onExplore,
  onChat,
}) {
  const kinds = myProfile.isBusiness ? ['personal', 'business'] : ['personal']
  const judged = benefits
    .filter((item) => kinds.includes(item.kind))
    .map((item) => ({ item, verdict: judge(item, judgeProfile).verdict }))
    .filter(({ verdict }) => verdict !== 'fail')
    // 이미 마감된 공고는 추천하지 않는다
    .filter(({ item }) => !item.due || dayCount(item.due) >= 0)
    .sort((a, b) => dayCount(a.item.due) - dayCount(b.item.due))
  const isSoon = ({ item }) => item.due && dayCount(item.due) <= 7
  const urgent = judged.filter(isSoon)
  const ready = judged.filter((row) => row.verdict === 'pass' && !isSoon(row))
  const check = judged.filter((row) => row.verdict === 'need' && !isSoon(row))
  const soon = urgent.length
  const passCount = judged.filter((row) => row.verdict === 'pass').length
  const needCount = judged.length - passCount
  const shown = 10
  const { filled, total } = completeness(myProfile)
  const chips = profileChips(myProfile)

  return (
    <div className="view active" id="view-recommend">
      <div className="container page-wrap">
        <div className="page-top">
          <div>
            <p className="page-eyebrow">추천 혜택</p>
            <h1 className="page-title">
              {chips.length
                ? chips.slice(0, 3).join(' · ') + ' 님께 맞는 혜택'
                : '나를 위한 추천 혜택'}
            </h1>
            <p className="page-subtitle">
              내 조건으로 미리 골라 뒀어요. 따로 찾지 않아도 돼요.
            </p>
          </div>
          <button type="button" className="btn outline" onClick={onEdit}>
            프로필 수정
          </button>
        </div>

        <div className="rc-summary">
          <div className="rc-chips">
            {chips.length ? (
              chips.map((chip) => <span key={chip}>{chip}</span>)
            ) : (
              <span className="muted">아직 입력한 조건이 없어요</span>
            )}
          </div>
          <div className="rc-stats">
            <div className="good">
              <b>{passCount}건</b>
              <span>바로 신청 가능</span>
            </div>
            <div>
              <b>{needCount}건</b>
              <span>확인하면 가능</span>
            </div>
            <div className={soon ? 'hot' : undefined}>
              <b>{soon}건</b>
              <span>7일 안에 마감</span>
            </div>
          </div>
          {filled < total && (
            <p className="rc-hint">
              프로필을 {total - filled}칸 더 채우면 &lsquo;확인 필요&rsquo;가
              줄고 추천이 정확해져요.{' '}
              <button type="button" className="text-link" onClick={onEdit}>
                채우러 가기
              </button>
            </p>
          )}
        </div>

        {urgent.length > 0 && (
          <section className="rc-group">
            <h2>
              놓치기 전에 <small>7일 안에 마감돼요</small>
            </h2>
            <div className="benefit-grid">
              {urgent.slice(0, shown).map(({ item }) => renderCard(item))}
            </div>
          </section>
        )}
        {ready.length > 0 && (
          <section className="rc-group">
            <h2>
              조건이 모두 맞아요 <small>마감이 가까운 순서</small>
            </h2>
            <div className="benefit-grid">
              {ready.slice(0, shown).map(({ item }) => renderCard(item))}
            </div>
          </section>
        )}
        {check.length > 0 && (
          <section className="rc-group">
            <h2>
              확인하면 받을 수 있어요{' '}
              <small>모르는 조건이 있어 원문 확인이 필요해요</small>
            </h2>
            <div className="benefit-grid">
              {check.slice(0, shown).map(({ item }) => renderCard(item))}
            </div>
            {check.length > shown && (
              <button type="button" className="rc-more" onClick={onExplore}>
                {check.length - shown}건 더 보기 · 혜택 탐색에서
              </button>
            )}
          </section>
        )}
        {judged.length === 0 && (
          <div className="empty">
            <h3>지금 프로필 조건에 맞는 혜택이 없어요.</h3>
            <p>조건을 바꾸거나, AI 상담으로 상황을 자세히 알려주세요.</p>
            <button type="button" className="btn soft" onClick={onChat}>
              AI 상담하기
            </button>
          </div>
        )}
        <p className="section-footnote">
          조건이 안 맞는 혜택은 뺐어요. 전체 목록은{' '}
          <button type="button" className="text-link" onClick={onExplore}>
            혜택 탐색
          </button>
          에서 볼 수 있어요. 모든 공고는 시연용 예시입니다.
        </p>
      </div>
    </div>
  )
}
