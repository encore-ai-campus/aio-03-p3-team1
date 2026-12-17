"""Personalized recommendations: filter and rank notices by the user's saved conditions.

Notices carry no structured eligibility criteria, so recommendations only use what a notice
does record (region, target, deadline, title and summary). Age and income stay out of scope.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field

from app.core.regions import NATIONWIDE, eligible_notice_regions, normalized_location
from app.features.benefits.matching import condition_location
from app.features.consultations.schemas import ConditionCheck, ConfirmedConditions, Source
from app.features.benefits.queries import consultation_search_terms


# gov24 사용자구분 values that a person or household can apply for.
PERSONAL_TARGETS = ("개인", "가구")

# Condition values (as saved by the frontend profile) → words that suggest a relevant notice.
KEYWORDS = {
    "gov24": {
        "employment_status": {
            "seeking": ("구직", "취업", "일자리", "면접", "직업훈련", "직업 훈련"),
            "student": ("학생", "장학", "학자금"),
            "working": ("근로자", "재직", "직장인"),
        },
        "housing_status": {"rent": ("월세", "전세", "임차", "주거")},
        "household_type": {"one": ("1인 가구", "1인가구")},
    },
    "bizinfo": {
        "industry": {
            "food": ("음식", "외식", "식품"),
            "retail": ("소매", "유통", "판로"),
        },
    },
}


@dataclass
class Recommendation:
    """How to personalize one source's query. Empty lists mean that filter is not applied."""

    source: Source
    location: str | None = None
    allowed_regions: list[str] | None = None
    local_regions: list[str] = field(default_factory=list)
    province_regions: list[str] = field(default_factory=list)
    personal_target: bool = False
    keywords: list[str] = field(default_factory=list)
    age: int | None = None


def _profile_values(source: Source, conditions: ConfirmedConditions) -> dict:
    profile = conditions.personal if source == "gov24" else conditions.business
    return profile.model_dump(exclude_none=True) if profile else {}


def keywords_for(source: Source, conditions: ConfirmedConditions) -> list[str]:
    values = _profile_values(source, conditions)
    words: list[str] = []
    for field_name, options in KEYWORDS[source].items():
        value = values.get(field_name)
        if isinstance(value, str):
            words.extend(word for word in options.get(value, ()) if word not in words)
    return words


def plan_recommendation(
    source: Source, conditions: ConfirmedConditions, regions: Iterable[str | None],
) -> Recommendation:
    plan = Recommendation(source=source, personal_target=source == "gov24", keywords=keywords_for(source, conditions))
    if source == "gov24" and conditions.personal and conditions.personal.age_years is not None:
        plan.age = conditions.personal.age_years
    location = (condition_location(source, conditions) or "").strip()
    if not location:
        return plan
    allowed = eligible_notice_regions(location, regions)
    plan.location = location
    plan.allowed_regions = allowed
    for label in allowed:
        if " ".join(label.split()) in NATIONWIDE:
            continue
        area = normalized_location(label)
        (plan.local_regions if area and len(area) > 1 else plan.province_regions).append(label)
    return plan


def merge_recommendation_checks(
    plan: Recommendation, row: dict, notice_checks: list[ConditionCheck],
) -> list[ConditionCheck]:
    """Put the region and target checks first, then the notice's own condition checks."""
    # The plan checks a region only when both the user's and the notice's are known.
    replaced = {"residence", "location", "target"} if plan.location and row.get("region") else {"target"}
    own = [check for check in notice_checks if check.field not in replaced]
    return recommendation_checks(plan, row, include_review=False) + own


def recommendation_checks(plan: Recommendation, row: dict, *, include_review: bool = True) -> list[ConditionCheck]:
    """Report only what was actually checked; the notice's own criteria still need review."""
    checks = []
    region = row.get("region")
    if plan.location and region:
        field_name = "residence" if plan.source == "gov24" else "location"
        if " ".join(region.split()) in NATIONWIDE:
            reason = "전국 대상 공고예요."
        else:
            reason = f"{region} 공고예요."
        checks.append(ConditionCheck(field=field_name, status="match", reason=reason))
    if plan.personal_target:
        checks.append(ConditionCheck(field="target", status="match", reason="개인·가구 대상 공고예요."))
    if include_review:
        checks.append(ConditionCheck(field="original", status="needs_review", reason="공고 원문의 세부 조건을 확인해 주세요."))
    return checks


def relevance_score(plan: Recommendation, row: dict, query: str | None) -> int:
    words = consultation_search_terms(query) if query else plan.keywords
    title = (row.get("title") or "").casefold()
    category = (row.get("category") or "").casefold()
    summary = (row.get("summary") or "").casefold()
    return sum(
        6 * (word.casefold() in title) + 3 * (word.casefold() in category) + (word.casefold() in summary)
        for word in words
    )


def recommendation_reasons(plan: Recommendation, row: dict, query: str | None, checks: list[ConditionCheck]) -> list[str]:
    words = consultation_search_terms(query) if query else plan.keywords
    title = row.get("title") or ""
    summary = row.get("summary") or ""
    matched = [word for word in words if word.casefold() in (title + " " + summary + " " + (row.get("category") or "")).casefold()]
    reasons = []
    if matched:
        reasons.append("공고 제목·내용에 " + "·".join(matched[:3]) + " 관련 내용이 있어요.")
    reasons.extend(check.reason for check in checks if check.status == "match" and check.field != "target")
    return list(dict.fromkeys(reasons))[:3]
