import re
from collections.abc import Iterable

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
    "제주도": ("제주", "제주특별자치도"),
    "전남광주통합특별시": ("전남광주특별시",),
}
MUNICIPALITY_NAMES = {
    alias: name for name, aliases in MUNICIPALITY_ALIASES.items() for alias in (name, *aliases)
}
LOCALITY = re.compile(r"[가-힣]+[시군구읍면동]")
MUNICIPALITY_PATTERN = "|".join(re.escape(name) for name in sorted(MUNICIPALITY_NAMES, key=len, reverse=True))
COMPACT_LOCALITY = re.compile(rf"({MUNICIPALITY_PATTERN})([가-힣]+[시군구읍면동])")

NATIONWIDE = {"전국", "전국 단위", "전국 전체", "전국 (지역 제한 없음)"}
AREA_WIDE = {"전역", "전체", "전지역"}
SHARED_LOCALITY_NAMES = {"동구", "서구", "남구", "북구", "중구", "강서구", "고성군"}


def spaced_location(value: str) -> str:
    first, *rest = value.split() or [""]
    if first not in MUNICIPALITY_NAMES and (match := COMPACT_LOCALITY.fullmatch(first)):
        return " ".join([*match.groups(), *rest])
    return " ".join([first, *rest])


def normalized_location(value: str) -> tuple[str, ...] | None:
    parts = spaced_location(value).split()
    if not parts:
        return None
    municipality, *localities = parts
    canonical = MUNICIPALITY_NAMES.get(municipality)
    if canonical is None:
        return None
    if localities and localities[-1] in AREA_WIDE:
        localities.pop()
    if not all(LOCALITY.fullmatch(locality) for locality in localities):
        return None
    return (canonical, *localities)


def eligible_notice_regions(residence: str, regions: Iterable[str | None]) -> list[str]:
    known = {region: normalized_location(region) for region in regions if region}
    location = normalized_location(residence)
    parts = tuple(residence.split())
    if location is None and parts and " ".join(parts) not in SHARED_LOCALITY_NAMES:
        matches = {
            area for area in known.values()
            if area and len(area) > len(parts) and area[-len(parts):] == parts
        }
        if len(matches) == 1:
            location = matches.pop()

    # Combined province-wide notices cover both predecessors; legacy notices
    # retain their original narrower scope.
    applicable = [location] if location else []
    if location and location[0] in {"전남", "광주광역시"}:
        applicable.append(("전남광주통합특별시", *location[1:]))
    return [
        label for label, area in known.items()
        if " ".join(label.split()) in NATIONWIDE
        or (area is not None and any(place[:len(area)] == area for place in applicable))
    ]
