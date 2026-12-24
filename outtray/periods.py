"""Build date shelves and neighbours from the current Reader scan."""

import re
from collections import Counter
from datetime import date
from pathlib import Path
from typing import NamedTuple

KINDS = ("daily", "weekly", "workdays")


class Period(NamedTuple):
    kind: str
    end: str
    start: str

    @property
    def label(self):
        return self.start if self.kind == "daily" else f"{self.start} 至 {self.end}"


def period_for(path: Path) -> Period | None:
    kind = path.parent.name
    if kind not in KINDS:
        return None
    parts = path.stem.split("_")
    if len(parts) != (1 if kind == "daily" else 2):
        return None
    for part in parts:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", part):
            return None
        try:
            date.fromisoformat(part)
        except ValueError:
            return None
    if parts[0] <= parts[-1]:
        return Period(kind, parts[-1], parts[0])


def classify(candidates, current):
    id_counts = Counter(key for _, key in candidates)
    period_counts = Counter(period for period, _ in candidates)
    return {
        key: period
        for period, key in candidates
        if key in current and id_counts[key] == period_counts[period] == 1
    }


def shelves(items, periods, shelf):
    groups = {kind: [] for kind in ("reports", *KINDS)}
    groups["all"] = items
    for item in items:
        period = periods.get(item["report"])
        if period:
            item["period"] = period.label
            groups[period.kind].append(item)
        else:
            groups["reports"].append(item)
    for kind in KINDS:
        groups[kind].sort(key=lambda item: periods[item["report"]], reverse=True)
    return dict(
        counts={kind: len(group) for kind, group in groups.items()},
        items=groups[shelf],
        workdays=groups["workdays"] if shelf == "daily" else [],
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
        period=period.label,
        prev=neighbour(index - 1),
        next=neighbour(index + 1),
    )
