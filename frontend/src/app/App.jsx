import { Suspense, lazy, useEffect, useRef, useState } from 'react'
import { Route, Routes, useLocation, useNavigate } from 'react-router'
import { paths } from './routes.js'
import PublicLayout, { NotFoundPage } from './layouts/PublicLayout.jsx'
import UserLayout from './layouts/UserLayout.jsx'
import DemoSwitcher from './layouts/DemoSwitcher.jsx'
import Header from '../features/landing/Header.jsx'
import Footer from '../features/landing/Footer.jsx'
import HomePage, { BriefingCard } from '../features/landing/HomePage.jsx'
import { useBriefing } from '../features/profile/useRecommendations.js'
import { info } from '../features/landing/info.js'
import BenefitCard from '../features/benefits/BenefitCard.jsx'
import BenefitDetail from '../features/benefits/BenefitDetail.jsx'
import {
  benefits,
  byId,
  dayCount,
  findBenefit,
} from '../features/benefits/benefitsData.js'
import { useBenefits } from '../features/benefits/useBenefits.js'
import {
  sendConsultationTurn,
  getTrace,
  fromConditions,
  getBenefitStates,
  getConditions,
  patchBenefitState,
  saveConditions,
  saveChatConditions,
} from '../shared/backend.js'
import { isDemoMode } from '../shared/config.js'
import { useConsultation } from '../features/consultation/useConsultation.js'
import ProfileDialog from '../features/profile/ProfileDialog.jsx'
import { formatProfileValue, initialProfile } from '../features/profile/profileData.js'
import {
  fromJudgeProfile,
  readMyProfile,
  toJudgeProfile,
  writeMyProfile,
} from '../features/profile/benefitProfile.js'
import {
  initialSavedData,
  readSavedData,
  writeSavedData,
} from '../features/planning/savedData.js'
import Modal, { ModalHeading } from '../shared/Modal.jsx'
import SvgSprite from '../shared/SvgSprite.jsx'
import { PageSkeleton } from '../shared/Skeleton.jsx'
import RouteErrorBoundary from '../shared/RouteErrorBoundary.jsx'
import { useAuth } from '../features/auth/AuthProvider.jsx'

// 화면별 파일 나누기: 첫 접속에는 홈에 필요한 코드만 내려받고,
// 나머지 화면은 브라우저가 한가할 때 미리 받아 둔다(preloadPages).
// 그래서 메뉴를 눌렀을 때는 대부분 기다림 없이 바로 열린다.
const pageLoaders = {
  login: () => import('../features/auth/LoginPage.jsx'),
  explore: () => import('../features/benefits/ExplorePage.jsx'),
  chat: () => import('../features/consultation/ChatPage.jsx'),
  myProfile: () => import('../features/profile/MyProfilePage.jsx'),
  recommend: () => import('../features/profile/RecommendPage.jsx'),
  planning: () => import('../features/planning/PlanningPages.jsx'),
  admin: () => import('./layouts/AdminLayout.jsx'),
}
const LoginPage = lazy(pageLoaders.login)
const ExplorePage = lazy(pageLoaders.explore)
const ChatPage = lazy(pageLoaders.chat)
const MyProfilePage = lazy(pageLoaders.myProfile)
const RecommendPage = lazy(pageLoaders.recommend)
const PlanPage = lazy(() =>
  pageLoaders.planning().then((module) => ({ default: module.PlanPage })),
)
const SavedPage = lazy(() =>
  pageLoaders.planning().then((module) => ({ default: module.SavedPage })),
)
const AdminLayout = lazy(pageLoaders.admin)
const AdminPending = lazy(() =>
  pageLoaders.admin().then((module) => ({ default: module.AdminPending })),
)

function preloadPages() {
  for (const load of Object.values(pageLoaders)) load().catch(() => {})
}

const initialFilters = {
  query: '',
  category: '전체',
  status: 'all',
  sort: 'due',
}
const homeBenefits = ['p1', 'p2', 'p3', 'b1']

function toggleItem(list, id) {
  return list.includes(id) ? list.filter((item) => item !== id) : [...list, id]
}

