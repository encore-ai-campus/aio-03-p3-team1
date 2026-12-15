import re
from typing import Literal

from app.features.consultations.conditions import TOPICS
from app.features.consultations.schemas import Candidate, SourceResult
from app.features.consultations.workflow import VERDICT_LABELS, source_warnings


Detail = Literal["deadline", "documents", "application", "income", "eligibility", "link", "summary"]
DETAIL_TERMS: dict[Detail, tuple[str, ...]] = {
    "deadline": ("언제", "마감", "기한", "기간"),
    "documents": ("서류", "준비물", "구비", "제출할", "첨부"),
    "application": ("어떻게", "신청방법", "신청절차", "어디서신청"),
    "income": ("소득",),
    "link": ("링크", "주소", "원문"),
    "eligibility": ("조건", "자격", "대상", "신청가능", "신청할수", "받을수"),
    "summary": ("얼마", "금액", "지원내용", "무슨내용", "어떤내용"),
}
ORDINAL_NAMES = ("첫", "두", "세", "네", "다섯", "여섯", "일곱", "여덟", "아홉", "열", "열한", "열두")
ORDINAL = re.compile(r"(\d{1,4})(?:번째|번)|(" + "|".join(ORDINAL_NAMES) + r")(?:번째|째|(?=공고))")
REFERENCE = re.compile(r"그중|이중|이공고|그공고|이혜택|그혜택|그거|이거|방금|아까|각각")
NEW_SEARCH = re.compile(r"찾아|검색|추천|다른공고|다른혜택")
COUNT_PREFIX = re.compile(
    r"혹시|근데|그러면|그럼|지금|방금|왜|추천해준|추천한|추천|보여준|찾아준|검색된|검색|"
    r"(?:혜택|공고|결과|전체|이것|이거|그거)(?:가|이|는|은)?|이게|그게|전부해서|총"
)
RESULT_COUNT = re.compile(
    r"(?:(?:\d+|한|두|세|네|다섯|여섯|몇)(?:개|건)(?:가|이|나)?"
    r"(?:밖에|밖엔|뿐|만|전부)?(?:없는|있는|보여준|나온|인)?(?:거|건)?"
    r"|(?:더|또)(?:는)?(?:없는|있는)?(?:거|건)?|전부|다|끝|뿐)"
    r"(?:없어|없나|없나요|있어|있나|있나요|보여줘|이야|인가요|인가|야|이니|예요|에요|이죠|이냐|맞아|죠|요)?"
)


def asks_result_count(text: str) -> bool:
    # Keep questions about document counts, eligibility and new topics on their own routes.
    rest = text.strip("?!.~")
    while prefix := COUNT_PREFIX.match(rest):
        rest = rest[prefix.end():]
    return bool(RESULT_COUNT.fullmatch(rest)) and not detail_requested(rest)


def search_count_answer(sources: list[SourceResult] | None, shown: int) -> str:
    if not sources:
        return f"지난 상담에서 보여드린 공고는 {shown}건이에요. 그때의 전체 검색 건수는 기록에 없어요."
    available = [source for source in sources if source.search_status != "unavailable"]
    if not available:
        return "지난 검색에서는 출처를 조회할 수 없어 전체 공고 수를 확인하지 못했어요."
    total = sum(source.candidate_count for source in available)
    scope = "지난번에 조회할 수 있었던 출처에서" if len(available) < len(sources) else "지난 검색에서"
    if total > shown:
        message = f"{scope} 검색 조건에 맞는 공고는 총 {total}건이었고, 그중 {shown}건을 먼저 보여드렸어요."
    elif total:
        message = f"{scope} 검색 조건에 맞는 공고는 총 {total}건이었고, 모두 보여드렸어요."
    else:
        message = f"{scope} 검색 조건에 맞는 공고는 0건이었어요."
    return " ".join([message, *source_warnings(sources)])


def detail_requested(text: str) -> Detail | None:
    return next((kind for kind, terms in DETAIL_TERMS.items() if any(term in text for term in terms)), None)


def ordinal_index(text: str) -> int | None:
    match = ORDINAL.search(text)
    if match is None:
        return None
    return int(match[1]) - 1 if match[1] else ORDINAL_NAMES.index(match[2])


def title_indices(text: str, candidates: list[Candidate]) -> list[int]:
    return [index for index, item in enumerate(candidates) if "".join(item.title.split()) in text]


def is_follow_up(text: str, candidates: list[Candidate], pending: Detail | None, topic: str | None) -> bool:
    if ORDINAL.search(text) or REFERENCE.search(text) or title_indices(text, candidates):
        return True
    if NEW_SEARCH.search(text) or not candidates or any(term in text and term != topic for term in TOPICS):
        return False
    # A standalone detail question can omit its subject in Korean.
    return bool(detail_requested(text) or (pending and text.isdecimal()))


def describe(item: Candidate, detail: Detail) -> str:
    if detail == "deadline":
        if item.application_deadline:
            answer = f"신청 마감일은 {item.application_deadline.isoformat()}예요."
        else:
            answer = item.application_period or "조회한 자료에 마감일이 없어요."
    elif detail == "documents":
        answer = (
            "조회한 자료에 있는 서류예요: " + ", ".join(item.documents) + ". 상황에 따라 다를 수 있으니 원문에서 확인해 주세요."
            if item.documents else "조회한 자료에 서류 정보가 없어요. 공고 원문에서 확인해 주세요."
        )
    elif detail == "application":
        answer = item.apply_method or "조회한 자료에 신청 방법이 없어요."
    elif detail == "income":
        checks = [check for check in item.checks if check.field == "income_band"]
        answer = ("소득 요건이 있어요. " + checks[0].reason) if checks else "조회한 자료로는 소득 요건 유무를 확인하기 어려워요."
    elif detail == "eligibility":
        answer = " ".join(filter(None, [item.target, VERDICT_LABELS[item.verdict], *(c.reason for c in item.checks)]))
    elif detail == "link":
        answer = "공고 원문을 확인해 주세요."
    else:
        answer = item.summary or item.target or "자세한 내용은 공고 원문에서 확인해 주세요."
    return f"지난 조회 기준으로 ‘{item.title}’ 공고를 확인했어요. {answer}\n\n[공고 원문 보기]({item.source_url})"


def answer_reference(
    text: str, candidates: list[Candidate], selected: int | None, pending: Detail | None, last_detail: Detail | None,
) -> tuple[str, int | None, Detail | None]:
    if not candidates:
        return "직전 검색에서 보여드린 공고가 없어요. 다른 분야나 지역으로 찾아볼까요?", None, None
    index = ordinal_index(text)
    detail = detail_requested(text) or pending or last_detail or "summary"
    if index is None and pending and text.isdecimal() and len(text) <= 4:
        index = int(text) - 1
    titles = title_indices(text, candidates)
    if index is None and len(titles) == 1:
        index = titles[0]
    if index is None and (re.search(r"그중|이중|각각|전부|모두", text) or len(titles) > 1):
        items = [candidates[i] for i in titles] if titles else candidates
        return "\n\n".join(describe(item, detail) for item in items), None, None
    if index is None:
        index = selected if selected is not None else (0 if len(candidates) == 1 else None)
    if index is None or not 0 <= index < len(candidates):
        choices = ", ".join(f"{i}번 {item.title}" for i, item in enumerate(candidates, 1))
        return f"어느 공고를 말씀하시나요? 번호나 제목을 알려주세요.\n{choices}", None, detail
    return describe(candidates[index], detail), index, None
