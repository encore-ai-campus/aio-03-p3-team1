from collections.abc import Mapping

from app.features.consultations.schemas import ConditionCheck, ConfirmedConditions, Source, Verdict


FIELDS = {
    "gov24": {"age_years", "residence", "income_band", "employment_status", "household_type", "housing_status"},
    "bizinfo": {"location", "industry", "operating_years", "employee_count", "annual_revenue_krw", "annual_revenue_band"},
}
NUMBER_FIELDS = {"age_years", "operating_years", "employee_count", "annual_revenue_krw"}
LOCATION_FIELDS = {"residence", "location"}
# A short name shared by different municipalities needs its enclosing region to be supplied.
MUNICIPALITY_ALIASES = {
    "서울": ("서울특별시", "서울시"),
    "부산": ("부산광역시", "부산시"),
    "대구": ("대구광역시", "대구시"),
    "인천": ("인천광역시", "인천시"),
    "광주광역시": (),
    "대전": ("대전광역시", "대전시"),
    "울산": ("울산광역시", "울산시"),
    "세종": ("세종특별자치시", "세종시"),
    "경기": ("경기도",),
    "강원": ("강원특별자치도", "강원도"),
    "충북": ("충청북도",),
    "충남": ("충청남도",),
    "전북": ("전북특별자치도", "전라북도"),
    "전남": ("전라남도",),
    "경북": ("경상북도",),
    "경남": ("경상남도",),
    "제주도": ("제주특별자치도",),
}
MUNICIPALITY_NAMES = {
    alias: name for name, aliases in MUNICIPALITY_ALIASES.items() for alias in (name, *aliases)
}


def _normalized_text(value: str) -> str:
    return " ".join(value.split()).casefold()


def _normalized_location(value: str) -> tuple[str, ...] | None:
    parts = value.split()
    if not parts:
        return None
    municipality, *locality = parts
    canonical = MUNICIPALITY_NAMES.get(municipality)
    return (canonical, *locality) if canonical else None


def location_rank_token(source: Source, conditions: ConfirmedConditions | None) -> str | None:
    if conditions is None:
        return None
    if source == "gov24" and conditions.personal:
        location = conditions.personal.residence
    elif source == "bizinfo" and conditions.business:
        location = conditions.business.location
    else:
        return None
    parts = _normalized_location(location) if location else None
    return parts[-1] if parts else None


def _compare_locations(actual: str, expected: list[str]) -> bool | None:
    location = _normalized_location(actual)
    if location is None:
        return None
    uncertain = False
    for choice in expected:
        required = _normalized_location(choice)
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
    source: Source, criteria: Mapping[str, object], conditions: ConfirmedConditions | None
) -> tuple[Verdict, list[ConditionCheck]]:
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