function browserStorage() {
  try {
    return window.localStorage
  } catch {
    return null
  }
}

function scrollBehavior() {
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches
    ? 'instant'
    : 'smooth'
}

export default function App() {
  const location = useLocation()
  const routerNavigate = useNavigate()
  const auth = useAuth()
  const [kind, setKind] = useState('personal')
  const [mode, setMode] = useState('normal')
  const [filters, setFilters] = useState(initialFilters)
  const [myProfile, setMyProfile] = useState(() =>
    readMyProfile(browserStorage(), isDemoMode),
  )
  const [profile, setProfile] = useState(() => ({
    ...initialProfile,
    ...toJudgeProfile(myProfile),
  }))
  const previousMyProfile = useRef(myProfile)
  useEffect(() => {
    if (previousMyProfile.current !== myProfile) {
      writeMyProfile(browserStorage(), myProfile)
      previousMyProfile.current = myProfile
    }
  }, [myProfile])
  const [savedData, setSavedData] = useState(() =>
    readSavedData(browserStorage(), isDemoMode ? Object.keys(byId) : null),
  )
  const [detailId, setDetailId] = useState(null)
  const [profileKind, setProfileKind] = useState(null)
  const [infoKey, setInfoKey] = useState(null)
  const [toast, setToast] = useState('')
  const toastTimer = useRef(null)
  // 백엔드 연결 상태: 백엔드 주소가 있고 로그인했으면 조건·저장 상태를 서버에 저장한다.
  const online = !isDemoMode && Boolean(auth.user)
  const notices = useBenefits(auth.user?.id ?? null)
  const item = findBenefit(detailId)
  // 홈 카드: 실제 공고면 마감이 가까운 4건, 예시면 정해 둔 4건
  const homeItems =
    notices.source === 'api'
      ? benefits
          .filter((benefit) => benefit.due && dayCount(benefit.due) >= 0)
          .sort((a, b) => dayCount(a.due) - dayCount(b.due))
          .slice(0, 4)
      : homeBenefits.map(findBenefit)

  useEffect(() => {
    writeSavedData(browserStorage(), savedData)
  }, [savedData])

  // 로그인하면 서버에 저장된 내 조건과 저장·일정 상태를 불러온다.
  useEffect(() => {
    if (!online) return
    let active = true
    getConditions()
      .then((conditions) => {
        const loaded = fromConditions(conditions)
        if (!active || !Object.keys(loaded).length) return
        setProfile((current) => ({ ...current, ...loaded }))
        // 내 프로필 화면도 서버에 저장된 값(나이 등)으로 채운다.
        setMyProfile((current) => fromJudgeProfile({}, loaded, current))
      })
      .catch(() => {})
    getBenefitStates()
      .then((states) => active && setSavedData(states))
      .catch(() => {})
    return () => {
      active = false
    }
  }, [online, auth.user?.id])

  // 상담 결과 등 목록에 없는 혜택을 열면 상세를 따로 불러온다.
  const ensureBenefit = notices.ensure
  useEffect(() => {
    if (detailId && !findBenefit(detailId)) {
      ensureBenefit(detailId).catch(() => {
        showToast('혜택 정보를 불러오지 못했어요.')
        setDetailId(null)
      })
    }
  }, [detailId, ensureBenefit])

  // 저장·일정에 담은 혜택은 목록(마감이 가까운 일부)에 없을 수 있어 하나씩 불러와 채운다.
  // 목록을 다시 불러오면 추가한 혜택이 지워지므로 그때마다(loads) 다시 채운다.
  const [fillingSaved, setFillingSaved] = useState(false)
  const keptIds = [...new Set([...savedData.saved, ...savedData.scheduled])]
    .filter((id) => id.includes('.'))
    .join(',')
  useEffect(() => {
    if (!online || notices.loading) return
    const missing = keptIds.split(',').filter((id) => id && !findBenefit(id))
    if (!missing.length) return
    let active = true
    setFillingSaved(true)
    Promise.allSettled(missing.map(ensureBenefit)).then(
      () => active && setFillingSaved(false),
    )
    return () => {
      active = false
      setFillingSaved(false)
    }
  }, [online, keptIds, notices.loading, notices.loads, ensureBenefit])

  // 서버 저장 실패 시 화면을 되돌리고 알린다.
  function syncState(id, patch, undo) {
    if (!online || !id.includes('.')) return
    patchBenefitState(id, patch).catch((error) => {
      undo()
      showToast(error.message || '저장하지 못했어요. 다시 시도해 주세요.')
    })
  }

  function syncConditions(nextProfile) {
    if (!online) return
    saveConditions(nextProfile)
      .then(() => notices.reload())
      .catch(() => showToast('조건을 서버에 저장하지 못했어요. 이 화면에만 반영돼요.'))
  }

  useEffect(() => () => window.clearTimeout(toastTimer.current), [])

  // 첫 화면이 뜬 뒤 브라우저가 한가할 때 다른 화면 파일을 미리 받아 둔다.
  useEffect(() => {
    if ('requestIdleCallback' in window) {
      const id = window.requestIdleCallback(preloadPages, { timeout: 3000 })
      return () => window.cancelIdleCallback(id)
    }
    const id = window.setTimeout(preloadPages, 1500)
    return () => window.clearTimeout(id)
  }, [])

  // 주소가 바뀔 때마다: #섹션이 있으면 그 위치로, 없으면 페이지 맨 위로 이동
  useEffect(() => {
    const id = location.hash.slice(1)
    const frame = window.requestAnimationFrame(() => {
      const target = id && document.getElementById(id)
      if (target) target.scrollIntoView({ behavior: scrollBehavior() })
      else window.scrollTo({ top: 0, behavior: 'instant' })
    })
    return () => window.cancelAnimationFrame(frame)
  }, [location.key, location.hash])

  function showToast(message) {
    setToast(message)
    window.clearTimeout(toastTimer.current)
    toastTimer.current = window.setTimeout(() => setToast(''), 3000)
  }

  // 기존 컴포넌트가 쓰는 화면 이름(view)을 URL로 바꿔 이동한다.
  // 같은 주소로 다시 이동할 때는 방문 기록을 쌓지 않는다.
  function navigate(nextView) {
    const to = paths[nextView] ?? nextView
    routerNavigate(to, { replace: to === location.pathname })
  }

  function scrollToSection(id) {
    routerNavigate(
      { pathname: paths.home, hash: id },
      { replace: location.pathname === paths.home },
    )
  }

  // 챗봇이 대화에서 알아낸 조건을 내 프로필 선택값에도 반영한다.
  function setProfileFromChat(nextProfile) {
    setProfile(nextProfile)
    const nextMy = fromJudgeProfile(profile, nextProfile, myProfile)
    if (JSON.stringify(nextMy) === JSON.stringify(myProfile)) return
    setMyProfile(nextMy)
    syncConditions(nextProfile)
  }

  function applyChatConditions(updates) {
    const changes = fromConditions(updates)
    setProfile((current) => ({ ...current, ...changes }))
    setMyProfile((current) => fromJudgeProfile({}, changes, current))
    return saveChatConditions(updates)
      .then(() => notices.reload())
      .catch(() => showToast('상담에서 확인한 조건을 서버에 저장하지 못했어요.'))
  }

  const chat = useConsultation({
    profile,
    setProfile: setProfileFromChat,
    onConditionUpdates: applyChatConditions,
    navigate,
    setKind,
    onToast: showToast,
    sessionKey: online ? auth.user.id : null,
    api: online ? { sendTurn: sendConsultationTurn, trace: getTrace } : null,
  })

  // 상담 결과 혜택 중 목록에 없는 것은 상세를 불러와 카드로 보여 준다.
  useEffect(() => {
    chat.candidates
      .filter((candidate) => candidate.id?.includes('.') && !findBenefit(candidate.id))
      .forEach((candidate) => ensureBenefit(candidate.id).catch(() => {}))
  }, [chat.candidates, ensureBenefit])

  function onCategory(category) {
    setKind('personal')
    setMode('normal')
    setFilters({ ...initialFilters, category })
    navigate('explore')
  }

  function changeMode(nextMode) {
    setMode(nextMode)
    if (nextMode === 'error' || nextMode === 'fallback') setKind('business')
    setFilters((current) => ({ ...initialFilters, sort: current.sort }))
  }

  function resetDemo() {
    setSavedData(initialSavedData())
    setProfile(initialProfile)
    setKind('personal')
    setMode('normal')
    setFilters(initialFilters)
    chat.reset(false)
    showToast('데모 데이터와 저장 상태를 초기화했어요.')
  }

  function saveBenefit(id) {
    const undo = () =>
      setSavedData((current) => ({
        ...current,
        saved: toggleItem(current.saved, id),
      }))
    syncState(id, { saved: !savedData.saved.includes(id) }, undo)
    showToast(
      savedData.saved.includes(id)
        ? '저장한 혜택에서 해제했어요.'
        : '관심 있는 혜택을 저장했어요.',
    )
    setSavedData((current) => ({
      ...current,
      saved: toggleItem(current.saved, id),
    }))
  }

  function planBenefit(id) {
    const undo = () =>
      setSavedData((current) => ({
        ...current,
        scheduled: toggleItem(current.scheduled, id),
      }))
    syncState(id, { planned: !savedData.scheduled.includes(id) }, undo)
    showToast(
      savedData.scheduled.includes(id)
        ? '신청 준비 일정에서 뺐어요.'
        : '신청 준비 일정에 담았어요. 실제 신청은 접수되지 않아요.',
    )
    setSavedData((current) => ({
      ...current,
      scheduled: toggleItem(current.scheduled, id),
    }))
  }

  // key: 실제 공고는 서류 id, 예시 공고는 순서 번호
  function checkDocument(key, checked) {
    const update = (value) => (current) => ({
      ...current,
      docs: {
        ...current.docs,
        [item.id]: { ...current.docs[item.id], [key]: value },
      },
    })
    setSavedData(update(checked))
    syncState(item.id, { document_checks: { [key]: checked } }, () =>
      setSavedData(update(!checked)),
    )
  }

  function openProfile() {
    setProfileKind(item?.kind ?? kind)
  }

  function saveProfile(nextProfile) {
    setProfile(nextProfile)
    syncConditions(nextProfile)
    setProfileKind(null)
    if (!chat.live) {
      if (chat.reviewed) chat.review(nextProfile)
      else if (chat.intent) chat.edit(nextProfile)
    }
    showToast('입력한 조건을 반영했어요.')
  }

  // 내 프로필 저장: 이 브라우저에 보관하고, 탐색·상담에서 쓰는 조건에도 반영한다.
  function saveMyProfile(next) {
    setMyProfile(next)
    const nextProfile = { ...profile, ...toJudgeProfile(next) }
    setProfile(nextProfile)
    syncConditions(nextProfile)
    showToast('프로필을 저장했어요. 맞춤 추천을 다시 골랐어요.')
    navigate('recommend')
  }

  async function logout() {
    await auth.signOut()
    showToast('로그아웃했어요.')
    navigate('home')
  }

  function renderCard(benefit) {
    return (
      <BenefitCard
        key={benefit.id}
        item={benefit}
        profile={profile}
        saved={savedData.saved.includes(benefit.id)}
        planned={savedData.scheduled.includes(benefit.id)}
        mode={mode}
        onSave={saveBenefit}
        onPlan={planBenefit}
        onDetail={setDetailId}
      />
    )
  }

  const publicHeader = (
    <Header
      items={[
        ['how', '서비스 소개'],
        ['recommended', '혜택 둘러보기'],
        ['faq', '자주 묻는 질문'],
      ].map(([id, label]) => ({
        key: id,
        label,
        onClick: () => scrollToSection(id),
      }))}
      onHome={() => navigate('home')}
      onLogin={auth.user ? undefined : () => navigate('login')}
      onStart={() => navigate('chat')}
    />
  )
  // ── 오늘의 줍줍: 찾아보지 않아도 줍줍이 먼저 알려 주는 것 ─────────
  const briefing = useBriefing({
    enabled: online && notices.source === 'api',
    userId: auth.user?.id ?? null,
    kinds: myProfile.isBusiness ? ['personal', 'business'] : ['personal'],
    refreshKey: (auth.user?.id ?? 'guest') + ':' + notices.version,
  })
  // 저장하거나 일정에 담은 혜택 중 7일 안에 마감되는 것 + 남은 필수 서류
  const deadlines = [...new Set([...savedData.saved, ...savedData.scheduled])]
    .map(findBenefit)
    .filter((benefit) => benefit?.due && dayCount(benefit.due) >= 0 && dayCount(benefit.due) <= 7)
    .sort((a, b) => dayCount(a.due) - dayCount(b.due))
    .slice(0, 3)
    .map((benefit) => {
      const keys = benefit.docs
        .map((_, index) => index)
        .filter((index) => !benefit.docOptional?.[index])
        .map((index) => benefit.documentIds?.[index] ?? index)
      const checkedDocs = savedData.docs[benefit.id] ?? {}
      return {
        id: benefit.id,
        name: benefit.name,
        days: dayCount(benefit.due),
        total: keys.length,
        left: keys.filter((key) => !checkedDocs[key]).length,
      }
    })
  // 비어 있으면 판정이 '확인 필요'로 남는 조건 하나를 먼저 채우도록 권한다.
  const missingLabels = { income: '가구 소득 구간', household: '가구 형태', housing: '주거 상태', job: '현재 상태' }
  const missing = Object.keys(missingLabels).find(
    (key) => !profile[key] || profile[key] === 'unknown',
  )
  const needCount = briefing.items.filter((item) => item.serverVerdict === 'need').length
  const tip = missing
    ? {
        title: `${missingLabels[missing]}만 알려 주면 판정이 더 정확해져요`,
        text: needCount
          ? `추천 지원 중 ${needCount}건이 아직 '확인 필요'예요. 내 프로필에서 바로 채울 수 있어요.`
          : '내 프로필에서 바로 채울 수 있어요.',
      }
    : null
  const today = new Date()
  const briefingCard = online && (
    <BriefingCard
      dateText={`${today.getMonth() + 1}월 ${today.getDate()}일`}
      chips={[
        profile.age && profile.age + '세',
        profile.region,
        profile.job && profile.job !== 'unknown' && formatProfileValue('job', profile.job),
      ].filter(Boolean)}
      loading={briefing.loading}
      firstVisit={briefing.firstVisit}
      fresh={briefing.fresh}
      deadlines={deadlines}
      tip={tip}
      onDetail={setDetailId}
      onViewNew={() => {
        briefing.markSeen()
        document.getElementById('view-recommend')?.scrollIntoView({ behavior: 'smooth' })
      }}
      onPlan={() => navigate('plan')}
      onTip={() => navigate('profile')}
    />
  )

  // 신청 준비 알림: 일정에 담은 혜택 중 마감 전인 것, 마감이 가까운 순
  const planned = savedData.scheduled
    .map(findBenefit)
    .filter((benefit) => benefit && (!benefit.due || dayCount(benefit.due) >= 0))
    .sort((a, b) => dayCount(a.due) - dayCount(b.due))
  // 🔔 알림: 새로 맞는 지원 → 마감 임박 → 일정 → 조건 채우기 순
  const freshAlerts = briefing.fresh.slice(0, 3).map((benefit) => ({
    key: 'new-' + benefit.id,
    title: (briefing.firstVisit ? '맞는 지원 · ' : '새로 맞는 지원 · ') + benefit.name,
    meta: benefit.due ? benefit.due.slice(5).replace('-', '.') + ' 마감' : benefit.value,
    fresh: true,
    onClick: () => setDetailId(benefit.id),
  }))
  const urgentIds = new Set(deadlines.map((deadline) => deadline.id))
  const deadlineAlerts = deadlines.map((deadline) => ({
    key: 'due-' + deadline.id,
    title: (deadline.days === 0 ? '오늘 마감 · ' : `D-${deadline.days} · `) + deadline.name,
    meta: deadline.total ? `필수 서류 ${deadline.left}개 남음` : '서류는 원문 확인',
    urgent: true,
    onClick: () => setDetailId(deadline.id),
  }))
  const alerts = {
    title: online ? '알림' : '신청 준비 일정',
    count: online ? briefing.fresh.length + deadlines.length : planned.length,
    active: location.pathname === paths.plan,
    onViewAll: () => navigate('plan'),
    onReadAll: online && briefing.fresh.length ? briefing.markSeen : null,
    items: [
      ...freshAlerts,
      ...deadlineAlerts,
      ...planned.filter((benefit) => !urgentIds.has(benefit.id)).slice(0, 3).map((benefit) => {
      const days = benefit.due ? dayCount(benefit.due) : null
      return {
        key: benefit.id,
        title: benefit.name,
        urgent: days != null && days <= 3,
        meta:
          days == null
            ? '마감일 원문 확인'
            : (days === 0 ? '오늘 마감' : 'D-' + days) +
              ' · ' +
              benefit.due.slice(5).replace('-', '.') +
              ' 마감',
        onClick: () => setDetailId(benefit.id),
      }
    }),
      ...(online && tip
        ? [{ key: 'tip', title: '조건 채우기 · ' + missingLabels[missing], meta: tip.text, onClick: () => navigate('profile') }]
        : []),
    ],
  }

  const userHeader = (
    <Header
      items={[
        ['chat', 'AI 맞춤상담'],
        ['recommend', '추천 혜택'],
        ['explore', '혜택 탐색'],
      ].map(([view, label]) => ({
        key: view,
        label,
        active: location.pathname === paths[view],
        onClick: () => navigate(view),
      }))}
      alerts={alerts}
      accountItems={[
        ['profile', '내 프로필', 'person'],
        ['saved', '저장한 혜택', 'heart', savedData.saved.length],
      ].map(([view, label, icon, badge]) => ({
        key: view,
        label,
        icon,
        badge,
        active: location.pathname === paths[view],
        onClick: () => navigate(view),
      }))}
      onHome={() => navigate('home')}
      onStart={() => navigate('chat')}
      userEmail={auth.user?.email}
      onLogout={auth.user ? logout : undefined}
    />
  )
  const footer = (
    <Footer
      onNavigate={navigate}
      onScroll={scrollToSection}
      onInfo={setInfoKey}
    />
  )

  return (
    <>
      <SvgSprite />
      <DemoSwitcher />
      <RouteErrorBoundary resetKey={location.pathname}>
        <Suspense fallback={<PageSkeleton />}>
          <Routes>
            <Route path="login" element={<LoginPage />} />
            <Route
              element={<PublicLayout header={publicHeader} footer={footer} />}
            >
              <Route
                index
                element={
                  <HomePage
                    onNavigate={navigate}
                    onScroll={scrollToSection}
                    onSample={chat.start}
                    onCategory={onCategory}
                    onDetail={setDetailId}
                    stats={notices.source === 'api' ? notices.totals : null}
                    benefitSource={notices.source}
                    benefitsLoading={notices.loading}
                  >
                    {homeItems.map(renderCard)}
                  </HomePage>
                }
              />
              <Route path="*" element={<NotFoundPage />} />
            </Route>
            <Route
              path="app"
              element={<UserLayout header={userHeader} footer={footer} />}
            >
              <Route
                index
                element={
                  <>
                  {briefingCard}
                  <RecommendPage
                    myProfile={myProfile}
                    judgeProfile={profile}
                    renderCard={renderCard}
                    onEdit={() => navigate('profile')}
                    onExplore={() => navigate('explore')}
                    onChat={() => navigate('chat')}
                    live={notices.source === 'api'}
                    refreshKey={(auth.user?.id ?? 'guest') + ':' + notices.version}
                  />
                  </>
                }
              />
              <Route
                path="profile"
                element={
                  <MyProfilePage
                    key={JSON.stringify(myProfile)}
                    profile={myProfile}
                    email={auth.user?.email ?? '로그인 연결 전 · 이 브라우저에 저장돼요'}
                    onSave={saveMyProfile}
                    onCancel={() => navigate('recommend')}
                  />
                }
              />
              <Route
                path="explore"
                element={
                  <ExplorePage
                    kind={kind}
                    setKind={setKind}
                    filters={filters}
                    setFilters={setFilters}
                    mode={mode}
                    onMode={changeMode}
                    profile={profile}
                    savedData={savedData}
                    onSave={saveBenefit}
                    onPlan={planBenefit}
                    onDetail={setDetailId}
                    onProfile={openProfile}
                    onReset={resetDemo}
                    onToast={showToast}
                    onChat={() => navigate('chat')}
                    live={notices.source === 'api'}
                    refreshKey={(auth.user?.id ?? 'guest') + ':' + notices.version}
                  />
                }
              />
              <Route
                path="chat"
                element={
                  <ChatPage
                    chat={chat}
                    profile={profile}
                    onProfile={openProfile}
                    onDetail={setDetailId}
                    navigate={navigate}
                    renderCard={renderCard}
                  />
                }
              />
              <Route
                path="saved"
                element={
                  <SavedPage
                    items={savedData.saved.map(findBenefit).filter(Boolean)}
                    total={savedData.saved.length}
                    loading={fillingSaved || notices.loading}
                    online={online}
                    renderCard={renderCard}
                    onExplore={() => navigate('explore')}
                  />
                }
              />
              <Route
                path="plan"
                element={
                  <PlanPage
                    savedData={savedData}
                    loading={fillingSaved || notices.loading}
                    profile={profile}
                    onDetail={setDetailId}
                    onPlan={planBenefit}
                    onSaved={() => navigate('saved')}
                    onExplore={() => navigate('explore')}
                    onToast={showToast}
                  />
                }
              />
              <Route path="*" element={<NotFoundPage />} />
            </Route>
            <Route path="admin" element={<AdminLayout />}>
              <Route index element={<AdminPending title="운영 요약" />} />
              <Route path="runs" element={<AdminPending title="실행 이력·오류" />} />
              <Route
                path="system"
                element={<AdminPending title="서버·API 상태" />}
              />
              <Route
                path="deployments"
                element={<AdminPending title="배포 이력" />}
              />
              <Route path="*" element={<NotFoundPage />} />
            </Route>
          </Routes>
        </Suspense>
      </RouteErrorBoundary>
      {item && (
        <Modal
          id="detailDialog"
          titleId="detailTitle"
          onDismiss={() => setDetailId(null)}
        >
          <ModalHeading
            closeLabel="혜택 상세 닫기"
            onDismiss={() => setDetailId(null)}
          >
            {item.source ? '혜택 상세 · ' + item.sourceName : '혜택 상세 · 예시 공고'}
          </ModalHeading>
          <div className="dialog-body" id="detailContent">
            <BenefitDetail
              item={item}
              profile={profile}
              saved={savedData.saved.includes(item.id)}
              planned={savedData.scheduled.includes(item.id)}
              checked={savedData.docs[item.id] ?? {}}
              mode={mode}
              onPlan={planBenefit}
              onSave={saveBenefit}
              onProfile={openProfile}
              onDocument={checkDocument}
            />
          </div>
        </Modal>
      )}
      {profileKind && (
        <ProfileDialog
          startingKind={profileKind}
          profile={profile}
          onSave={saveProfile}
          onDismiss={() => setProfileKind(null)}
        />
      )}
      {infoKey && info[infoKey] && (
        <Modal
          id="infoDialog"
          titleId="infoTitle"
          onDismiss={() => setInfoKey(null)}
        >
          <ModalHeading
            id="infoTitle"
            closeLabel="안내 닫기"
            onDismiss={() => setInfoKey(null)}
          >
            {info[infoKey][0]}
          </ModalHeading>
          <div className="dialog-body info-copy" id="infoContent">
            {info[infoKey].slice(1).map((text) => (
              <p key={text}>{text}</p>
            ))}
          </div>
        </Modal>
      )}
      <div
        className={'toast' + (toast ? ' show' : '')}
        id="toast"
        role="status"
        aria-live="polite"
      >
        {toast}
      </div>
    </>
  )
}
