import Icon from '../../shared/Icon.jsx'
import BenefitCard from './BenefitCard.jsx'
import {
  benefits,
  filterBenefits,
  isUnknown,
  valueText,
  verdictLabels,
} from './benefitsData.js'

const benefitKinds = { personal: '개인 혜택', business: '사장님 지원' }
const initialFilters = {
  query: '',
  category: '전체',
  status: 'all',
  sort: 'due',
}

const modeOptions = {
  normal: '정상 조회',
  fallback: '이전 수집 자료',
  error: '사장님 조회 실패',
  empty: '정상 조회 · 결과 없음',
}

const modeMessages = {
  fallback: {
    icon: 'clock',
    title: '사장님 지원은 이전 수집 자료를 보여드려요.',
    copy: '갱신 실패 시연 · 2026.12.09 03:10 기준 · 신청 전에 공고 원문을 다시 확인해 주세요.',
  },
  error: {
    icon: 'info',
    title: '사장님 지원 자료를 확인하지 못했어요.',
    copy: '조회 실패 시연입니다. 개인 혜택과 저장해 둔 신청 준비 일정은 계속 확인할 수 있어요.',
  },
}

const emptyMessages = {
  filtered: {
    title: '검색 조건에 맞는 예시가 없어요.',
    copy: '검색어를 바꾸거나 분야·조건 필터를 초기화해 보세요.',
    action: '필터 초기화',
  },
  empty: {
    title: '조회는 완료했지만, 맞는 혜택이 없어요.',
    copy: '정상 조회 후 결과가 0건인 상황을 시연하고 있어요. 자료 조회 실패와는 다른 상태예요.',
    action: '정상 예시로 돌아가기',
  },
  error: {
    title: '사장님 지원을 조회하지 못했어요.',
    copy: '혜택이 없다는 뜻은 아니에요. 먼저 확인 가능한 개인 혜택을 살펴보거나 정상 조회 예시로 돌아갈 수 있어요.',
    action: '정상 예시로 돌아가기',
  },
}

const profileFields = {
  personal: ['age', 'region', 'job', 'household', 'income', 'housing'],
  business: ['bizRegion', 'industry', 'years', 'revenue', 'workers'],
}

