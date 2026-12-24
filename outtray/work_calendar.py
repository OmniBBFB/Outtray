import calendar
import re
from collections import defaultdict
from datetime import date, timedelta
from urllib.parse import quote

from bs4 import BeautifulSoup

from .periods import Period, parse_date


def monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def section_date(section, period: Period) -> date | None:
    key = section["id"].removeprefix("block-")
    if key.startswith("day-"):
        day = parse_date(key[4:])
        if day and period.start <= day <= period.end:
            return day
        return None
    weekdays = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
    if key not in weekdays:
        return None
    heading = section.find(["h1", "h2", "h3", "h4", "h5", "h6"])
    if not heading:
        return None
    match = re.match(r"(\d{1,2})\s*月\s*(\d{1,2})\s*日", heading.get_text(strip=True))
    if not match:
        return None
    month, day = map(int, match.groups())
    candidates = [
        parsed
        for year in range(period.start.year, period.end.year + 1)
        if (parsed := parse_date(f"{year:04}-{month:02}-{day:02}"))
        and period.start <= parsed <= period.end
    ]
    if len(candidates) == 1 and weekdays[candidates[0].weekday()] == key:
        return candidates[0]


def paragraphs(node):
    blocks = node.select("p, li, pre, dd, tr")
    return [
        text for block in blocks or [node] if (text := block.get_text(" ", strip=True))
    ]


def work_calendar(documents, day, week, month, weekly):
    today = date.today()
    entries = {"day": defaultdict(list), "week": defaultdict(list)}
    available = {}
    weekly_ends = []
    for key, period, title, html in documents:
        article = BeautifulSoup(html, "html.parser")
        entry = dict(title=title, url=f"/r/{key}", period=period.label)
        if period.kind == "weekly":
            brief = " ".join(paragraphs(article))
            if len(brief) > 120:
                brief = brief[:120] + "…"
            entries["week"][monday(period.end)].append(dict(entry, paragraphs=[brief]))
            weekly_ends.append(period.end)
            available.setdefault(period.end, "week")
        elif period.start == period.end:
            entries["day"][period.end].append(
                dict(entry, paragraphs=paragraphs(article))
            )
            available[period.end] = "day"
        else:
            for section in article.select("section[id]"):
                if value := section_date(section, period):
                    entries["day"][value].append(
                        dict(
                            title=title,
                            period=value.isoformat(),
                            url=entry["url"] + "#" + quote(section["id"]),
                            paragraphs=paragraphs(section),
                        )
                    )
                    available[value] = "day"

    first = parse_date(month + "-01")
    if weekly:
        mode = "week"
        selected = max(weekly_ends, default=today)
    elif selected := parse_date(day):
        mode = "day"
    elif selected := parse_date(week):
        mode = "week"
    else:
        choices = [d for d in available if not first or d.replace(day=1) == first]
        selected = max(choices, default=first or today)
        mode = available.get(selected, "day")

    if selected.year in (1, 9999):
        selected = today
    first = selected.replace(day=1)
    if mode == "week":
        selected = monday(selected)

    def cell(kind, value):
        label = f"{value.month} 月 {value.day} 日"
        if kind == "week":
            end = value + timedelta(days=6)
            label += (
                "至 "
                + (f"{end.month} 月 " if end.month != value.month else "")
                + f"{end.day} 日"
            )
        else:
            label += " 周" + "一二三四五六日"[value.weekday()]
        return dict(
            date=value.isoformat(),
            label=label,
            count=len(entries[kind].get(value, [])),
            selected=mode == kind and selected == value,
            today=value == today,
            url=f"/?shelf=work&{kind}={max(value, first) if kind == 'week' else value}",
        )

    def month_url(value):
        if 1 < value.year < 9999:
            return f"/?shelf=work&month={value.isoformat()[:7]}"

    rows = [
        dict(days=[cell("day", d) for d in days], week=cell("week", days[0]))
        for days in calendar.Calendar().monthdatescalendar(first.year, first.month)
    ]
    return dict(
        month=first.isoformat()[:7],
        rows=rows,
        mode=mode,
        prev_url=month_url(first - timedelta(days=1)),
        next_url=month_url(first + timedelta(days=31)),
        today_url=cell("day", today)["url"],
        label=cell(mode, selected)["label"],
        entries=entries[mode].get(selected, []),
    )
