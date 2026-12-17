import re

from app.features.consultations.schemas import ChatChoice


GOALS = [
    ChatChoice(label="등록금·장학금", message="등록금과 장학금 지원을 찾아줘"),
    ChatChoice(label="월세·주거", message="월세와 주거 지원을 찾아줘"),
    ChatChoice(label="생활비", message="생활비 지원을 찾아줘"),
    ChatChoice(label="취업 준비", message="취업 준비 지원을 찾아줘"),
    ChatChoice(label="전체적으로 추천", message="전체적으로 추천해줘"),
]
BUSINESS_GOALS = [
    ChatChoice(label="창업 자금", message="창업 자금 지원을 찾아줘"),
    ChatChoice(label="경영·운영 자금", message="경영 자금 지원을 찾아줘"),
    ChatChoice(label="장비·디지털", message="디지털 장비 지원을 찾아줘"),
    ChatChoice(label="전체적으로 추천", message="전체적으로 추천해줘"),
]
TOPIC_WORDS = {
    "장학": ("장학", "등록금", "학자금"),
    "주거": ("월세", "전세", "주거"),
    "생활비": ("생활비", "생계비"),
    "구직": ("취업 준비", "취업준비", "면접", "구직활동", "직업훈련"),
}
GREETING = re.compile(r"(?:안녕(?:하세요|하십니까|히계세요)?|하이|헬로우?|반가워요?|반갑습니다)+[.!?~ㅎㅋ]*")
# "아무거나 보여줘"처럼 무엇이든 보여 달라는 말. 도움 분야를 다시 묻지 않는다.
ANYTHING = re.compile(
    r"(?:그냥|아무거나|뭐든지?|다|전부|모두|전체|바로|일단|알아서)(?:다|전부)?"
    r"(?:보여|찾아|추천해?|검색해?|알려)?(?:줘요?|주세요|줄래요?)?[.!?~]*"
)
ROLE_TOPICS = {"대학생", "학생", "직장인", "구직자", "저는", "나는", "난"}


def chosen_topic(message: str) -> str | None:
    message = message.rsplit("말고", 1)[-1]
    return next((topic for topic, words in TOPIC_WORDS.items() if any(word in message for word in words)), None)


def introduction_only(message: str) -> bool:
    request = re.search(r"혜택|지원|추천|찾아|검색|알려|궁금|필요|받을|어떻게|얼마|도와", message)
    return request is None and chosen_topic(message) is None


def choices(*pairs: tuple[str, str]) -> list[ChatChoice]:
    return [ChatChoice(label=label, message=value) for label, value in pairs]


REQUIREMENT_QUESTIONS = {
    "education_status": ("검색된 공고에 재학생 요건이 있어요. 현재 학적 상태를 알려주시겠어요?",
                         choices(("재학 중", "재학 중이에요"), ("휴학 중", "휴학 중이에요"), ("졸업", "졸업했어요"))),
    "construction_worker_household": ("검색된 장학금 중 건설근로자 본인·자녀 대상 공고가 있어요. 본인 또는 부모님이 해당하시나요?",
                                  choices(("해당해요", "본인 또는 부모님이 건설근로자예요"), ("해당하지 않아요", "해당하지 않아요"))),
    "income_code": ("검색된 공고에 소득 요건이 있어요. 가구의 기준 중위소득 구간을 아시나요? 모르면 건너뛸 수 있어요.",
                    choices(("50% 이하", "중위소득 50% 이하"), ("51~75%", "중위소득 51~75%"),
                            ("76~100%", "중위소득 76~100%"), ("101~200%", "중위소득 101~200%"),
                            ("200% 초과", "중위소득 200% 초과"))),
    "household_type": ("검색된 공고에 가구 요건이 있어요. 현재 혼자 살고 계신가요?",
                       choices(("1인 가구", "1인 가구예요"), ("가족과 거주", "가족과 살아요"))),
    "housing_status": ("검색된 공고에 주거 요건이 있어요. 주거 상태를 알려주시겠어요?",
                       choices(("무주택 임차", "무주택으로 임차 중이에요"), ("주택 소유", "주택을 소유하고 있어요"))),
}
REQUIREMENT_ANSWERS = {
    "education_status": {"enrolled": r"(?:현재)?재학중(?:이에요|입니다)?|재학생(?:이에요)?",
                         "leave": r"휴학중(?:이에요|입니다)?", "graduated": r"졸업(?:했어요|했습니다|생이에요)"},
    "construction_worker_household": {"no": r"해당하지않아요|아니에요|아니요",
                                  "yes": r"(?:본인또는)?부모님이건설근로자예요|해당해요|네"},
    "income_code": {"JA0201": r"(?:중위소득)?50%이하", "JA0202": r"(?:중위소득)?51[~～]75%",
                    "JA0203": r"(?:중위소득)?76[~～]100%", "JA0204": r"(?:중위소득)?101[~～]200%",
                    "JA0205": r"(?:중위소득)?200%초과"},
    "household_type": {"one": r"1인가구(?:예요|에요)?|혼자살아요", "family": r"가족과살아요|가족과거주"},
    "housing_status": {"rent": r"무주택으로임차중이에요|무주택임차", "own": r"주택을소유하고있어요|주택소유"},
}


def requirement_answer(field: str, message: str) -> str | None:
    text = "".join(message.split()).strip(".!?")
    text = re.sub(r"^(?:저는|현재|지금)", "", text)
    return next((value for value, pattern in REQUIREMENT_ANSWERS[field].items() if re.fullmatch(pattern, text)), None)
