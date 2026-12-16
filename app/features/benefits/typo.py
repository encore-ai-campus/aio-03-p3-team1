"""검색 결과가 0건일 때만 쓰는 검색어 바로잡기: 띄어쓰기와 한 글자 안의 자음·모음 오타."""

# 공고 제목과 상담 주제에 자주 나오는 낱말. 여기에 있는 말로만 바꾼다.
WORDS = frozenset("""
월세 전세 주거 주택 임대 이사비 보증금 대출 이자 장학금 학자금 등록금 입학금 교육비 교통비 생활비 생계비 의료비 치료비
검사비 시술비 수강료 수수료 난방비 전기요금 수도요금 통신비 문화비 여행 출산 임신 육아 보육 양육 돌봄 난임 산모 신생아
임산부 어린이집 유치원 아동 청소년 청년 중장년 노인 어르신 여성 학생 대학생 신혼부부 한부모 다자녀 다문화 장애인 저소득
기초생활 기초연금 국민연금 건강보험 예방접종 건강검진 구직 취업 일자리 면접 직업훈련 실업급여 구직급여 창업 폐업 소상공인
자영업 중소기업 사업자 수출 판로 마케팅 컨설팅 특허 인증 융자 특례보증 정책자금 키오스크 스마트공장 농업 농기계 귀농 귀촌
어업 축산 전기차 태양광 에너지 바우처 쿠폰 지역화폐 상품권 긴급복지 보훈 국가유공자 참전유공자 북한이탈주민 자립준비
평생교육 체육시설 공영주차장 보청기 틀니 보조기기
""".split())
LEADS, VOWELS = 19, 21


def _jamo(word: str) -> list[int]:
    """한글 한 글자를 자음·모음·받침 세 칸으로 나눈다."""
    parts = []
    for letter in word:
        code = ord(letter) - 0xAC00
        if not 0 <= code < LEADS * VOWELS * 28:
            return []
        parts += [code // (VOWELS * 28), 100 + code // 28 % VOWELS, 200 + code % 28]
    return parts


def closest_word(word: str) -> str | None:
    """자음이나 모음 한 개(네 글자 이상은 두 개)만 다른 낱말. 후보가 여럿이면 고르지 않는다."""
    parts = _jamo(word)
    if len(word) < 2 or not parts:
        return None
    limit = 2 if len(word) >= 4 else 1
    distances = sorted(
        (sum(left != right for left, right in zip(parts, _jamo(choice))), choice)
        for choice in WORDS if len(choice) == len(word)
    )
    if not distances or distances[0][0] > limit or (len(distances) > 1 and distances[1][0] == distances[0][0]):
        return None
    return distances[0][1]


def alternative_queries(query: str) -> list[str]:
    tokens = query.split()
    joined = "".join(tokens)
    choices = []
    if len(tokens) > 1 and joined in WORDS:
        choices.append(joined)
    fixed = [token if token in WORDS else closest_word(token) or token for token in tokens]
    choices.append(" ".join(fixed))
    if len(tokens) > 1 and all(len(token) == 1 for token in tokens):
        choices.append(closest_word(joined) or joined)
    return [choice for choice in dict.fromkeys(choices) if choice != query.strip()]
