import re

from app.core.regions import MUNICIPALITY_PATTERN, spaced_location
from app.features.consultations.schemas import (
    BusinessConditions,
    ConditionDraft,
    ConfirmedConditions,
    ConsultationScope as Scope,
    PersonalConditions,
)


BUSINESS_TERMS = ("가게", "사업자", "사업장", "음식점", "소상공인", "중소기업", "키오스크", "매출", "영업", "근로자", "창업", "업종")
TOPICS = ("키오스크", "구직", "장학", "육아", "출산", "주거", "창업", "수출", "디지털", "보조기기")
AGE = re.compile(r"(?<!\d)(\d{1,3})\s*(?:살|세)")
AGE_STATEMENT = re.compile(AGE.pattern + r"(?:이에요|예요|입니다|이야|인데|이고요?|이라서|이지만)?")
BIRTH_YEAR_STATEMENT = re.compile(r"(?<!\d)\d{4}\s*년생(?:이에요|예요|입니다|이야|인데|이고요?|이라서|이지만)?")
GENERIC_BENEFIT_REQUEST = re.compile(r"혜택\s*(?:알려주세요|알려줘)")
NUMBER_QUALIFIER = re.compile(r"\s*(?:이상|이하|미만|초과|정도|쯤|가량)")
ACTIVITY_EXPRESSIONS = {
    "seeking": r"구직자|구직\s*중|취업\s*준비\s*중|취준생",
    "working": r"재직자|재직\s*중|직장인",
    "student": r"대학원생|(?:대|초등|중|고등)?학생|재학\s*중",
}
ACTIVITY_ENDING = r"(?:이에요|예요|입니다|이야|인데|이고|이지만)(?=$|[\s,.!?])|(?=$|[,.!?])"
WORKPLACE_STATEMENT = re.compile(
    r"(?:회사|직장)에\s*(?:다녀(?:요)?|다닙니다|다니고\s*있(?:어요|습니다)?)(?=$|[\s,.!?])"
)
WORD_PARTICLE = re.compile(r"(?:이나|에게서|에게|에서는|에서|으로|까지|부터|[을를은는이가와과에로도만])$")
COMMON_WORDS = set(BUSINESS_TERMS) | {
    "저는", "제가", "저희", "요즘", "최근", "지원", "지원금", "사업", "공고", "정책", "혜택",
    "대상", "조건", "문의", "안내", "관련", "정보", "필요", "살고", "거주", "있는데", "없는데",
    "있나요", "받을", "어떤", "무슨", "뭐가", "알려주세요", "찾아주세요", "운영", "신청",
    "나는", "저희는", "에서", "살아요", "살고있어요", "거주해요", "거주합니다",
}
REGION = re.compile(
    rf"(?<![가-힣])(?:{MUNICIPALITY_PATTERN}|광주)(?:\s*[가-힣]{{1,10}}[시군구](?:\s+[가-힣]{{1,10}}[시군구])?)?"
    r"|(?<![가-힣])(?:[가-힣]{2,8}[시군구]|[동서남북중]구)"
    r"(?=$|\s|[,.?!]|에서|에\s|입니다|예요)"
)


def consultation_scope(question: str) -> Scope:
    ownership_terms = ("사업자", "사업장", "소상공인", "키오스크", "매출", "영업", "창업", "사장", "점주")
    if any(term in question for term in ownership_terms) or (
        "운영" in question and any(term in question for term in ("카페", "매장", "점포"))
    ):
        return "both"
    if draft_activity_status(question) == "working" and ("재직" in question or WORKPLACE_STATEMENT.search(question)):
        return "personal"
    if any(term in question for term in BUSINESS_TERMS):
        return "both"
    return "personal"


def search_topic(question: str) -> str | None:
    keywords = AGE_STATEMENT.sub(" ", REGION.sub(" ", question))
    keywords = GENERIC_BENEFIT_REQUEST.sub(" ", BIRTH_YEAR_STATEMENT.sub(" ", keywords))
    recognized = next((topic for topic in TOPICS if topic in keywords), None)
    if recognized:
        return recognized
    for word in re.findall(r"[가-힣A-Za-z]{2,}", keywords):
        if word in COMMON_WORDS or any(word.startswith(prefix) for prefix in ("운영", "있나", "없나", "있어", "없어")):
            continue
        term = WORD_PARTICLE.sub("", word)
        if 2 <= len(term) <= 60 and term not in COMMON_WORDS:
            return term
    return None


