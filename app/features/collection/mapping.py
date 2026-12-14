"""Turn raw public-data items into rows for public.notices."""

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from urllib.parse import quote

from app.features.collection.public_api import Source


KST = timezone(timedelta(hours=9))
GOV24_DETAIL_URL = "https://www.gov.kr/portal/rcvfvrSvc/dtlEx/{id}"
BIZINFO_HOME = "https://www.bizinfo.go.kr"
BIZINFO_DETAIL_URL = BIZINFO_HOME + "/sii/siia/selectSIIA200Detail.do?pblancId={id}"
BUSINESS_USER_TYPES = ("소상공인", "법인", "기업", "사업자", "단체", "시설")
PERSONAL_USER_TYPES = ("개인", "가구")
DATE_PATTERN = re.compile(r"(20\d{2})[.\-/년\s]*(\d{1,2})[.\-/월\s]*(\d{1,2})")


@dataclass
class NoticeRecord:
    external_id: str
    title: str
    source_url: str
    target_text: str | None = None
    summary_text: str | None = None
    region: str | None = None
    category: str | None = None
    deadline: date | None = None
    source_updated_at: datetime | None = None
    criteria: dict = field(default_factory=dict)

    @property
    def audiences(self) -> list[str]:
        return self.criteria.get("audiences", [])


def _text(item: dict, *keys: str) -> str | None:
    for key in keys:
        value = item.get(key)
        if value is None:
            continue
        text = str(value).strip()
        if text:
            return text
    return None


def _last_date(text: str | None) -> date | None:
    if not text:
        return None
    for match in reversed(list(DATE_PATTERN.finditer(text))):
        try:
            return date(int(match[1]), int(match[2]), int(match[3]))
        except ValueError:
            continue
    return None


def _timestamp(text: str | None) -> datetime | None:
    if not text:
        return None
    digits = re.sub(r"\D", "", text)[:14]
    for fmt, size in (("%Y%m%d%H%M%S", 14), ("%Y%m%d%H%M", 12), ("%Y%m%d", 8)):
        if len(digits) >= size:
            try:
                return datetime.strptime(digits[:size], fmt).replace(tzinfo=KST)
            except ValueError:
                return None
    return None


def _gov24(item: dict) -> NoticeRecord | None:
    external_id = _text(item, "서비스ID")
    title = _text(item, "서비스명")
    if not external_id or not title:
        return None
    user_types = [part.strip() for part in re.split(r"\|\||[,/]", _text(item, "사용자구분") or "") if part.strip()]
    audiences = []
    if not user_types or any(kind in part for part in user_types for kind in PERSONAL_USER_TYPES):
        audiences.append("personal")
    if any(kind in part for part in user_types for kind in BUSINESS_USER_TYPES):
        audiences.append("business")
    agency = _text(item, "소관기관명")
    agency_type = _text(item, "소관기관유형")
    return NoticeRecord(
        external_id=external_id,
        title=title,
        source_url=_text(item, "상세조회URL") or GOV24_DETAIL_URL.format(id=quote(external_id, safe="")),
        target_text=_text(item, "지원대상"),
        summary_text=_text(item, "서비스목적요약", "지원내용"),
        region=agency if agency_type and "지방" in agency_type else None,
        category=_text(item, "서비스분야"),
        deadline=_last_date(_text(item, "신청기한")),
        source_updated_at=_timestamp(_text(item, "수정일시", "등록일시")),
        criteria={
            "audiences": audiences or ["personal"],
            "user_types": user_types,
            "agency": agency,
            "support_type": _text(item, "지원유형"),
            "application_period": _text(item, "신청기한"),
            "selection_criteria": _text(item, "선정기준"),
        },
    )


def _bizinfo(item: dict) -> NoticeRecord | None:
    external_id = _text(item, "pblancId", "pbancSn", "id")
    title = _text(item, "pblancNm", "pbancNm", "title")
    if not external_id or not title:
        return None
    url = _text(item, "pblancUrl", "detailUrl", "link")
    if url and url.startswith("/"):
        url = BIZINFO_HOME + url
    period = _text(item, "reqstBeginEndDe", "reqstDt", "rceptPd")
    return NoticeRecord(
        external_id=external_id,
        title=title,
        source_url=url or BIZINFO_DETAIL_URL.format(id=quote(external_id, safe="")),
        target_text=_text(item, "trgetNm", "sportTrget"),
        summary_text=_text(item, "bsnsSumryCn", "bsnsSumry"),
        region=None,
        category=_text(item, "pldirSportRealmLclasCodeNm", "sportRealmNm"),
        deadline=_last_date(period),
        source_updated_at=_timestamp(_text(item, "updtPnttm", "creatPnttm")),
        criteria={
            "audiences": ["business"],
            "agency": _text(item, "jrsdInsttNm"),
            "executor": _text(item, "excInsttNm"),
            "application_period": period,
            "hashtags": _text(item, "hashtags"),
        },
    )


def to_notice(source: Source, item: dict) -> NoticeRecord | None:
    """Return None for an item that lacks an ID or a title; the caller counts it as skipped."""
    record = _gov24(item) if source == "gov24" else _bizinfo(item)
    if record is not None:
        record.criteria = {key: value for key, value in record.criteria.items() if value not in (None, "", [])}
        record.criteria.setdefault("audiences", ["business"] if source == "bizinfo" else ["personal"])
    return record
