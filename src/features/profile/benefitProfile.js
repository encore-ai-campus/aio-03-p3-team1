// 내 프로필: 정부24 지원조건 코드(JA…)와 기업마당 대상 구분에 맞춘 기본 정보.
// 코드를 그대로 저장해 두면 서버 연결 후 notice.conditions와 바로 대조할 수 있다.
// 인증 서버 연결 전에는 이 브라우저에만 저장한다.

import { incomeBands } from '../../shared/backend.js'

const storageKey = 'benefit-guardian-my-profile-v1'

export const sidoList = [
  '서울', '부산', '대구', '인천', '광주', '대전', '울산', '세종', '경기',
  '강원', '충북', '충남', '전북', '전남', '경북', '경남', '제주',
]

// 시·도별 시·군·구 (일반구가 있는 시는 시 단위까지만)
export const sigunguBySido = {
  서울: '강남구 강동구 강북구 강서구 관악구 광진구 구로구 금천구 노원구 도봉구 동대문구 동작구 마포구 서대문구 서초구 성동구 성북구 송파구 양천구 영등포구 용산구 은평구 종로구 중구 중랑구'.split(' ').filter(Boolean),
  부산: '강서구 금정구 기장군 남구 동구 동래구 부산진구 북구 사상구 사하구 서구 수영구 연제구 영도구 중구 해운대구'.split(' ').filter(Boolean),
  대구: '군위군 남구 달서구 달성군 동구 북구 서구 수성구 중구'.split(' ').filter(Boolean),
  인천: '강화군 검단구 계양구 남동구 미추홀구 부평구 서구 연수구 영종구 옹진군 제물포구'.split(' ').filter(Boolean),
  광주: '광산구 남구 동구 북구 서구'.split(' ').filter(Boolean),
  대전: '대덕구 동구 서구 유성구 중구'.split(' ').filter(Boolean),
  울산: '남구 동구 북구 울주군 중구'.split(' ').filter(Boolean),
  세종: ''.split(' ').filter(Boolean),
  경기: '가평군 고양시 과천시 광명시 광주시 구리시 군포시 김포시 남양주시 동두천시 부천시 성남시 수원시 시흥시 안산시 안성시 안양시 양주시 양평군 여주시 연천군 오산시 용인시 의왕시 의정부시 이천시 파주시 평택시 포천시 하남시 화성시'.split(' ').filter(Boolean),
  강원: '강릉시 고성군 동해시 삼척시 속초시 양구군 양양군 영월군 원주시 인제군 정선군 철원군 춘천시 태백시 평창군 홍천군 화천군 횡성군'.split(' ').filter(Boolean),
  충북: '괴산군 단양군 보은군 영동군 옥천군 음성군 제천시 증평군 진천군 청주시 충주시'.split(' ').filter(Boolean),
  충남: '계룡시 공주시 금산군 논산시 당진시 보령시 부여군 서산시 서천군 아산시 예산군 천안시 청양군 태안군 홍성군'.split(' ').filter(Boolean),
  전북: '고창군 군산시 김제시 남원시 무주군 부안군 순창군 완주군 익산시 임실군 장수군 전주시 정읍시 진안군'.split(' ').filter(Boolean),
  전남: '강진군 고흥군 곡성군 광양시 구례군 나주시 담양군 목포시 무안군 보성군 순천시 신안군 여수시 영광군 영암군 완도군 장성군 장흥군 진도군 함평군 해남군 화순군'.split(' ').filter(Boolean),
  경북: '경산시 경주시 고령군 구미시 김천시 문경시 봉화군 상주시 성주군 안동시 영덕군 영양군 영주시 영천시 예천군 울릉군 울진군 의성군 청도군 청송군 칠곡군 포항시'.split(' ').filter(Boolean),
  경남: '거제시 거창군 고성군 김해시 남해군 밀양시 사천시 산청군 양산시 의령군 진주시 창녕군 창원시 통영시 하동군 함안군 함양군 합천군'.split(' ').filter(Boolean),
  제주: '서귀포시 제주시'.split(' ').filter(Boolean),
}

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
    ['low', '50% 이하 (상담에서 확인)'],
    ['mid', '51~100% (세부 구간 미확인)'],
    ['high', '100% 초과 (세부 구간 미확인)'],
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
    income: incomeBands[profile.income] ?? (['low', 'mid', 'high'].includes(profile.income) ? profile.income : 'unknown'),
    incomeCode: incomeBands[profile.income] ? profile.income : '',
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

