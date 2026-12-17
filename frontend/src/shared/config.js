// 백엔드 주소가 설정되지 않으면 데모 모드로 동작한다.
// 데모 모드에서는 모든 데이터가 예시이며, 화면에 데모임을 표시한다.
export const apiBaseUrl = (import.meta.env.VITE_API_BASE_URL ?? '').trim()
export const isDemoMode = apiBaseUrl === ''
