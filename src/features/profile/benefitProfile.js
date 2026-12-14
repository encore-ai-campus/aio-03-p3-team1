// 내 프로필: 정부24 지원조건 코드(JA…)와 기업마당 대상 구분에 맞춘 기본 정보.
// 코드를 그대로 저장해 두면 서버 연결 후 notice.conditions와 바로 대조할 수 있다.
// 인증 서버 연결 전에는 이 브라우저에만 저장한다.

const storageKey = 'benefit-guardian-my-profile-v1'

export const sidoList = [
  '서울', '부산', '대구', '인천', '광주', '대전', '울산', '세종', '경기',
  '강원', '충북', '충남', '전북', '전남', '경북', '경남', '제주',
]

export const profileOptions = {
  gender: [
    ['JA0102', '여성'],
    ['JA0101', '남성'],
    ['private', '선택 안 함'],
  ],
  income: [
    ['JA0201', '중위소득 50% 이하'],
    ['JA0202', '51~75%'],
    ['JA0203', '76~100%'],
    ['JA0204', '101~200%'],
    ['JA0205', '200% 초과'],
    ['unknown', '잘 모르겠어요'],
  ],
  status: [
    ['JA0327', '구직 중'],
    ['JA0326', '직장인'],
    ['JA0320', '대학(원)생'],
    ['JA0319', '고등학생'],
    ['JA0318', '중학생'],
    ['JA0317', '초등학생'],
    ['JA0313', '농업인'],
    ['JA0314', '어업인'],
    ['JA0315', '축산업인'],
    ['JA0316', '임업인'],
  ],
  household: [
    ['JA0404', '1인 가구'],
    ['JA0411', '다자녀 가구'],
    ['JA0403', '한부모 · 조손 가정'],
    ['JA0401', '다문화 가족'],
    ['JA0402', '북한이탈주민'],
    ['JA0412', '무주택 세대'],
    ['JA0413', '최근 전입'],
    ['JA0414', '확대 가족'],
  ],
  special: [
    ['JA0301', '예비부모 · 난임'],
    ['JA0302', '임산부'],
    ['JA0303', '출산 · 입양'],
    ['JA0328', '장애인'],
    ['JA0329', '국가보훈대상자'],
    ['JA0330', '질병 · 질환'],
  ],
  bizType: [
    ['small', '소상공인'],
    ['sme', '중소기업'],
    ['startup', '창업 · 벤처'],
    ['social', '사회적기업'],
    ['village', '마을기업'],
  ],
  bizStage: [
    ['JA1101', '예비창업'],
    ['JA1102', '영업 중'],
    ['JA1103', '폐업 예정 · 경영 위기'],
  ],
  industry: [
    ['JA1201', '음식점업'],
    ['JA1202', '제조업'],
    ['JA2203', '정보통신업'],
    ['JA2202', '농업 · 임업 · 어업'],
    ['JA1299', '기타 업종'],
  ],
  bizYears: [
    ['0', '1년 미만'],
    ['1', '1~3년'],
    ['3', '3~7년'],
    ['7', '7년 이상'],
  ],
  revenue: [
    ['under', '3억 원 미만'],
    ['over', '3억 원 이상'],
    ['unknown', '잘 모르겠어요'],
  ],
  workers: [
    ['0', '없음'],
    ['1', '1~4명'],
    ['5', '5~49명'],
    ['50', '50명 이상'],
  ],
}

export const emptyMyProfile = {
  age: '',
  gender: '',
  sido: '',
  sigungu: '',
  income: '',
  status: [],
  household: [],
  special: [],
  isBusiness: false,
  bizType: '',
  bizSido: '',
  bizStage: '',
  industry: '',
  bizYears: '',
  revenue: '',
  workers: '',
}

// 시연용 기본값: 29살 관악구 구직자 (기존 예시 상담과 같은 사람)
export const demoMyProfile = {
  ...emptyMyProfile,
  age: '29',
  sido: '서울',
  sigungu: '관악구',
  income: 'unknown',
  status: ['JA0327'],
  household: ['JA0404'],
}

export function readMyProfile(storage, demo = true) {
  const fallback = demo ? demoMyProfile : emptyMyProfile
  try {
    const saved = JSON.parse(storage?.getItem(storageKey) ?? 'null')
    return saved ? { ...emptyMyProfile, ...saved } : fallback
  } catch {
    return fallback
  }
}

export function writeMyProfile(storage, profile) {
  try {
    storage?.setItem(storageKey, JSON.stringify(profile))
  } catch {
    // 저장소를 쓸 수 없으면 이번 방문 동안만 유지한다.
  }
}

// 추천 정확도에 영향을 주는 칸이 얼마나 채워졌는지
export function completeness(profile) {
  const personal = [
    profile.age,
    profile.sido,
    profile.income,
    profile.status.length,
    profile.household.length,
  ]
  const business = profile.isBusiness
    ? [profile.bizType, profile.bizSido, profile.bizStage, profile.industry]
    : []
  const fields = [...personal, ...business]
  return {
    filled: fields.filter(Boolean).length,
    total: fields.length,
  }
}

function label(group, code) {
  return profileOptions[group].find(([value]) => value === code)?.[1]
}

export function profileChips(profile) {
  const chips = []
  if (profile.age) chips.push(profile.age + '세')
  if (profile.sido) chips.push([profile.sido, profile.sigungu].join(' ').trim())
  profile.status.forEach((code) => chips.push(label('status', code)))
  profile.household.forEach((code) => chips.push(label('household', code)))
  if (profile.income && profile.income !== 'unknown')
    chips.push(label('income', profile.income))
  if (profile.isBusiness) {
    if (profile.bizType) chips.push(label('bizType', profile.bizType))
    if (profile.industry) chips.push(label('industry', profile.industry))
  }
  return chips.filter(Boolean)
}

// 시연 데이터의 판정 함수(judge)가 쓰는 형식으로 바꾼다.
// 서버 연결 후에는 코드를 그대로 보내고 서버가 판정한다.
const incomeBand = {
  JA0201: 'low',
  JA0202: 'mid',
  JA0203: 'mid',
  JA0204: 'high',
  JA0205: 'high',
}
const studentCodes = ['JA0317', 'JA0318', 'JA0319', 'JA0320']
const familyCodes = ['JA0411', 'JA0403', 'JA0414']

export function toJudgeProfile(profile) {
  const has = (code) => profile.status.includes(code)
  const job = has('JA0327')
    ? 'seeking'
    : has('JA0326')
      ? 'working'
      : studentCodes.some(has)
        ? 'student'
        : 'unknown'
  const household = profile.household.includes('JA0404')
    ? 'one'
    : familyCodes.some((code) => profile.household.includes(code))
      ? 'family'
      : 'unknown'
  const biz = profile.isBusiness
  return {
    age: profile.age,
    region: [profile.sido, profile.sigungu].join(' ').trim(),
    job,
    income: incomeBand[profile.income] ?? 'unknown',
    household,
    housing: profile.household.includes('JA0412') ? 'rent' : 'unknown',
    bizRegion: biz ? profile.bizSido : '',
    industry: !biz
      ? 'unknown'
      : profile.industry === 'JA1201'
        ? 'food'
        : profile.industry
          ? 'other'
          : 'unknown',
    years: biz ? profile.bizYears : '',
    revenue: biz && profile.revenue ? profile.revenue : 'unknown',
    workers: biz && profile.workers ? profile.workers : 'unknown',
  }
}