def draft_locations(question: str, scope: Scope) -> tuple[str | None, str | None]:
    locations = list(REGION.finditer(question))
    if not locations:
        return None, None
    if scope == "personal":
        return (spaced_location(locations[0][0]) if len(locations) == 1 else None), None

    residence, business = None, None
    for index, location in enumerate(locations):
        next_start = locations[index + 1].start() if index + 1 < len(locations) else len(question)
        context = question[location.end():next_start]
        if any(word in context for word in ("거주", "살고")):
            residence = spaced_location(location[0]) if residence is None else residence
        elif any(word in context for word in ("운영", "사업장", "가게", "점포", "영업")):
            business = spaced_location(location[0]) if business is None else business
    return residence, business


def missing_fields(conditions: ConfirmedConditions | None, scope: Scope) -> list[str]:
    conditions = conditions or ConfirmedConditions()
    groups = []
    if scope != "business":
        groups.append(("personal", conditions.personal, ("residence", "age_years", "income_band")))
    if scope != "personal":
        groups.append(("business", conditions.business, ("location", "industry", "operating_years", "employee_count")))
    return [
        f"{group}.{field}"
        for group, values, fields in groups
        for field in fields
        if getattr(values, field, None) in (None, "", "unknown")
    ]


def draft_activity_status(question: str) -> str | None:
    statuses = {
        status
        for status, expression in ACTIVITY_EXPRESSIONS.items()
        if re.search(rf"(?<![가-힣])(?:{expression})(?:{ACTIVITY_ENDING})", question)
    }
    if WORKPLACE_STATEMENT.search(question):
        statuses.add("working")
    if len(statuses) > 1:
        return "unknown"
    return next(iter(statuses), None)


def prepare_conditions(question: str, confirmed: ConfirmedConditions | None = None) -> ConditionDraft:
    confirmed = confirmed or ConfirmedConditions()
    scope = consultation_scope(question)
    personal = (confirmed.personal or PersonalConditions()).model_dump(exclude_none=True)
    business = (confirmed.business or BusinessConditions()).model_dump(exclude_none=True)
    age = AGE.search(question)
    if age and int(age[1]) <= 130 and not NUMBER_QUALIFIER.match(question, age.end()):
        personal["age_years"] = int(age[1])
    activity_status = draft_activity_status(question)
    if activity_status is not None:
        personal["employment_status"] = activity_status

    residence, location = draft_locations(question, scope)
    if residence:
        personal["residence"] = residence
    if location:
        business["location"] = location

    if scope == "both":
        years = re.search(r"(?<!\d)(\d{1,3})\s*년(?:\s*째|\s*동안|\s*운영|\s*영업)", question)
        if years:
            business["operating_years"] = int(years[1])
        workers = re.search(r"(?:상시\s*)?(?:근로자|직원)\s*(?:수\s*)?(?:는|가|은|이)?\s*(\d{1,9})\s*명", question)
        if workers and not NUMBER_QUALIFIER.match(question, workers.end()):
            business["employee_count"] = int(workers[1])
        if "음식점" in question:
            business["industry"] = "food"
        elif "소매업" in question:
            business["industry"] = "retail"
        band = re.search(r"연\s*매출\s*(?:은|이)?\s*3\s*억\s*(?:원\s*)?(미만|이상)", question)
        if band:
            business["annual_revenue_band"] = "under" if band[1] == "미만" else "over"

    suggested = ConfirmedConditions(personal=personal or None, business=business or None)
    return condition_draft(scope, suggested, search_topic(question))


def condition_draft(
    scope: Scope, suggested: ConfirmedConditions, topic: str | None,
) -> ConditionDraft:
    missing = missing_fields(suggested, scope)
    message = (
        "정리한 조건을 확인하고, 아는 항목을 추가로 알려주세요."
        if missing else "정리한 조건이 맞는지 확인해 주세요."
    )
    return ConditionDraft(
        scope=scope, suggested_conditions=suggested, search_topic=topic, missing_fields=missing, message=message,
    )
