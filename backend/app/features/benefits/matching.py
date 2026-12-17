from collections.abc import Mapping
import re

from app.core.regions import NATIONWIDE, eligible_notice_regions, normalized_location
from app.features.consultations.schemas import ConditionCheck, ConfirmedConditions, Source, Verdict


FIELDS = {
    "gov24": {"age_years", "residence", "income_band", "employment_status", "household_type", "housing_status",
              "education_status", "construction_worker_household", "income_code"},
    "bizinfo": {"location", "industry", "operating_years", "employee_count", "annual_revenue_krw", "annual_revenue_band"},
}
NUMBER_FIELDS = {"age_years", "operating_years", "employee_count", "annual_revenue_krw"}
LOCATION_FIELDS = {"residence", "location"}


def _normalized_text(value: str) -> str:
    return " ".join(value.split()).casefold()


def condition_location(source: Source, conditions: ConfirmedConditions | None) -> str | None:
    if conditions is None:
        return None
    if source == "gov24" and conditions.personal:
        return conditions.personal.residence
    elif source == "bizinfo" and conditions.business:
        return conditions.business.location
    return None


def location_rank_token(source: Source, conditions: ConfirmedConditions | None) -> str | None:
    location = condition_location(source, conditions)
    parts = normalized_location(location) if location else None
    return parts[-1] if parts else None


def _compare_locations(actual: str, expected: list[str]) -> bool | None:
    location = normalized_location(actual)
    if location is None:
        return None
    uncertain = False
    for choice in expected:
        required = normalized_location(choice)
        if required is None:
            uncertain = True
        elif location[:len(required)] == required:
            return True
        elif required[:len(location)] == location:
            uncertain = True
    return None if uncertain else False


def _compare_number(actual: int, criterion: object) -> bool | None:
    if type(criterion) is int and criterion >= 0:
        return actual == criterion
    if isinstance(criterion, list) and criterion and all(type(item) is int and item >= 0 for item in criterion):
        return actual in criterion
    if not isinstance(criterion, dict) or not criterion or set(criterion) - {"min", "max"}:
        return None
    if not all(type(bound) is int and bound >= 0 for bound in criterion.values()):
        return None
    lower = criterion.get("min", 0)
    upper = criterion.get("max")
    if upper is not None and lower > upper:
        return None
    return actual >= lower and (upper is None or actual <= upper)


def _compare_text(field: str, actual: str, criterion: object) -> bool | None:
    choices = criterion if isinstance(criterion, list) else [criterion]
    if not choices or not all(isinstance(choice, str) and choice.strip() for choice in choices):
        return None
    value = _normalized_text(actual)
    expected = [_normalized_text(choice) for choice in choices]
    if field in LOCATION_FIELDS:
        return _compare_locations(value, expected)
    return value in expected


def _check_condition(field: str, criterion: object, actual: str | int | None) -> ConditionCheck:
    if actual is None or (isinstance(actual, str) and _normalized_text(actual) in {"", "unknown", "확인 필요"}):
        return ConditionCheck(field=field, status="needs_review", reason="사용자 조건을 확인해 주세요.")
    matched = None
    if field in NUMBER_FIELDS and type(actual) is int:
        matched = _compare_number(actual, criterion)
    elif field not in NUMBER_FIELDS and isinstance(actual, str):
        matched = _compare_text(field, actual, criterion)
    if matched is None:
        return ConditionCheck(field=field, status="needs_review", reason="공고 원문의 세부 조건을 확인해 주세요.")
    if matched:
        return ConditionCheck(field=field, status="match", reason="입력한 값이 공고의 해당 조건을 충족합니다.")
    return ConditionCheck(field=field, status="not_match", reason="입력한 값이 공고의 해당 조건을 충족하지 않습니다.")


def assess_conditions(
    source: Source, criteria: Mapping[str, object] | list, conditions: ConfirmedConditions | None
) -> tuple[Verdict, list[ConditionCheck]]:
    if isinstance(criteria, list):
        # gov24 support-condition codes from notice.conditions
        checks = support_code_checks(criteria, conditions) if source == "gov24" else []
        if not checks:
            return "needs_review", [ConditionCheck(field="original", status="needs_review", reason=REVIEW)]
        return verdict_of(checks), checks
    profile = (conditions.personal if source == "gov24" else conditions.business) if conditions else None
    values = profile.model_dump() if profile else {}
    checks = []
    for field, criterion in criteria.items():
        if field in FIELDS[source]:
            checks.append(_check_condition(field, criterion, values.get(field)))
        else:
            checks.append(ConditionCheck(field=field, status="needs_review", reason="공고 원문의 세부 조건을 확인해 주세요."))
    if not checks:
        checks.append(ConditionCheck(field="original", status="needs_review", reason="공고 원문의 세부 조건을 확인해 주세요."))
    if any(check.status == "not_match" for check in checks):
        return "not_match", checks
    if any(check.status == "needs_review" for check in checks):
        return "needs_review", checks
    return "match", checks


