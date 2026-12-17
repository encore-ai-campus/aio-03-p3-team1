import Icon from '../../shared/Icon.jsx'
import { brand } from '../../shared/Brand.jsx'
import { isDemoMode } from '../../shared/config.js'

// 상담이 실제로 거치는 단계(기존 상담 흐름)를 설명하는 예시. 실시간 상태가 아니다.
const processSteps = [
  ['상황 파악', '대화로 내 조건을 확인해요'],
  ['공고 조건 대조', '조건을 공고 기준과 비교해요'],
  ['결과·신청 준비', '서류와 일정까지 정리해요'],
]

export default function HomePage({
  children,
  onNavigate,
  onScroll,
  onSample,
  onCategory,
  onDetail,
  stats,
  benefitSource = 'demo',
  benefitsLoading = false,
}) {
  return (
    <div className="view active" id="view-home">
      <section className="hero">
        <div className="container hero-inner">
          <p className="hero-badge">
            <Icon name="spark" />
            {brand.tagline}
          </p>
          <h1>
            받을 수 있는 정부 지원금,
            <br />
            <span className="hero-accent">놓치기 전에 찾아 드려요.</span>
          </h1>
          <p className="hero-copy">
            정부24와 기업마당에 흩어진 1만여 개 지원 중에서{' '}
            <br />
            상황만 말하면 받을 수 있는 것만 골라 마감 순으로 알려 드려요.
          </p>
          <p className="hero-meaning">
            <b>줍줍</b>은 &lsquo;떨어진 걸 하나씩 줍는다&rsquo;는 말이에요.
            흩어진 지원금에서 내 몫을 <b>찾아 줍고</b>, 마감 전에{' '}
            <b>챙겨 줍는다</b>는 뜻으로 지었어요.
          </p>
          <div className="hero-actions">
            <button
              type="button"
              className="btn"
              onClick={() => onNavigate('chat')}
            >
              내 지원금 찾아보기 <span aria-hidden="true">→</span>
            </button>
            <button
              type="button"
              className="btn outline strong"
              onClick={() => onScroll('how')}
            >
              서비스 알아보기
            </button>
          </div>
          <div className="process-card">
            <div className="process-head">
              <strong>AI 상담 진행 과정</strong>
              <span className="process-tag">예시 흐름</span>
            </div>
            <ol className="process-steps">
              {processSteps.map(([title, text], index) => (
                <li key={title}>
                  <strong>
                    <span>{String(index + 1).padStart(2, '0')}</span>
                    {title}
                  </strong>
                  <p>{text}</p>
                </li>
              ))}
            </ol>
            <button
              type="button"
              className="process-next"
              aria-label="이용 방법으로 이동"
              onClick={() => onScroll('how')}
            >
              <Icon name="chevron" />
            </button>
          </div>
        </div>
      </section>
      {stats && (
        <div className="container home-stats" aria-label="모아 둔 공고 규모">
          <div>
            <strong>{stats.personal.toLocaleString('ko-KR')}</strong>
            <span>정부24 혜택</span>
          </div>
          <div>
            <strong>{stats.business.toLocaleString('ko-KR')}</strong>
            <span>기업마당 지원사업</span>
          </div>
          <div>
            <strong>매일</strong>
            <span>새 공고 자동 수집</span>
          </div>
        </div>
      )}
      <div className="intro-strip">
        <div className="container">
          <strong>모르면 놓치기 쉬운 기회, 이제 함께 확인해요.</strong>
          <span>
            <Icon name="person" />내 상황에 맞춰
          </span>
          <span>
            <Icon name="file" />
            조건과 근거를 함께
          </span>
          <span>
            <Icon name="calendar" />
            준비할 서류와 일정까지
          </span>
        </div>
      </div>
      <section className="container audience-section">
        <div className="audience-head">
          <h2>지금, 어떤 도움이 필요하세요?</h2>
          <p>가까운 상황을 고르면 상담을 시작할 수 있어요.</p>
        </div>
        <div className="audience-grid">
          <button
            type="button"
            className="audience-card"
            onClick={() => onSample('personal')}
          >
            <span className="audience-symbol">
              <Icon name="bag" />
            </span>
            <div>
              <h3>새로운 일을 준비하는 나</h3>
              <p>구직·교육·생활 지원을 찾아봐요.</p>
            </div>
          </button>
          <button
            type="button"
            className="audience-card"
            onClick={() => onSample('business')}
          >
            <span className="audience-symbol green">
              <Icon name="shop" />
            </span>
            <div>
              <h3>내 가게를 운영하는 사장님</h3>
              <p>업종과 운영 조건에 맞춰 살펴봐요.</p>
            </div>
          </button>
          <button
            type="button"
            className="audience-card"
            onClick={() => onCategory('주거·생활')}
          >
            <span className="audience-symbol blue">
              <Icon name="home" />
            </span>
            <div>
              <h3>일상의 부담을 덜고 싶은 나</h3>
              <p>주거와 생활에 필요한 지원을 확인해요.</p>
            </div>
          </button>
        </div>
      </section>
      <section className="container how-section" id="how">
        <div className="how-header">
          <p className="section-eyebrow">이용 방법</p>
          <h2 className="section-title">
            혜택을 찾는 순간부터 신청 준비까지,
            <br />
            차근차근 이어져요.
          </h2>
        </div>
        <div className="process">
          <div className="process-copy">
            <div className="process-tag">
              <span className="step-disc">1</span>혜택 둘러보기
            </div>
            <h3>
              지금 나에게 필요한
              <br />
              혜택부터 살펴봐요
            </h3>
            <p>
              개인 혜택과 사장님 지원을 한곳에서 찾아보세요. 분야와 마감일을
              비교하며 관심 있는 기회를 모을 수 있어요.
            </p>
            <ul className="check-list">
              <li>
                <Icon name="check" />
                개인·사업자 지원을 나누어 탐색
              </li>
              <li>
                <Icon name="check" />
                마감일과 추가 확인 조건 표시
              </li>
            </ul>
            <button
              type="button"
              className="text-link"
              onClick={() => onNavigate('explore')}
            >
              혜택 탐색하기
            </button>
          </div>
          <div className="browser-mock" aria-label="혜택 탐색 화면 예시">
            <div className="browser-top">
              <i className="browser-dot"></i>
              <i className="browser-dot"></i>
              <i className="browser-dot"></i>
              <span className="browser-address">{brand.name} / 혜택 탐색</span>
            </div>
            <div className="mini-nav">
              <b className="mini-brand">
                <Icon name="shield" />
                {brand.name}
              </b>
              <span className="selected">혜택 탐색</span>
              <span>AI 맞춤상담</span>
              <span>나의 혜택</span>
            </div>
            <div className="mini-content">
              <div className="mini-title">
                내 상황에 맞는 혜택<small>화면 예시</small>
              </div>
              <div className="mini-filters">
                <div className="mini-search">
                  <Icon name="search" />
                  어떤 도움이 필요하세요?
                </div>
                <span className="mini-filter">개인 혜택</span>
                <span className="mini-filter">마감순</span>
              </div>
              <div className="mini-cards">
                <div className="mini-card">
                  <div className="mini-poster">
                    <Icon name="bag" />
                  </div>
                  <div className="mini-card-text">
                    <span className="mini-badge">조건 확인</span>
                    <strong>청년 구직활동 지원</strong>
                    <span>취업·교육 · 예시 공고</span>
                  </div>
                </div>
                <div className="mini-card">
                  <div className="mini-poster blue">
                    <Icon name="home" />
                  </div>
                  <div className="mini-card-text">
                    <span className="mini-badge">조건 확인</span>
                    <strong>청년 주거비 지원</strong>
                    <span>주거·생활 · 예시 공고</span>
                  </div>
                </div>
                <div className="mini-card">
                  <div className="mini-poster green">
                    <Icon name="book" />
                  </div>
                  <div className="mini-card-text">
                    <strong>새로운 직무 배우기</strong>
                    <span>취업·교육 · 예시 공고</span>
                  </div>
                </div>
                <div className="mini-card">
                  <div className="mini-poster pink">
                    <Icon name="shop" />
                  </div>
                  <div className="mini-card-text">
                    <strong>우리 가게의 다음 기회</strong>
                    <span>사업자 지원 · 예시 공고</span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
        <div className="process reverse">
          <div className="process-copy">
            <div className="process-tag">
              <span className="step-disc">2</span>AI 맞춤상담
            </div>
            <h3>
              복잡한 검색 조건 대신,
              <br />
              나의 이야기를 들려주세요
            </h3>
            <p>
              어떤 항목을 골라야 할지 몰라도 괜찮아요. 내 상황에서 필요한 조건을
              정리하고, 모르는 부분만 더 물어봐요.
            </p>
            <ul className="check-list">
              <li>
                <Icon name="check" />
                대화에서 조건을 하나씩 정리
              </li>
              <li>
                <Icon name="check" />
                모르는 소득 조건은 ‘확인 필요’로
              </li>
            </ul>
            <button
              type="button"
              className="text-link"
              onClick={() => onNavigate('chat')}
            >
              상담 시작하기
            </button>
          </div>
          <div className="browser-mock" aria-label="조건 확인 대화 예시">
            <div className="browser-top">
              <i className="browser-dot"></i>
              <i className="browser-dot"></i>
              <i className="browser-dot"></i>
              <span className="browser-address">{brand.name} / AI 맞춤상담</span>
            </div>
            <div className="mini-nav">
              <b className="mini-brand">
                <Icon name="shield" />
                {brand.name}
              </b>
              <span>혜택 탐색</span>
              <span className="selected">AI 맞춤상담</span>
            </div>
            <div className="mini-chat">
              <div className="mini-chat-main">
                <div className="mini-bubble user">
                  29살이고, 요즘 일 구하는 중이에요.
                </div>
                <div className="mini-bubble">
                  <strong>함께 확인해 볼게요.</strong>어느 지역에 거주하시나요?
                  <br />
                  소득 구간은 모르면 넘어가도 괜찮아요.
                </div>
                <div className="mini-options">
                  <span>서울 관악구</span>
                  <span>소득은 잘 모르겠어요</span>
                </div>
                <div className="mini-composer">
                  현재 상황을 편하게 알려주세요.
                </div>
              </div>
              <aside className="mini-chat-side">
                <strong>확인한 내 조건</strong>
                <div className="mini-condition">
                  나이<b>29세</b>
                </div>
                <div className="mini-condition">
                  활동 상태<b>구직 중</b>
                </div>
                <div className="mini-condition">
                  거주지<b>서울 관악구</b>
                </div>
                <div className="mini-condition">
                  가구 소득<b className="unknown">확인 필요</b>
                </div>
              </aside>
            </div>
          </div>
        </div>
        <div className="process">
          <div className="process-copy">
            <div className="process-tag">
              <span className="step-disc">3</span>조건과 근거 확인
            </div>
            <h3>
              왜 맞는지, 무엇이 필요한지
              <br />
              한눈에 비교해요
            </h3>
            <p>
              공고의 조건과 내 정보를 하나씩 대조해요. 아직 확인하지 못한 내용은
              따로 표시하고, 원문을 확인할 곳도 함께 안내해요.
            </p>
            <ul className="check-list">
              <li>
                <Icon name="check" />
                일치·미충족·확인 필요 구분
              </li>
              <li>
                <Icon name="check" />
                기관과 자료 기준 시각 안내
              </li>
            </ul>
            <button
              type="button"
              className="text-link"
              onClick={() => onDetail('p1')}
            >
              조건 대조 예시 보기
            </button>
          </div>
          <div className="browser-mock" aria-label="혜택 자격 대조표 예시">
            <div className="browser-top">
              <i className="browser-dot"></i>
              <i className="browser-dot"></i>
              <i className="browser-dot"></i>
              <span className="browser-address">{brand.name} / 조건 확인</span>
            </div>
            <div className="mini-content" style={{ padding: '25px' }}>
              <div className="mini-title">
                청년 구직활동 지원<small>예시 공고</small>
              </div>
              <p
                style={{
                  fontSize: '14px',
                  color: '#7a8db3',
                  margin: '0 0 17px',
                }}
              >
                추가로 확인할 조건이 있어요.
              </p>
              <div className="mini-table">
                <div className="mini-table-row head">
                  <span>확인할 조건</span>
                  <span>내 정보</span>
                  <span>결과</span>
                </div>
                <div className="mini-table-row">
                  <span>연령 19~34세</span>
                  <span>29세</span>
                  <span className="match">일치</span>
                </div>
                <div className="mini-table-row">
                  <span>현재 활동 상태</span>
                  <span>구직 중</span>
                  <span className="match">일치</span>
                </div>
                <div className="mini-table-row">
                  <span>가구 소득</span>
                  <span>모름</span>
                  <span className="need">확인 필요</span>
                </div>
                <div className="mini-table-row">
                  <span>신청 기한</span>
                  <span>12월 18일</span>
                  <span>예시 일정</span>
                </div>
              </div>
              <p
                style={{
                  fontSize: '12px',
                  color: '#8394b5',
                  margin: '16px 0 0',
                }}
              >
                표시된 조건은 화면 예시이며 실제 자격 판정을 뜻하지 않습니다.
              </p>
            </div>
          </div>
        </div>
        <div className="process reverse">
          <div className="process-copy">
            <div className="process-tag">
              <span className="step-disc">4</span>서류와 일정 준비
            </div>
            <h3>
              찾아둔 혜택을
              <br />
              신청 준비로 이어가요
            </h3>
            <p>
              관심 있는 혜택을 저장하고, 마감이 가까운 순서로 준비해요. 필요한
              서류를 체크하며 다음에 할 일을 정리할 수 있어요.
            </p>
            <ul className="check-list">
              <li>
                <Icon name="check" />
                마감일에 맞춘 신청 준비 일정
              </li>
              <li>
                <Icon name="check" />
                혜택별 서류 체크리스트
              </li>
            </ul>
            <button
              type="button"
              className="text-link"
              onClick={() => onNavigate('plan')}
            >
              나의 신청 준비 보기
            </button>
          </div>
          <div className="browser-mock" aria-label="신청 준비 일정 예시">
            <div className="browser-top">
              <i className="browser-dot"></i>
              <i className="browser-dot"></i>
              <i className="browser-dot"></i>
              <span className="browser-address">
                {brand.name} / 나의 신청 준비
              </span>
            </div>
            <div className="mini-content" style={{ padding: '25px' }}>
              <div className="mini-title">
                하나씩 준비해 볼까요?<small>12월 · 예시</small>
              </div>
              <div className="mini-schedule">
                <div className="mini-schedule-row">
                  <div className="mini-date">
                    18<small>DEC</small>
                  </div>
                  <div>
                    <strong>청년 구직활동 지원</strong>
                    <p>구직활동계획서 · 소득 확인 자료</p>
                  </div>
                  <span className="mini-check">
                    <Icon name="check" />
                  </span>
                </div>
                <div className="mini-schedule-row">
                  <div className="mini-date">
                    24<small>DEC</small>
                  </div>
                  <div>
                    <strong>청년 주거비 안심 지원</strong>
                    <p>임대차계약서 · 가구 구성 자료</p>
                  </div>
                  <span className="mini-check"></span>
                </div>
                <div className="mini-schedule-row">
                  <div className="mini-date">
                    28<small>DEC</small>
                  </div>
                  <div>
                    <strong>새로운 직무 배우기</strong>
                    <p>교육 신청서 · 활동 상태 확인</p>
                  </div>
                  <span className="mini-check"></span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>
      <section className="reliability">
        <div className="container">
          <div className="reliability-head">
            <div>
              <p className="section-eyebrow">더 안심할 수 있도록</p>
              <h2 className="section-title small">
                놓치기 쉬운 확인도
                <br />
                함께 챙겨드려요.
              </h2>
            </div>
            <p>
              찾는 것에서 끝나지 않도록, 공고의 조건과 자료의 상태까지 구분해
              안내해요.
            </p>
          </div>
          <div className="feature-grid">
            <article className="feature">
              <div className="feature-icon">
                <Icon name="person" />
              </div>
              <h3>필요한 조건만 물어봐요</h3>
              <p>
                내 상황과 공고에 필요한 정보를 대조해, 부족한 조건부터 확인해요.
              </p>
              <div className="feature-example">
                <strong>상담 예시</strong>“가구 소득은 아직 잘 모르겠어요.”
              </div>
            </article>
            <article className="feature">
              <div className="feature-icon">
                <Icon name="file" />
              </div>
              <h3>확인한 만큼만 안내해요</h3>
              <p>
                조건이 맞는 이유와 더 확인할 부분을 함께 보여줘요. 자료에 없는
                내용은 확정하지 않아요.
              </p>
              <div className="feature-example">
                <strong>조건 표시</strong>일치 · 미충족 · 확인 필요
              </div>
            </article>
            <article className="feature">
              <div className="feature-icon">
                <Icon name="clock" />
              </div>
              <h3>자료의 기준일도 보여줘요</h3>
              <p>
                갱신이 지연되면 이전 자료의 기준 시각을 알려드리고, 신청 전
                재확인을 안내해요.
              </p>
              <div className="feature-example">
                <strong>상태 표시</strong>이전 자료 · 원문 재확인 필요
              </div>
            </article>
          </div>
        </div>
      </section>
      <section className="container recommended" id="recommended">
        <div className="section-heading">
          <div>
            <p className="section-eyebrow">미리 만나보는 혜택</p>
            <h2 className="section-title small">이런 기회를 함께 찾아요.</h2>
          </div>
          <button
            type="button"
            className="text-link"
            onClick={() => onNavigate('explore')}
          >
            전체 둘러보기
          </button>
        </div>
        <div className="benefit-grid home-benefits" id="homeCards">
          {children}
        </div>
        <p className="section-footnote">
          {benefitSource === 'api'
            ? '정부24·기업마당에서 수집한 실제 공고예요. 지원 내용과 신청 기한은 공고 원문에서 확인해 주세요.'
            : isDemoMode
              ? '화면 구성을 위한 예시 공고입니다. 실제 혜택, 지원 금액 또는 모집 일정이 아닙니다.'
              : benefitsLoading
                ? '실제 공고를 불러오는 동안 예시 공고를 보여드려요. 표시된 지원 내용과 일정은 예시입니다.'
                : '실제 공고를 불러오지 못해 예시 공고를 보여드려요. 표시된 지원 내용과 일정은 예시입니다.'}
        </p>
      </section>
      <section className="container faq-section" id="faq">
        <div className="faq-layout">
          <div>
            <p className="section-eyebrow">궁금한 점이 있으신가요?</p>
            <h2 className="section-title small">
              시작하기 전에
              <br />
              확인해 보세요.
            </h2>
          </div>
          <div className="faq-list">
            <details>
              <summary>줍줍은 무슨 뜻이에요?</summary>
              <p>
                원래 &lsquo;줍줍&rsquo;은 땅에 떨어진 것을 하나씩 주워 담는다는 말이에요.
                줍줍 AI는 정부24와 기업마당에 흩어진 지원 1만여 개 중 내가 받을 수
                있는 것을 찾아 줍고, 마감 전에 알려 드려서 신청까지 놓치지 않게
                챙겨 줍는다는 의미로 지었어요.
              </p>
            </details>
            <details>
              <summary>어떤 정보를 준비하면 되나요?</summary>
              <p>
                개인 혜택은 나이·거주지·현재 활동 상태를, 사업자 지원은 사업장
                소재지·업종·영업 기간을 먼저 확인해요. 소득, 매출 등 모르는
                항목은 ‘확인 필요’로 두고 진행할 수 있어요.
              </p>
            </details>
            <details>
              <summary>조건이 일치하면 지원을 받을 수 있나요?</summary>
              <p>
                {isDemoMode
                  ? '화면의 조건 일치는 입력 정보와 예시 규칙을 대조한 결과예요. 실제 지원 대상 선정이나 지급을 뜻하지 않아요.'
                  : '화면의 조건 일치는 입력한 정보와 수집한 공고의 지원 요건을 비교한 결과예요. 최종 지원 대상 선정과 지급은 해당 기관이 결정해요.'}
                {' '}신청 전 공고 원문과 기관의 세부 요건을 확인해 주세요.
              </p>
            </details>
            <details>
              <summary>여기서 바로 신청할 수 있나요?</summary>
              <p>
                {isDemoMode
                  ? '데모 모드는 예시 데이터로 이용 흐름을 체험하는 화면이에요. 저장과 서류 체크는 브라우저에서 동작하며, 실제 기관 조회나 신청 접수는 이루어지지 않아요.'
                  : '줍줍에서는 혜택을 찾고 필요한 서류와 일정을 준비할 수 있어요. 실제 신청은 공고 원문에서 신청 방법을 확인한 뒤 각 기관의 안내에 따라 진행해 주세요.'}
              </p>
            </details>
            <details>
              <summary>저장한 혜택은 어디에서 볼 수 있나요?</summary>
              <p>
                {isDemoMode
                  ? '‘저장한 혜택’과 ‘신청 준비 일정’에서 볼 수 있어요. 예시 항목과 체크 상태는 이 브라우저에만 저장되며 다른 기기와 공유되지 않아요.'
                  : '로그인한 계정의 ‘저장한 혜택’과 ‘신청 준비 일정’에서 볼 수 있어요. 저장한 혜택·일정·서류 체크 상태는 계정에 보관되어, 같은 계정으로 로그인하면 다른 기기에서도 이어서 확인할 수 있어요.'}
              </p>
            </details>
          </div>
        </div>
      </section>
      <section className="bottom-cta">
        <div className="container">
          <div>
            <h2>
              지금의 나에게 필요한 기회,
              <br />
              함께 찾아볼까요?
            </h2>
            <p>어디서부터 시작할지 몰라도 괜찮아요.</p>
          </div>
          <button
            type="button"
            className="btn"
            onClick={() => onNavigate('chat')}
          >
            AI 맞춤상담 시작하기
          </button>
        </div>
      </section>
    </div>
  )
}

