"""Turn raw public-data items into rows for public.notice."""

import re
from dataclasses import dataclass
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
    """One row of public.notice, keyed by (source, source_id)."""

    source: Source
    source_id: str
    title: str
    url: str
    agency: str | None = None
    agency_type: str | None = None
    target: str | None = None
    region: str | None = None
    category: str | None = None
    summary: str | None = None
    apply_method: str | None = None
    deadline_type: str | None = None
    deadline_text: str | None = None
    deadline_end: date | None = None
    conditions: list | None = None
    updated_at: datetime | None = None

    @property
    def external_id(self) -> str:
        return self.source_id

    @property
    def audiences(self) -> list[str]:
        return audiences_for(self.source, self.target)


def audiences_for(source: str, target: str | None) -> list[str]:
    """일반(personal) / 사업자(business) from notice.target, e.g. '개인||소상공인'."""
    text = target or ""
    result = []
    if source == "gov24" and (not text or any(kind in text for kind in PERSONAL_USER_TYPES)):
        result.append("personal")
    if source == "bizinfo" or any(kind in text for kind in BUSINESS_USER_TYPES):
        result.append("business")
    return result


def _deadline_type(text: str | None, end: date | None) -> str:
    if end is not None:
        return "기간설정"
    if text and "상시" in text:
        return "상시신청"
    return "확인필요"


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
    """The end of a period such as '2025-01-02 ~ 2027-12-31' or '2022.10.04~2026.12.31'."""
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
    source_id = _text(item, "서비스ID")
    title = _text(item, "서비스명")
    if not source_id or not title:
        return None
    period = _text(item, "신청기한")
    end = _last_date(period)
    return NoticeRecord(
        source="gov24",
        source_id=source_id,
        title=title,
        url=_text(item, "상세조회URL") or GOV24_DETAIL_URL.format(id=quote(source_id, safe="")),
        agency=_text(item, "소관기관명"),
        agency_type=_text(item, "소관기관유형"),
        target=_text(item, "사용자구분"),
        category=_text(item, "서비스분야"),
        summary=_text(item, "서비스목적요약", "지원내용"),
        apply_method=_text(item, "신청방법"),
        deadline_type=_deadline_type(period, end),
        deadline_text=period,
        deadline_end=end,
        updated_at=_timestamp(_text(item, "수정일시", "등록일시")),
    )


def _bizinfo(item: dict) -> NoticeRecord | None:
    source_id = _text(item, "pblancId", "pbancSn", "id")
    title = _text(item, "pblancNm", "pbancNm", "title")
    if not source_id or not title:
        return None
    url = _text(item, "pblancUrl", "detailUrl", "link")
    if url and url.startswith("/"):
        url = BIZINFO_HOME + url
    period = _text(item, "reqstBeginEndDe", "reqstDt", "rceptPd")
    end = _last_date(period)
    return NoticeRecord(
        source="bizinfo",
        source_id=source_id,
        title=title,
        url=url or BIZINFO_DETAIL_URL.format(id=quote(source_id, safe="")),
        agency=_text(item, "jrsdInsttNm"),
        target=_text(item, "trgetNm", "sportTrget"),
        category=_text(item, "pldirSportRealmLclasCodeNm", "sportRealmNm"),
        summary=_text(item, "bsnsSumryCn", "bsnsSumry"),
        apply_method=_text(item, "reqstMthPapersCn", "reqstMth"),
        deadline_type=_deadline_type(period, end),
        deadline_text=period,
        deadline_end=end,
        updated_at=_timestamp(_text(item, "updtPnttm", "creatPnttm")),
    )


def to_notice(source: Source, item: dict) -> NoticeRecord | None:
    """Return None for an item that lacks an ID or a title; the caller counts it as skipped."""
    return _gov24(item) if source == "gov24" else _bizinfo(item)