# ── 정부24 지원조건 코드 (notice.conditions) ─────────────────────────────────
# notice.conditions holds the support-condition codes flagged "Y" by the gov24 supportConditions API,
# plus the age range as "JA0110=<min>" / "JA0111=<max>". Only age can rule a notice out: the saved
# profile does not carry every personal or household trait, so other gaps stay needs_review.
AGE_MIN_CODE, AGE_MAX_CODE = "JA0110", "JA0111"
GENDER_CODES = {"JA0101", "JA0102"}
INCOME_CODES = {"JA0201", "JA0202", "JA0203", "JA0204", "JA0205"}
PERSONAL_CODES = {
    "JA0301", "JA0302", "JA0303", "JA0313", "JA0314", "JA0315", "JA0316", "JA0317", "JA0318",
    "JA0319", "JA0320", "JA0322", "JA0326", "JA0327", "JA0328", "JA0329", "JA0330",
}
HOUSEHOLD_CODES = {"JA0401", "JA0402", "JA0403", "JA0404", "JA0410", "JA0411", "JA0412", "JA0413", "JA0414"}
STATUS_CODES = {
    "seeking": ({"JA0327"}, "구직자"),
    "working": ({"JA0326"}, "근로자·직장인"),
    "student": ({"JA0317", "JA0318", "JA0319", "JA0320"}, "학생"),
}
REVIEW = "공고 원문의 세부 조건을 확인해 주세요."


def parse_support_codes(codes: object) -> tuple[set[str], dict[str, int]]:
    """Split stored codes into Y flags and numeric values (JA0110=18 → {"JA0110": 18})."""
    flags: set[str] = set()
    values: dict[str, int] = {}
    if not isinstance(codes, list):
        return flags, values
    for code in codes:
        if not isinstance(code, str):
            continue
        name, separator, value = code.partition("=")
        if not separator:
            flags.add(name)
        elif value.isdigit():
            values[name] = int(value)
    return flags, values


def _known(value: object) -> bool:
    return value is not None and not (isinstance(value, str) and _normalized_text(value) in {"", "unknown", "확인 필요"})


def support_code_checks(codes: object, conditions: ConfirmedConditions | None) -> list[ConditionCheck]:
    flags, values = parse_support_codes(codes)
    profile = conditions.personal.model_dump() if conditions and conditions.personal else {}
    checks: list[ConditionCheck] = []

    low, high = values.get(AGE_MIN_CODE), values.get(AGE_MAX_CODE)
    if low is not None and high is not None and (low, high) != (0, 120):
        age = profile.get("age_years")
        span = f"만 {low}~{high}세"
        if not _known(age):
            checks.append(ConditionCheck(field="age_years", status="needs_review", reason=f"{span} 대상이에요. 나이를 입력해 주세요."))
        elif low <= age <= high:
            checks.append(ConditionCheck(field="age_years", status="match", reason=f"{span} 대상이에요."))
        else:
            checks.append(ConditionCheck(field="age_years", status="not_match", reason=f"{span}만 신청할 수 있어요."))

    gender = flags & GENDER_CODES
    if gender and gender != GENDER_CODES:
        label = "남성" if gender == {"JA0101"} else "여성"
        checks.append(ConditionCheck(field="gender", status="needs_review", reason=f"{label}만 신청할 수 있어요."))

    income = flags & INCOME_CODES
    if income and income != INCOME_CODES:
        code = profile.get("income_code")
        if code in INCOME_CODES:
            checks.append(ConditionCheck(
                field="income_code", status="match" if code in income else "not_match",
                reason="입력한 중위소득 구간이 공고 조건에 맞아요." if code in income else "입력한 중위소득 구간이 공고 조건과 달라요.",
            ))
        else:
            checks.append(ConditionCheck(field="income_code", status="needs_review", reason="기준 중위소득 구간을 확인해야 해요."))

    personal = flags & PERSONAL_CODES
    if personal and personal != PERSONAL_CODES:
        status = profile.get("employment_status")
        wanted, label = STATUS_CODES.get(status, (set(), ""))
        if wanted & personal:
            checks.append(ConditionCheck(field="employment_status", status="match", reason=f"{label}도 신청할 수 있어요."))
        else:
            checks.append(ConditionCheck(field="employment_status", status="needs_review", reason="대상 직업·특성 조건이 있어요."))

    household = flags & HOUSEHOLD_CODES
    if household and household != HOUSEHOLD_CODES:
        mine = set()
        if profile.get("household_type") == "one":
            mine.add("JA0404")
        if profile.get("housing_status") == "rent":
            mine.add("JA0412")
        if mine & household:
            checks.append(ConditionCheck(field="household_type", status="match", reason="내 가구 형태도 신청할 수 있어요."))
        else:
            checks.append(ConditionCheck(field="household_type", status="needs_review", reason="대상 가구 조건이 있어요."))
    return checks