// 로그인한 사용자에게 줍줍이 먼저 알려 주는 '오늘의 줍줍' 카드 (로그인 후 첫 화면 맨 위)
export function BriefingCard({
  dateText,
  chips,
  loading,
  firstVisit,
  fresh,
  deadlines,
  tip,
  onDetail,
  onViewNew,
  onPlan,
  onTip,
}) {
  const nothing = !loading && !fresh.length && !deadlines.length && !tip
  return (
    <section className="container briefing" aria-label="오늘의 줍줍">
      <div className="briefing-card">
        <div className="briefing-head">
          <h2>오늘의 줍줍</h2>
          <span>
            {dateText}
            {chips.length > 0 && ' · ' + chips.join(' · ')}
          </span>
        </div>
        <p className="briefing-sub">
          {loading
            ? '줍줍이 내 조건으로 새 공고를 살펴보고 있어요…'
            : firstVisit
              ? '내 조건으로 지금 받을 수 있는 지원을 모아 봤어요.'
              : '지난 방문 이후 줍줍이 대신 살펴봤어요.'}
        </p>
        <div className="briefing-list">
          {fresh.length > 0 && (
            <div className="briefing-item">
              <div className="briefing-row">
                <Icon name="spark" />
                <strong>
                  {firstVisit ? '내 조건에 맞는 지원' : '내 조건에 새로 맞는 지원'}{' '}
                  {fresh.length}건
                </strong>
                <span className="briefing-pill accent">
                  {firstVisit ? '지금 맞음' : '새로 맞음'}
                </span>
              </div>
              <p>
                {fresh.slice(0, 3).map((item, index) => (
                  <span key={item.id}>
                    {index > 0 && ' · '}
                    <button type="button" onClick={() => onDetail(item.id)}>
                      {item.name}
                    </button>
                  </span>
                ))}
                {fresh.length > 3 && ` 외 ${fresh.length - 3}건`}
              </p>
            </div>
          )}
          {deadlines.map((deadline) => (
            <div className="briefing-item urgent" key={deadline.id}>
              <div className="briefing-row">
                <Icon name="clock" />
                <button type="button" onClick={() => onDetail(deadline.id)}>
                  <strong>
                    {deadline.name} {deadline.days === 0 ? '오늘 마감' : '마감 D-' + deadline.days}
                  </strong>
                </button>
                <span className="briefing-pill danger">마감 임박</span>
              </div>
              <p>
                {deadline.total
                  ? deadline.left
                    ? `필수 서류 ${deadline.total}개 중 ${deadline.left}개 남았어요`
                    : '필수 서류를 다 챙겼어요. 바로 신청해 보세요'
                  : '서류는 공고 원문에서 확인해 주세요'}
              </p>
            </div>
          ))}
          {tip && (
            <div className="briefing-item">
              <div className="briefing-row">
                <Icon name="person" />
                <button type="button" onClick={onTip}>
                  <strong>{tip.title}</strong>
                </button>
              </div>
              <p>{tip.text}</p>
            </div>
          )}
          {nothing && (
            <p className="briefing-empty">
              오늘은 새로 알릴 소식이 없어요. 새 공고가 내 조건에 맞으면 여기서 먼저 알려
              드릴게요.
            </p>
          )}
        </div>
        <div className="briefing-actions">
          {fresh.length > 0 && (
            <button type="button" className="btn" onClick={onViewNew}>
              {firstVisit ? '추천 지원 보기' : `새 지원 ${fresh.length}건 보기`}
            </button>
          )}
          <button type="button" className="btn outline" onClick={onPlan}>
            <Icon name="calendar" />
            신청 준비 일정
          </button>
        </div>
      </div>
    </section>
  )
}
