import csv
import json
import re
from functools import lru_cache
from pathlib import Path

from app.core.regions import MUNICIPALITY_NAMES, normalized_location, spaced_location


DATA = Path(__file__).with_name("data")


def search_key(value: str) -> str:
    value = spaced_location(value)
    for alias, canonical in sorted(MUNICIPALITY_NAMES.items(), key=lambda item: -len(item[0])):
        if value.startswith(alias):
            value = canonical + value[len(alias):]
            break
    return "".join(value.split())


class RegionCatalog:
    def __init__(self):
        self.names: set[str] = set()
        self.index: dict[str, set[str]] = {}
        with (DATA / "legal_regions.csv").open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                if row["리명"]:
                    continue
                district = re.sub(r"^(.+시)(.+구)$", r"\1 \2", row["시군구명"])
                name = " ".join(filter(None, [row["시도명"], district, row["읍면동명"]]))
                self.names.add(name)
                parts = name.split()
                for start in range(len(parts)):
                    self._index(" ".join(parts[start:]), name)
                if parts[-1].endswith(("시", "군", "구", "동")) and len(parts[-1][:-1]) >= 2:
                    self._index(parts[-1][:-1], name)
                if len(parts) == 1:
                    short = re.sub(r"(?:특별자치시|특별자치도|광역시|특별시|도)$", "", parts[0])
                    if len(short) >= 2:
                        self._index(short, name)
        for row in json.loads((DATA / "region_aliases.json").read_text(encoding="utf-8")):
            if row["region"] not in self.names:
                raise ValueError("Region alias target is missing from the region dataset")
            for alias in row["aliases"]:
                self._index(alias, row["region"])

    def _index(self, alias: str, region: str) -> None:
        self.index.setdefault(search_key(alias), set()).add(region)

    def candidates(self, query: str) -> list[str]:
        key = search_key(query)
        exact = self.index.get(key)
        if query in MUNICIPALITY_NAMES and exact:
            provinces = [name for name in exact if len(name.split()) == 1]
            if provinces:
                return sorted(provinces)
        if exact:
            return sorted(exact)
        # Optional province or district supplied alongside a neighborhood/colloquial name.
        for position in range(2, len(key)):
            prefix, suffix = key[:position], key[position:]
            matches = {name for name in self.index.get(suffix, ()) if search_key(name).startswith(prefix)}
            if matches:
                return sorted(matches)
        return []

    def confirmed_value(self, query: str, candidate: str) -> str:
        # A unique district shorthand is already supported by the benefit catalog.
        if query.endswith(("구", "군", "시")) and normalized_location(query) is None:
            return query
        parts = candidate.split()
        canonical = MUNICIPALITY_NAMES.get(parts[0], parts[0])
        return " ".join([canonical, *parts[1:]])


@lru_cache(maxsize=1)
def region_catalog() -> RegionCatalog:
    return RegionCatalog()