// ── 상담에서 바뀐 조건을 내 프로필 칸으로 되돌려 넣기 ──────────
// 챗봇이 대화에서 뽑은 조건(판정 형식)을 내 프로필 선택값(코드)으로 바꾼다.
// 상담에서 실제로 바뀐 항목만 반영하고, 사용자가 고른 나머지 칸은 그대로 둔다.
const longSido = {
  충청북도: '충북', 충청남도: '충남', 전라북도: '전북', 전북특별자치도: '전북',
  전라남도: '전남', 경상북도: '경북', 경상남도: '경남',
}

export function splitRegion(region = '') {
  const [first = '', ...rest] = String(region).trim().split(/\s+/)
  const sido =
    longSido[first] ?? sidoList.find((name) => first.startsWith(name)) ?? ''
  return { sido, sigungu: sido ? rest.join(' ') : '' }
}

function bucket(value, steps) {
  const number = Number(value)
  if (value === '' || Number.isNaN(number)) return ''
  return String(steps.filter((step) => number >= step).pop() ?? steps[0])
}

const known = (value) => value !== '' && value !== 'unknown' && value != null

export function fromJudgeProfile(previous, next, my) {
  const changed = (key) => known(next[key]) && next[key] !== previous[key]
  const result = { ...my }
  const without = (list, codes) => list.filter((code) => !codes.includes(code))
  const withCode = (list, code) => (list.includes(code) ? list : [...list, code])

  if (changed('age')) result.age = String(next.age)
  if (changed('region')) {
    const { sido, sigungu } = splitRegion(next.region)
    if (sido) Object.assign(result, { sido, sigungu })
    else if (my.sigungu !== next.region && /^[가-힣]+[시군구]$/.test(next.region)) {
      Object.assign(result, { sido: '', sigungu: next.region })
    }
  }
  if (changed('job')) {
    const jobCode = { seeking: 'JA0327', working: 'JA0326' }[next.job]
    if (jobCode)
      result.status = withCode(without(result.status, ['JA0327', 'JA0326']), jobCode)
    else if (next.job === 'student' && !result.status.some((c) => studentCodes.includes(c)))
      result.status = withCode(result.status, 'JA0320')
  }
  // 넓은 소득 구간만 확인했으면 세부 코드를 만들어 내지 않는다.
  if (Object.hasOwn(next, 'incomeCode') && next.incomeCode == null) {
    result.income = ['low', 'mid', 'high'].includes(next.income) ? next.income : ''
  } else if (known(next.incomeCode) && incomeBands[next.incomeCode] === next.income) {
    result.income = next.incomeCode
  } else if (changed('income') && incomeBands[result.income] !== next.income) {
    result.income = ['low', 'mid', 'high'].includes(next.income) ? next.income : result.income
  }
  if (changed('household')) {
    result.household =
      next.household === 'one'
        ? withCode(without(result.household, familyCodes), 'JA0404')
        : without(result.household, ['JA0404'])
  }
  if (changed('housing')) {
    result.household =
      next.housing === 'rent'
        ? withCode(result.household, 'JA0412')
        : without(result.household, ['JA0412'])
  }

  // 사업 조건이 대화에 나오면 사업자 정보도 켠다.
  const bizKeys = ['bizRegion', 'industry', 'years', 'revenue', 'workers']
  if (bizKeys.some(changed)) {
    result.isBusiness = true
    if (changed('bizRegion')) {
      const { sido } = splitRegion(next.bizRegion)
      if (sido) result.bizSido = sido
    }
    if (changed('industry'))
      result.industry = next.industry === 'food' ? 'JA1201' : 'JA1299'
    if (changed('years')) result.bizYears = bucket(next.years, [0, 1, 3, 7])
    if (changed('revenue')) result.revenue = next.revenue
    if (changed('workers')) result.workers = bucket(next.workers, [0, 1, 5, 50])
  }
  return result
}
