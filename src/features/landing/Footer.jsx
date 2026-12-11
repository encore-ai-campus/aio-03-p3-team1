export default function Footer({ onNavigate, onScroll, onInfo }) {
  return (
    <footer className="footer">
      <div className="container">
        <div className="footer-grid">
          <div className="footer-intro">
            <div className="footer-brand">
              혜택지킴이{' '}
              <span
                style={{
                  color: 'var(--coral)',
                  fontSize: '14px',
                  marginLeft: '4px',
                }}
              >
                AI
              </span>
            </div>
            <p>
              나에게 필요한 기회를 찾고,
              <br />
              다음 시작을 준비하는 더 쉬운 방법.
            </p>
          </div>
          <div>
            <h3>서비스</h3>
            <ul>
              <li>
                <button type="button" onClick={() => onNavigate('explore')}>
                  혜택 탐색
                </button>
              </li>
              <li>
                <button type="button" onClick={() => onNavigate('chat')}>
                  AI 맞춤상담
                </button>
              </li>
              <li>
                <button type="button" onClick={() => onNavigate('saved')}>
                  저장한 혜택
                </button>
              </li>
              <li>
                <button type="button" onClick={() => onNavigate('plan')}>
                  신청 준비 일정
                </button>
              </li>
            </ul>
          </div>
          <div>
            <h3>이용 안내</h3>
            <ul>
              <li>
                <button type="button" onClick={() => onScroll('how')}>
                  이용 방법
                </button>
              </li>
              <li>
                <button type="button" onClick={() => onInfo('demo')}>
                  데모 이용 안내
                </button>
              </li>
              <li>
                <button type="button" onClick={() => onInfo('data')}>
                  데이터와 출처
                </button>
              </li>
              <li>
                <button type="button" onClick={() => onInfo('storage')}>
                  저장 정보 안내
                </button>
              </li>
            </ul>
          </div>
          <div>
            <h3>참고 기관</h3>
            <ul>
              <li>
                <a
                  href="https://www.gov.kr/"
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  정부24 기관 홈
                </a>
              </li>
              <li>
                <a
                  href="https://www.bizinfo.go.kr/"
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  기업마당 기관 홈
                </a>
              </li>
              <li>
                <a
                  href="https://benefit-guardian-demo-1210-3a8e.spectacularsquirrel33.chatgpt.site/"
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  다른 시안 보기
                </a>
              </li>
            </ul>
          </div>
        </div>
        <div className="footer-bottom">
          <span>혜택지킴이 AI · 서비스형 인터페이스 시안</span>
          <span>2026.12.10 · 화면 시연 · 예시 데이터</span>
        </div>
        <p className="prototype-notice">
          본 화면은 실제 지원사업 안내 서비스가 아닌 디자인·기능 검토용
          프로토타입입니다. 모든 지원 금액·조건·일정은 예시입니다.
        </p>
      </div>
    </footer>
  )
}
