"""Build date shelves and neighbours from the current Reader scan."""

import re
from collections import Counter
from datetime import date
from pathlib import Path
from typing import NamedTuple

KINDS = {"daily": (1,), "weekly": (2,), "workdays": (1, 2)}


class Period(NamedTuple):
    kind: str
    end: date
    start: date

    @property
    def label(self):
        return (
            self.start.isoformat()
            if self.kind == "daily"
            or (self.kind == "workdays" and self.start == self.end)
            else f"{self.start} 至 {self.end}"
        )


def period_for(path: Path) -> Period | None:
    kind = path.parent.name
    if kind not in KINDS:
        return None
    parts = path.stem.split("_")
    if len(parts) not in KINDS[kind]:
        return None
    dates = [parse_date(part) for part in parts]
    if all(dates) and dates[0] <= dates[-1]:
        return Period(kind, dates[-1], dates[0])


def parse_date(value: str) -> date | None:
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            return None


def classify(candidates, current):
    id_counts = Counter(key for _, key in candidates)
    period_counts = Counter(period for period, _ in candidates)
    return {
        key: period
        for period, key in candidates
        if key in current and id_counts[key] == period_counts[period] == 1
    }


def shelves(items, periods, shelf):
    groups = {kind: [] for kind in ("reports", "daily", "work")}
    groups["all"] = items
    for item in items:
        period = periods.get(item["report"])
        if period:
            item["period"] = period.label
            groups["daily" if period.kind == "daily" else "work"].append(item)
        else:
            groups["reports"].append(item)
    groups["daily"].sort(key=lambda item: periods[item["report"]], reverse=True)
    return dict(
        counts={kind: len(group) for kind, group in groups.items()},
        items=[] if shelf == "work" else groups[shelf],
    )


def series_for(periods, key):
    period = periods.get(key)
    if not period:
        return None
    entries = sorted(
        (p, report) for report, p in periods.items() if p.kind == period.kind
    )
    index = entries.index((period, key))

    def neighbour(i):
        if 0 <= i < len(entries):
            other, report = entries[i]
            return dict(report=report, period=other.label)

    return dict(
        kind=period.kind,
        start=period.start.isoformat(),
        end=period.end.isoformat(),
        period=period.label,
        prev=neighbour(index - 1),
        next=neighbour(index + 1),
    )