def verdict_of(checks: list[ConditionCheck]) -> Verdict:
    if any(check.status == "not_match" for check in checks):
        return "not_match"
    if any(check.status == "needs_review" for check in checks):
        return "needs_review"
    return "match"


# The support-condition codes often miss who a notice is for (장애인 취업성공패키지 also carries 구직자),
# and the profile does not record these groups. A title naming one must never count as a full match.
SPECIAL_GROUPS = (
    ("장애인", r"(?<!비)장애(?:인|아|학생|청년|여성|가구|가정)"),
    ("산재근로자", r"산재|산업재해"),
    ("국가유공자·보훈대상자", r"유공자|보훈|참전|고엽제|제대군인"),
    ("북한이탈주민", r"북한\s*이탈|탈북"),
    ("다문화가족·결혼이민자", r"다문화|결혼\s*이민"),
    ("난민·외국인", r"난민|외국인"),
    ("한부모·조손가족", r"한부모|조손"),
    ("임산부", r"임산부|임신부|산모"),
    ("저소득층·수급자", r"저소득|수급자|차상위|취약계층|소외계층|배려\s*(?:계층|대상)|의료급여|어려운\s*이웃"),
    ("농어업인", r"농업인|농민|농가|어업인|어민|임업인"),
    ("예술인", r"예술인"),
    ("자립준비청년·보호아동", r"자립준비|보호\s*종료|보호아동|가정위탁"),
    ("범죄·폭력 피해자", r"범죄\s*피해|폭력\s*피해"),
    ("학교 밖 청소년", r"학교\s*밖"),
    ("노숙인", r"노숙"),
)


def eligibility_gap_checks(row: dict, conditions: ConfirmedConditions | None) -> list[ConditionCheck]:
    """Requirements that nobody has confirmed yet: the notice's region and the group it is meant for."""
    checks = []
    region = row.get("region") or ""
    nationwide = " ".join(region.split()) in NATIONWIDE
    location = (condition_location(row["source"], conditions) or "").strip()
    if not nationwide and (location in ("", "unknown") or not eligible_notice_regions(location, [region])):
        checks.append(ConditionCheck(
            field="residence" if row["source"] == "gov24" else "location", status="needs_review",
            reason=f"{region} 공고예요. 지역 조건을 확인해 주세요." if region else "공고에 지역 정보가 없어요. 지역 조건을 확인해 주세요.",
        ))
    if row["source"] == "gov24":
        groups = [label for label, pattern in SPECIAL_GROUPS if re.search(pattern, row.get("title") or "")]
        if groups:
            checks.append(ConditionCheck(
                field="special_group", status="needs_review",
                reason=f"{', '.join(groups)} 대상 공고로 보여요. 해당하는지 확인해 주세요.",
            ))
    return checks


def notice_requirement_checks(row: dict, conditions: ConfirmedConditions | None) -> list[ConditionCheck]:
    """Only recognize explicit requirements in the notice's title and target text."""
    if row["source"] != "gov24":
        return []
    text = " ".join(str(row.get(key) or "") for key in ("title", "target", "summary"))
    required = {}
    if re.search(r"건설(?:근로자|노동자).{0,60}자녀", text):
        required["construction_worker_household"] = ("yes", "본인 또는 부모님의 건설근로자 해당 여부를 확인해야 해요.")
    if "재학생" in text and not re.search(r"휴학|졸업|수료", text):
        required["education_status"] = ("enrolled", "재학 중인 학생 대상 공고예요.")
    profile = conditions.personal if conditions else None
    checks = []
    for field, (expected, reason) in required.items():
        actual = getattr(profile, field, None)
        status = "needs_review" if not _known(actual) else ("match" if actual == expected else "not_match")
        checks.append(ConditionCheck(field=field, status=status, reason=reason))
    return checks
