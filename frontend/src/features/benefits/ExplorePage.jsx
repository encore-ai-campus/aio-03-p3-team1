import { useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router'
import Icon from '../../shared/Icon.jsx'
import BenefitCard from './BenefitCard.jsx'
import { CardSkeletons } from '../../shared/Skeleton.jsx'
import { PAGE_SIZE, useBenefitPage } from './useBenefitPage.js'
import { fromConditions, serverCategories } from '../../shared/backend.js'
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
    title: '검색 조건에 맞는 공고가 없어요.',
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

// 페이지 번호: 1 … 4 5 [6] 7 8 … 40
const sortOptions = [
  ['due', '마감순'],
  ['match', '일치순'],
  ['name', '이름순'],
]

function pageNumbers(page, pages) {
  const set = new Set([1, pages, page - 2, page - 1, page, page + 1, page + 2])
  const numbers = [...set].filter((n) => n >= 1 && n <= pages).sort((a, b) => a - b)
  return numbers.flatMap((n, i) =>
    i > 0 && n - numbers[i - 1] > 1 ? ['…', n] : [n],
  )
}

export default function ExplorePage({
  kind: currentKind,
  setKind,
  filters: currentFilters,
  setFilters,
  mode,
  onMode,
  profile: currentProfile,
  savedData,
  onSave,
  onPlan,
  onDetail,
  onProfile,
  onReset,
  onToast,
  onChat,
  live = false,
  refreshKey,
}) {
  const [params, setParams] = useSearchParams()
  const consultationId = params.get('consultation')
  const kind = consultationId ? (params.get('kind') === 'business' ? 'business' : 'personal') : currentKind
  const filters = consultationId
    ? { ...currentFilters, query: params.get('q') ?? '', sort: params.get('sort') ?? 'match', category: params.get('category') ?? '전체', status: params.get('status') ?? 'all' }
    : currentFilters
  const useServer = live || Boolean(consultationId)
  // live: 백엔드 실제 공고 → 서버에서 20건씩, 아니면 예시 공고를 화면에서 20건씩
  const categories = useServer
    ? ['전체', ...serverCategories[kind]]
    : [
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
  const [page, setPage] = useState(1)
  const listTop = useRef(null)
  const filterKey = [kind, filters.query, category, filters.status, filters.sort, consultationId].join('|')
  // 조건이 바뀌면 1쪽부터
  useEffect(() => {
    setPage(1)
  }, [filterKey])
  const server = useBenefitPage({
    enabled: useServer,
    consultationId,
    kind,
    query: filters.query,
    category,
    status: filters.status,
    sort: filters.sort,
    page,
    refreshKey,
  })
  const profile = consultationId
    ? { ...Object.fromEntries(Object.keys(currentProfile).map((key) => [key, 'unknown'])), ...fromConditions(server.conditions) }
    : currentProfile
  const localList = useServer
    ? []
    : filterBenefits({
        kind,
        mode,
        filters: { ...filters, category },
        profile,
      })
  const total = useServer ? server.total : localList.length
  const list = useServer
    ? server.items
    : localList.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE)
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE))

  function goPage(next) {
    setPage(Math.min(Math.max(1, next), pages))
    listTop.current?.scrollIntoView({ block: 'start' })
  }
  const businessError = !useServer && kind === 'business' && mode === 'error'
  const banner = !useServer && modeMessages[mode]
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
    if (consultationId) {
      setParams((current) => { current.set(name === 'query' ? 'q' : 'sort', value); return current }, { replace: true })
    } else setFilters((previous) => ({ ...previous, [name]: value }))
  }

  function changeKind(next) {
    if (consultationId) {
      setParams((current) => { current.set('kind', next); return current })
      setFilters((previous) => ({ ...initialFilters, sort: previous.sort }))
      return
    }
    setKind(next)
    setFilters((previous) => ({ ...initialFilters, sort: previous.sort }))
  }

  function clearFilters() {
    if (consultationId) setParams((current) => { current.set('q', ''); current.set('sort', 'match'); current.delete('category'); current.delete('status'); return current }, { replace: true })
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
              {consultationId ? '상담에서 확인한 조건으로 검색한 공고예요.' : '조건을 고르면 바로 걸러져요. 판정은 내 조건 기준이에요.'}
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
          {!consultationId && <button
            type="button"
            className="text-link"
            data-open-profile=""
            onClick={onProfile}
          >
            조건 수정하기
          </button>}
        </div>
        <div className="toolbar-head">
          <div className="kind-tabs" role="group" aria-label="혜택 대상">
            {Object.entries(benefitKinds).filter(([key]) => !consultationId || server.scope === 'both' || key === kind).map(([key, label]) => (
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
                검색 결과 <strong>{total.toLocaleString('ko-KR')}</strong>건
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
          <div className="sort-seg" role="group" aria-label="혜택 정렬">
            {sortOptions.map(([value, label]) => (
              <button
                key={value}
                type="button"
                aria-pressed={filters.sort === value}
                onClick={() => updateFilter('sort', value)}
              >
                {label}
              </button>
            ))}
          </div>
        </div>
        <div className="chip-filters">
          <div className="chip-row" role="group" aria-label="혜택 분야">
            <span className="chip-label">분야</span>
            {categories.map((option) => (
              <button
                key={option}
                type="button"
                className="filter-chip"
                aria-pressed={category === option}
                onClick={() => updateFilter('category', option)}
              >
                {option}
              </button>
            ))}
          </div>
          <div className="chip-row" role="group" aria-label="자격 상태">
            <span className="chip-label">조건</span>
            {[['all', '전체'], ...Object.entries(verdictLabels)].map(
              ([value, label]) => (
                <button
                  key={value}
                  type="button"
                  className={'filter-chip status-' + value}
                  aria-pressed={filters.status === value}
                  onClick={() => updateFilter('status', value)}
                >
                  {label}
                </button>
              ),
            )}
          </div>
        </div>
        <div className="filter-bottom">
          <div className="chips" id="filterChips">
            {chips.length > 1 &&
              chips.slice(1).map((chip) => (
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
        <div ref={listTop} className="list-anchor" />
        {useServer && server.error && (
          <div className="mode-banner error">
            <Icon name="info" />
            <div>
              <strong>공고를 불러오지 못했어요.</strong>
              {server.error}
            </div>
          </div>
        )}
        {useServer && !server.loading && server.correctedQuery && (
          <p className="search-corrected" role="status">
            ‘{server.searched}’(으)로 찾은 공고가 없어{' '}
            <strong>‘{server.correctedQuery}’</strong> 결과를 보여 드려요.
          </p>
        )}
        <div
          className={
            'benefit-grid' + (useServer && server.loading && list.length ? ' is-loading' : '')
          }
          id="exploreCards"
          aria-busy={useServer && server.loading}
        >
          {useServer && server.loading && !list.length ? (
            <>
              <span className="sr-only" role="status">
                공고를 불러오고 있어요…
              </span>
              <CardSkeletons count={8} />
            </>
          ) : list.length ? (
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
        {pages > 1 && (
          <nav className="pager" aria-label="혜택 목록 페이지">
            <button
              type="button"
              className="pager-btn"
              onClick={() => goPage(page - 1)}
              disabled={page === 1}
              aria-label="이전 페이지"
            >
              <Icon name="chevron" />
            </button>
            {pageNumbers(page, pages).map((number, index) =>
              number === '…' ? (
                <span key={'gap' + index} className="pager-gap">
                  …
                </span>
              ) : (
                <button
                  key={number}
                  type="button"
                  className={'pager-num' + (number === page ? ' on' : '')}
                  aria-current={number === page ? 'page' : undefined}
                  onClick={() => goPage(number)}
                >
                  {number}
                </button>
              ),
            )}
            <button
              type="button"
              className="pager-btn next"
              onClick={() => goPage(page + 1)}
              disabled={page === pages}
              aria-label="다음 페이지"
            >
              <Icon name="chevron" />
            </button>
            <span className="pager-info">
              {((page - 1) * PAGE_SIZE + 1).toLocaleString('ko-KR')}–
              {Math.min(page * PAGE_SIZE, total).toLocaleString('ko-KR')} /{' '}
              {total.toLocaleString('ko-KR')}건
            </span>
          </nav>
        )}
        <p className="section-footnote">
          {live
            ? '정부24 · 기업마당 공고를 모아 보여 드려요. 실제 선정과 신청은 각 기관에서 해요.'
            : '모든 공고와 금액·날짜는 시연용입니다. 실제 자격 심사나 신청 접수로 연결되지 않습니다.'}
        </p>
        {!live && (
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
        )}
      </div>
    </div>
  )
}