export default function ExplorePage({
  kind,
  setKind,
  filters,
  setFilters,
  mode,
  onMode,
  profile,
  savedData,
  onSave,
  onPlan,
  onDetail,
  onProfile,
  onReset,
  onToast,
  onChat,
}) {
  const categories = [
    '전체',
    ...new Set(
      benefits
        .filter((item) => item.kind === kind)
        .map((item) => item.category),
    ),
  ]
  const category = categories.includes(filters.category)
    ? filters.category
    : '전체'
  const list = filterBenefits({
    kind,
    mode,
    filters: { ...filters, category },
    profile,
  })
  const businessError = kind === 'business' && mode === 'error'
  const banner = modeMessages[mode]
  const empty =
    emptyMessages[
      businessError ? 'error' : mode === 'empty' ? 'empty' : 'filtered'
    ]
  const fields = profileFields[kind]
  const missing = fields.filter((field) => isUnknown(profile[field])).length
  const summary = fields
    .slice(0, kind === 'personal' ? 4 : 3)
    .map((field) => valueText(field, profile[field]))
    .join(' · ')
  const chips = [benefitKinds[kind]]
  if (category !== '전체') chips.push(category)
  if (filters.status !== 'all') chips.push(verdictLabels[filters.status])
  if (filters.query) chips.push('검색: ' + filters.query)

  function updateFilter(name, value) {
    setFilters((previous) => ({ ...previous, [name]: value }))
  }

  function changeKind(next) {
    setKind(next)
    setFilters((previous) => ({ ...initialFilters, sort: previous.sort }))
  }

  function clearFilters() {
    setFilters({ ...initialFilters })
  }

  function handleEmptyAction() {
    if (empty === emptyMessages.filtered) {
      clearFilters()
      return
    }
    onMode('normal')
    clearFilters()
    onToast?.('정상 조회 예시로 돌아왔어요.')
  }

  return (
    <div className="view active" id="view-explore">
      <div className="container page-wrap">
        <div className="page-top">
          <div>
            <h1 className="page-title">혜택 탐색</h1>
            <p className="page-subtitle">
              조건을 고르면 바로 걸러져요. 판정은 내 조건 기준이에요.
            </p>
          </div>
          <button
            type="button"
            className="btn outline"
            data-go="chat"
            onClick={onChat}
          >
            AI에게 맞춰 찾기
          </button>
        </div>
        <div className="profile-strip">
          <div className="profile-avatar">
            <Icon name="person" />
          </div>
          <div className="profile-summary">
            <strong id="profileTitle">
              {kind === 'personal' ? '나의 탐색 조건' : '우리 가게의 탐색 조건'}
            </strong>{' '}
            <span className="profile-state" id="profileFlag">
              {missing ? '추가 확인 ' + missing + '개' : '기본 조건 입력 완료'}
            </span>
            <p id="profileSummary">{summary}</p>
          </div>
          <button
            type="button"
            className="text-link"
            data-open-profile=""
            onClick={onProfile}
          >
            조건 수정하기
          </button>
        </div>
        <div className="toolbar-head">
          <div className="kind-tabs" role="group" aria-label="혜택 대상">
            {Object.entries(benefitKinds).map(([key, label]) => (
              <button
                type="button"
                key={key}
                data-kind={key}
                className={kind === key ? 'active' : ''}
                aria-pressed={kind === key}
                onClick={() => changeKind(key)}
              >
                {label}
              </button>
            ))}
          </div>
          <div className="result-count" id="resultCount" aria-live="polite">
            {businessError ? (
              '자료 조회 불가'
            ) : (
              <>
                검색 결과 <strong>{list.length}</strong>건
              </>
            )}
          </div>
        </div>
        <div className="filter-bar">
          <label className="search-field">
            <Icon name="search" />
            <input
              id="searchInput"
              type="search"
              placeholder="혜택명·분야로 찾아보세요"
              aria-label="혜택 검색"
              value={filters.query}
              onChange={(event) => updateFilter('query', event.target.value)}
            />
          </label>
          <select
            id="categorySelect"
            className="field-select"
            aria-label="혜택 분야"
            value={category}
            onChange={(event) => updateFilter('category', event.target.value)}
          >
            {categories.map((option) => (
              <option key={option} value={option}>
                {option === '전체' ? '모든 분야' : option}
              </option>
            ))}
          </select>
          <select
            id="statusSelect"
            className="field-select"
            aria-label="자격 상태"
            value={filters.status}
            onChange={(event) => updateFilter('status', event.target.value)}
          >
            <option value="all">모든 조건 상태</option>
            {Object.entries(verdictLabels).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
          <select
            id="sortSelect"
            className="field-select"
            aria-label="혜택 정렬"
            value={filters.sort}
            onChange={(event) => updateFilter('sort', event.target.value)}
          >
            <option value="due">마감 가까운 순</option>
            <option value="match">조건 일치순</option>
            <option value="name">이름순</option>
          </select>
        </div>
        <div className="filter-bottom">
          <div className="chips" id="filterChips">
            {chips.map((chip) => (
              <span className="chip" key={chip}>
                {chip}
              </span>
            ))}
          </div>
          <button
            type="button"
            className="clear-filter"
            id="clearFilters"
            onClick={clearFilters}
          >
            필터 초기화
          </button>
        </div>
        <div id="modeBanner">
          {banner && (
            <div
              className={mode === 'error' ? 'mode-banner error' : 'mode-banner'}
            >
              <Icon name={banner.icon} />
              <div>
                <strong>{banner.title}</strong>
                {banner.copy}
              </div>
            </div>
          )}
        </div>
        <div className="benefit-grid" id="exploreCards">
          {list.length ? (
            list.map((item) => (
              <BenefitCard
                key={item.id}
                item={item}
                profile={profile}
                mode={mode}
                saved={savedData.saved.includes(item.id)}
                planned={savedData.scheduled.includes(item.id)}
                onSave={onSave}
                onPlan={onPlan}
                onDetail={onDetail}
              />
            ))
          ) : (
            <div className="empty">
              <Icon name="search" />
              <h3>{empty.title}</h3>
              <p>{empty.copy}</p>
              <button
                type="button"
                className="btn soft"
                onClick={handleEmptyAction}
              >
                {empty.action}
              </button>
            </div>
          )}
        </div>
        <p className="section-footnote">
          모든 공고와 금액·날짜는 시연용입니다. 실제 자격 심사나 신청 접수로
          연결되지 않습니다.
        </p>
        <div className="demo-controls">
          <span>시연 기준일 2026.12.10 · 화면 상태를 바꿔 볼 수 있어요.</span>
          <div>
            <label htmlFor="demoMode">상태 체험</label>
            <select
              id="demoMode"
              className="field-select"
              value={mode}
              onChange={(event) => onMode(event.target.value)}
            >
              {Object.entries(modeOptions).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
            <button type="button" id="resetDemo" onClick={onReset}>
              데모 초기화
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
