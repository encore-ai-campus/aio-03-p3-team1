import { useEffect, useRef, useState } from 'react'
import Header from '../features/landing/Header.jsx'
import Footer from '../features/landing/Footer.jsx'
import HomePage from '../features/landing/HomePage.jsx'
import { info } from '../features/landing/info.js'
import ExplorePage from '../features/benefits/ExplorePage.jsx'
import BenefitCard from '../features/benefits/BenefitCard.jsx'
import BenefitDetail from '../features/benefits/BenefitDetail.jsx'
import { byId } from '../features/benefits/benefitsData.js'
import ChatPage from '../features/consultation/ChatPage.jsx'
import { useConsultation } from '../features/consultation/useConsultation.js'
import ProfileDialog from '../features/profile/ProfileDialog.jsx'
import { initialProfile } from '../features/profile/profileData.js'
import { PlanPage, SavedPage } from '../features/planning/PlanningPages.jsx'
import {
  initialSavedData,
  readSavedData,
  writeSavedData,
} from '../features/planning/savedData.js'
import Modal, { ModalHeading } from '../shared/Modal.jsx'
import SvgSprite from '../shared/SvgSprite.jsx'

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

export default function App() {
  const [view, setView] = useState('home')
  const [kind, setKind] = useState('personal')
  const [mode, setMode] = useState('normal')
  const [filters, setFilters] = useState(initialFilters)
  const [profile, setProfile] = useState(initialProfile)
  const [savedData, setSavedData] = useState(() =>
    readSavedData(browserStorage(), Object.keys(byId)),
  )
  const [detailId, setDetailId] = useState(null)
  const [profileKind, setProfileKind] = useState(null)
  const [infoKey, setInfoKey] = useState(null)
  const [toast, setToast] = useState('')
  const toastTimer = useRef(null)
  const section = useRef(null)
  const item = byId[detailId]

  useEffect(() => {
    writeSavedData(browserStorage(), savedData)
  }, [savedData])

  useEffect(() => () => window.clearTimeout(toastTimer.current), [])

  useEffect(() => {
    if (view !== 'home' || !section.current) return
    const id = section.current
    section.current = null
    const frame = window.requestAnimationFrame(() => {
      document.getElementById(id)?.scrollIntoView({
        behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches
          ? 'instant'
          : 'smooth',
      })
    })
    return () => window.cancelAnimationFrame(frame)
  }, [view])

  function showToast(message) {
    setToast(message)
    window.clearTimeout(toastTimer.current)
    toastTimer.current = window.setTimeout(() => setToast(''), 3000)
  }

  function navigate(nextView) {
    section.current = null
    setView(nextView)
    window.scrollTo({ top: 0, behavior: 'instant' })
  }

  function scrollToSection(id) {
    if (view === 'home') {
      document.getElementById(id)?.scrollIntoView({
        behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches
          ? 'instant'
          : 'smooth',
      })
      return
    }
    section.current = id
    setView('home')
  }

  const chat = useConsultation({
    profile,
    setProfile,
    navigate,
    setKind,
    onToast: showToast,
  })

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

  function checkDocument(index, checked) {
    setSavedData((current) => ({
      ...current,
      docs: {
        ...current.docs,
        [item.id]: { ...current.docs[item.id], [index]: checked },
      },
    }))
  }

  function openProfile() {
    setProfileKind(item?.kind ?? kind)
  }

  function saveProfile(nextProfile) {
    setProfile(nextProfile)
    setProfileKind(null)
    if (chat.reviewed) chat.review(nextProfile)
    else if (chat.intent) chat.edit(nextProfile)
    showToast('입력한 조건을 반영했어요.')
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

  return (
    <>
      <SvgSprite />
      <Header
        view={view}
        savedCount={savedData.saved.length}
        onNavigate={navigate}
        onScroll={scrollToSection}
      />
      <main id="main">
        {view === 'home' && (
          <HomePage
            onNavigate={navigate}
            onScroll={scrollToSection}
            onSample={chat.start}
            onCategory={onCategory}
            onDetail={setDetailId}
          >
            {homeBenefits.map((id) => renderCard(byId[id]))}
          </HomePage>
        )}
        {view === 'explore' && (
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
          />
        )}
        {view === 'chat' && (
          <ChatPage
            chat={chat}
            profile={profile}
            onProfile={openProfile}
            onDetail={setDetailId}
            navigate={navigate}
          />
        )}
        {view === 'saved' && (
          <SavedPage
            items={savedData.saved.map((id) => byId[id]).filter(Boolean)}
            renderCard={renderCard}
            onExplore={() => navigate('explore')}
          />
        )}
        {view === 'plan' && (
          <PlanPage
            savedData={savedData}
            profile={profile}
            onDetail={setDetailId}
            onPlan={planBenefit}
            onSaved={() => navigate('saved')}
            onExplore={() => navigate('explore')}
            onToast={showToast}
          />
        )}
      </main>
      <Footer
        onNavigate={navigate}
        onScroll={scrollToSection}
        onInfo={setInfoKey}
      />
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
            혜택 상세 · 예시 공고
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
