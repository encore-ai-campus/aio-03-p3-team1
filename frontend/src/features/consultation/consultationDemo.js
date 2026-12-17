export const consultationSamples = {
  personal: {
    icon: 'bag',
    label: '29살 관악구 구직자예요. 받을 혜택이 있나요?',
    question: '29살 관악구 구직자예요. 받을 수 있는 혜택이 있나요?',
    introduction:
      '새로운 시작에 도움이 될 혜택을 함께 살펴볼게요.\n필요한 조건을 아래에 정리했어요. 소득 구간이 낯설면 “아직 잘 모르겠어요”로 두셔도 괜찮아요.',
    stages: ['조건 정리', '개인 혜택 조회', '조건 대조', '신청 준비'],
    candidateIds: ['p1', 'p2', 'p3'],
  },
  business: {
    icon: 'shop',
    label: '음식점을 6년째 운영해요. 지원사업이 있나요?',
    question: '서울 마포구에서 음식점을 6년째 운영해요. 지원사업이 있나요?',
    introduction:
      '사장님 지원과 개인 혜택을 함께 확인하는 흐름으로 살펴볼게요.\n사업장과 영업 기간을 확인하고, 공고에 필요한 매출·근로자 조건을 더 알려주세요.',
    stages: ['조건 정리', '개인·사장님 동시 조회', '조건 대조', '신청 준비'],
    candidateIds: ['b1', 'b2', 'b3', 'p4'],
  },
  kiosk: {
    icon: 'file',
    label: '가게에 키오스크를 들이고 싶은데 지원되나요?',
    question:
      '서울에서 음식점을 운영하고 있어요. 키오스크를 들이려는데 지원되나요?',
    introduction:
      '지원 기기와 신청 전에 준비할 내용을 함께 살펴볼게요.\n이 시안에는 실제 근거 문서가 연결되어 있지 않으므로 지원 여부를 확정하지 않아요.',
    stages: ['조건 정리', '자료 탐색', '근거 확인'],
    candidateIds: ['b1'],
  },
}

const emptyPersonalProfile = {
  age: '',
  region: '',
  job: 'unknown',
  income: 'unknown',
  household: 'unknown',
  housing: 'unknown',
}

const locationPattern =
  /(서울|부산|대구|대전|인천|광주|울산|세종|경기|강원|제주)(?:[가-힣\s]{0,10}?(?:구|시|군))?/

export function detectConsultationIntent(text) {
  if (/키오스크|테이블오더|디지털\s*기기/.test(text)) return 'kiosk'
  if (/식당|음식점|사장님|사업자|가게|사업장/.test(text)) return 'business'
  if (/구직|취업|취준|\d+\s*(살|세)|월세|주거/.test(text)) return 'personal'
  return null
}

export function getStartingProfile(
  intent,
  text,
  currentProfile,
  initialProfile,
) {
  if (!text) {
    return intent === 'personal'
      ? { ...initialProfile }
      : { ...initialProfile, ...emptyPersonalProfile }
  }

  const location = text.match(locationPattern)?.[0] ?? ''
  if (intent === 'personal') {
    return {
      ...currentProfile,
      ...emptyPersonalProfile,
      age: text.match(/(\d{1,3})\s*(?:살|세)/)?.[1] ?? '',
      region: location || (/관악구/.test(text) ? '서울 관악구' : ''),
      job: /구직|일\s*구하|취업\s*준비|취준/.test(text) ? 'seeking' : 'unknown',
      household: /혼자|1인\s*가구/.test(text) ? 'one' : 'unknown',
    }
  }

  return {
    ...currentProfile,
    ...emptyPersonalProfile,
    bizRegion: location,
    industry: /식당|음식점|외식/.test(text) ? 'food' : 'unknown',
    years: text.match(/(\d{1,2})\s*년/)?.[1] ?? '',
    revenue: 'unknown',
    workers: 'unknown',
  }
}

export function getFollowUp(intent, text) {
  if (!intent) {
    return {
      message:
        '이 화면은 대표 상담 흐름을 체험하는 시안이에요.\n구직 중인 개인, 음식점 사장님, 키오스크 도입 중 가까운 상황을 골라 주세요.',
    }
  }

  const business = intent !== 'personal'
  if (business && /매출|매상/.test(text)) {
    return {
      updates: { revenue: 'unknown' },
      message:
        '연 매출은 “확인 필요”로 남겨둘게요.\n대화에 적은 금액만으로 연 매출 구간을 계산하지 않아요. 공고에서 요구하는 매출 기간과 증빙을 확인한 뒤 아래 조건을 보완해 주세요.',
    }
  }
  if (business && /근로자|직원|종업원/.test(text)) {
    return {
      updates: { workers: '' },
      message:
        '상시근로자 수는 아직 입력하지 않은 상태로 바꿨어요.\n공고마다 산정 기준이 다를 수 있으니 정확한 인원을 확인한 뒤 아래 조건을 보완해 주세요.',
    }
  }
  if (/소득|만원|만 원|모르/.test(text)) {
    if (!business || /소득/.test(text)) {
      return {
        updates: { income: 'unknown' },
        message:
          '월소득 금액만으로 공고의 소득 구간을 확정할 수 없어요.\n가구 규모와 공고별 인정 기준을 확인해야 하므로 “확인 필요”로 남겨둘게요.',
      }
    }
    return {
      updates: {},
      message:
        '어떤 조건을 뜻하는지 확실하지 않아 기존 입력은 그대로 두었어요.\n아래에서 연 매출·근로자 수 등 필요한 항목을 확인하거나, 잘 모르는 항목은 “확인 필요” 또는 빈칸으로 남겨 주세요.',
    }
  }
  if (/서류|일정|준비/.test(text)) {
    return {
      message:
        '혜택 상세 화면에서 필요한 서류를 확인하고, 달력 버튼으로 신청 준비 일정에 담을 수 있어요.\n아래 후보 이름을 눌러 상세 내용을 살펴보세요.',
    }
  }
  return {
    message:
      '알려주셔서 감사해요. 이 시안은 대표 조건 입력과 예시 규칙 대조를 체험할 수 있어요.\n아래 조건을 보완해 다시 살펴보거나 새로운 예시 상담을 시작해 주세요.',
  }
}

export function getReviewMessage(intent, profile) {
  if (intent === 'kiosk') {
    return '실제 근거 문서는 찾지 못했어요.\n아래는 화면 구성을 위한 예시 공고이며, 지원 가능 여부의 근거가 되지는 않아요. 기관 원문에서 지원 품목과 신청 순서를 확인해 주세요.'
  }
  if (intent === 'personal' && profile.income === 'unknown') {
    return '소득 구간이 필요한 후보는 “확인 필요”로 남겨두었어요.\n확인한 기본 조건과 서류를 먼저 살펴보고, 나중에 정보를 보완할 수 있어요.'
  }
  return '입력한 조건으로 예시 후보를 대조했어요.\n일치하는 조건과 추가 확인이 필요한 내용을 구분해 드릴게요.'
}
