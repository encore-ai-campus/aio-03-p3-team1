import Icon from './Icon.jsx'

// 데이터 요청 상태를 화면에 표시하는 공통 컴포넌트.
// status: 'loading' | 'error' | 'empty' | 'disconnected' | 'ready'
//  - disconnected: 백엔드 API가 연결되지 않음. 예시 값으로 대신 채우지 않는다.
//  - error: 요청 실패. onRetry가 있으면 다시 시도 버튼을 보여 준다.
//  - ready: children을 그대로 보여 준다.
const presets = {
  loading: { title: '불러오는 중이에요', icon: 'clock' },
  error: { title: '정보를 불러오지 못했어요', icon: 'info' },
  empty: { title: '표시할 항목이 없어요', icon: 'file' },
  disconnected: { title: 'API 미연결', icon: 'shield' },
}

export default function RequestState({
  status,
  title,
  message,
  onRetry,
  retrying = false,
  children,
}) {
  if (status === 'ready') return children ?? null

  const preset = presets[status] ?? presets.error
  const isLoading = status === 'loading'

  return (
    <div
      className={'request-state ' + status}
      role={status === 'error' ? 'alert' : 'status'}
      aria-busy={isLoading || undefined}
    >
      {isLoading ? (
        <span className="request-spinner" aria-hidden="true" />
      ) : (
        <span className="request-icon">
          <Icon name={preset.icon} />
        </span>
      )}
      <strong>{title ?? preset.title}</strong>
      {message && <p>{message}</p>}
      {status === 'error' && onRetry && (
        <button
          type="button"
          className="btn outline small"
          onClick={onRetry}
          disabled={retrying}
        >
          <Icon name="refresh" />
          {retrying ? '다시 시도하는 중…' : '다시 시도'}
        </button>
      )}
    </div>
  )
}
