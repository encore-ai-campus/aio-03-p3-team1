// 기존 기능 컴포넌트는 navigate('explore')처럼 화면 이름으로 이동을 요청한다.
// 화면 이름과 URL의 대응을 이 파일 한곳에서 관리해 기존 컴포넌트를 수정하지 않는다.
export const paths = {
  home: '/',
  login: '/login',
  app: '/app',
  recommend: '/app',
  profile: '/app/profile',
  explore: '/app/explore',
  chat: '/app/chat',
  saved: '/app/saved',
  plan: '/app/plan',
  admin: '/admin',
}

export const adminPaths = {
  overview: '/admin',
  runs: '/admin/runs',
  system: '/admin/system',
  deployments: '/admin/deployments',
}
