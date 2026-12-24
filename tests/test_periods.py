import json

import pytest
from bs4 import BeautifulSoup
from fastapi.testclient import TestClient

from outtray import reader
from outtray.cli import BASE, link


def write(root, name, key, body='<section id="x">One</section>'):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix == ".ref":
        path.write_text(key + "\n")
    else:
        path.write_text(
            f'<title>{key}</title><meta name="outtray:report" content="1">'
            f'<meta name="outtray:id" content="{key}">'
            f"<article>{body}</article>"
        )
    return path


@pytest.fixture
def client(tmp_path):
    roots = [tmp_path / "agent", tmp_path / "mebrew"]
    return TestClient(
        reader.create_app(tmp_path, tmp_path / "db", roots), base_url=BASE
    )


def page(client, path):
    response = client.get(path)
    response.raise_for_status()
    return BeautifulSoup(response.text, "html.parser")


def cards(client, path):
    return [a["href"] for a in page(client, path).select(".card")]


def test_current_series_across_batches(tmp_path, client):
    write(tmp_path, "agent/older.html", "old")
    write(tmp_path, "mebrew/daily/2026-08-01.ref", "old")
    path = write(tmp_path, "mebrew/daily/2026-09-03.html", "mid")
    first = page(client, "/r/mid")
    rev = first.select_one("#revision [selected]")["value"]
    assert not first.select("a[rel=next]")
    path.write_text(path.read_text().replace("One", "Two"))
    write(tmp_path, "mebrew/daily/2026-09-06.html", "new")
    write(tmp_path, "mebrew/workdays/2026-09-01_2026-09-04.html", "group")
    write(tmp_path, "mebrew/weekly/2026-09-01_2026-09-07.html", "week")
    write(tmp_path, "agent/ordinary.html", "ordinary")
    assert cards(client, "/") == ["/r/ordinary"]
    assert cards(client, "/?shelf=calendar") == ["/r/week"]
    assert cards(client, "/?shelf=calendar&day=2026-08-01") == ["/r/old"]
    assert cards(client, "/?shelf=weekly") == ["/r/week"]
    assert sorted(cards(client, "/?shelf=all")) == [
        "/r/group",
        "/r/mid",
        "/r/new",
        "/r/old",
        "/r/ordinary",
        "/r/week",
    ]
    old = page(client, f"/r/mid?v={rev}")
    assert "One" in old.select_one("#block-x").text
    assert old.select_one("a[rel=prev]")["href"] == "/r/old"
    assert old.select_one("a[rel=next]")["href"] == "/r/new"
    assert old.select_one('.chronology a[href="/?shelf=calendar&day=2026-09-03"]')
    assert not page(client, "/r/ordinary").select(".chronology")
    path.unlink()
    assert page(client, "/r/new").select_one("a[rel=prev]")["href"] == "/r/old"


def test_weekly_order_uses_end_date(tmp_path, client):
    write(tmp_path, "mebrew/weekly/2026-12-27_2027-01-01.html", "short")
    write(tmp_path, "mebrew/weekly/2026-12-25_2027-01-03.html", "long")
    assert cards(client, "/?shelf=weekly") == ["/r/long", "/r/short"]
    january = page(client, "/?shelf=work&month=2027-01")
    week = january.select_one('[data-week="2026-12-28"]')
    selected = page(client, week["href"])
    assert "2027 年 1 月" in selected.select_one(".month h2").text
    assert [a["href"] for a in selected.select(".card")] == ["/r/long", "/r/short"]
    assert page(client, "/r/short").select_one("a[rel=next]")["href"] == "/r/long"
    assert page(client, "/r/short").select_one(
        '.chronology a[href="/?shelf=calendar&week=2027-01-01"]'
    )


def test_invalid_or_ambiguous_dates(tmp_path, client):
    write(tmp_path, "agent/other.html", "other")
    write(tmp_path, "agent/daily/2026-01-01.html", "plain")
    write(tmp_path, "mebrew/daily/2026-02-30.html", "invalid")
    write(tmp_path, "mebrew/daily/sub/2026-02-01.html", "nested")
    write(tmp_path, "mebrew/weekly/2026-03-02_2026-03-01.html", "reversed")
    write(tmp_path, "mebrew/daily/2026-03-01.ref", "other")
    write(tmp_path, "mebrew/daily/2026-03-01.html", "duplicate")
    write(tmp_path, "mebrew/daily/2026-03-02.ref", "missing")
    write(tmp_path, "mebrew/daily/2026-03-03.ref", "../other")
    write(tmp_path, "mebrew/daily/2026-03-04.html", "twice")
    write(tmp_path, "mebrew/daily/2026-03-05.ref", "twice")
    write(tmp_path, "mebrew/daily/2026-03-06.html", "conflict")
    write(tmp_path, "agent/conflict.html", "conflict")
    (tmp_path / "mebrew/daily/2026-03-07.ref").symlink_to("2026-03-01.ref")
    assert len(cards(client, "/")) == 7
    assert not cards(client, "/?shelf=daily")
    assert not cards(client, "/?shelf=weekly")
    assert client.get("/r/conflict").status_code == 409


def test_shelf_link(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    cfg = tmp_path / "outtray/handlers.toml"
    cfg.parent.mkdir()
    cfg.write_text(
        '[[handlers]]\nname="mebrew"\nskill="mebrew"\nroot="mebrew"\nreader=true'
    )
    for kind, shelf in (
        ("daily", "calendar"),
        ("weekly", "weekly"),
        ("workdays", "calendar"),
    ):
        folder = tmp_path / "mebrew" / kind
        folder.mkdir(parents=True)
        assert link(tmp_path, folder) == BASE + "/?shelf=" + shelf
        report = write(folder, "2026-12-21.html", kind)
        assert link(tmp_path, report) == BASE + "/r/" + kind
    alias = tmp_path / "mebrew" / "alias"
    alias.symlink_to(folder)
    with pytest.raises(ValueError):
        link(tmp_path, alias)
    cfg.write_text(cfg.read_text().replace("true", "false"))
    with pytest.raises(ValueError):
        link(tmp_path, folder)


def test_shared_day_and_legacy_links(tmp_path, client):
    write(
        tmp_path,
        "mebrew/daily/2026-12-24.html",
        "personal",
        """
        <section id="intro"><p>Preface</p></section>
        <section id="overview"><h2>概览</h2><p> </p>
        <p><a href="/r/a">12/22</a> <a href="/r/b">12/23</a> 12/24</p>
        <p>First <strong>summary</strong></p><p>Second paragraph</p></section>
        <section id="notes"><p>Full notes</p></section>
        """,
    )
    write(
        tmp_path,
        "mebrew/workdays/2026-12-24.html",
        "work",
        '<section id="today"><p>Completed</p><p>Next steps</p></section>',
    )
    write(tmp_path, "mebrew/weekly/2026-12-18_2026-12-24.html", "weekly")
    write(tmp_path, "agent/ordinary.html", "ordinary")
    calendar = page(client, "/?shelf=calendar")
    assert calendar.select_one('.shelves a[href="/?shelf=calendar"] small').text == "3"
    result = calendar.select_one(".results")
    assert [(a["data-kind"], a["href"]) for a in result.select(".card")] == [
        ("daily", "/r/personal"),
        ("workdays", "/r/work"),
    ]
    assert [p.get_text(strip=True) for p in result.select("p")] == [
        "First summary",
        "Completed",
        "Next steps",
    ]
    assert "Full notes" in page(client, "/r/personal").text
    assert page(client, "/r/work").select_one(
        '.chronology a[href="/?shelf=calendar&day=2026-12-24"]'
    )
    for shelf in ("calendar", "work", "daily"):
        base = "/?shelf=" + shelf
        assert cards(client, base + "&day=2026-12-24") == ["/r/personal", "/r/work"]
        assert cards(client, base + "&week=2026-12-24") == ["/r/weekly"]
        assert not cards(client, base + "&month=2026-11")
    assert cards(client, "/?shelf=weekly") == ["/r/weekly"]


def test_short_personal_fallback(tmp_path, client):
    write(
        tmp_path,
        "mebrew/daily/2026-12-25.html",
        "personal",
        f'<section id="notes"><h2>记录</h2><p>{"甲" * 200}</p><p>Later</p></section>',
    )
    result = page(client, "/?shelf=calendar").select_one(".results")
    assert [p.text for p in result.select("p")] == ["甲" * 120 + "…"]


def test_sparse_digest_and_personal_days(tmp_path, client):
    write(tmp_path, "mebrew/daily/2026-12-25.html", "private")
    write(tmp_path, "mebrew/daily/2026-12-24.html", "personal")
    write(tmp_path, "mebrew/weekly/2026-12-18_2026-12-24.html", "weekly")
    write(tmp_path, "mebrew/workdays/2026-12-21_2026-12-25.ref", "digest")
    path = write(
        tmp_path,
        "agent/source.html",
        "digest",
        """
        <section id="mon"><h2>12 月 21 日　周一</h2><p>Monday</p></section>
        <section id="day-2026-12-24"><p>Thursday</p><script>hidden</script></section>
        <section id="day-2026-12-26"><p>Outside</p></section>
        <section id="other"><h2>12 月 32 日</h2><p>Unknown</p></section>
    """,
    )
    calendar = "/?shelf=calendar"
    assert cards(client, calendar) == ["/r/private"]
    day = calendar + "&day=2026-12-24"
    assert cards(client, day) == ["/r/personal", "/r/digest#block-day-2026-12-24"]
    result = page(client, day)
    assert result.select_one('.shelves a[href="/?shelf=calendar"] small').text == "4"
    assert result.select_one('[data-day="2026-12-24"] .dot.daily')
    assert result.select_one('[data-day="2026-12-24"] .dot.workdays')
    assert not result.select_one('[data-day="2026-12-25"] .dot.workdays')
    assert not result.select_one('[data-day="2026-12-22"] .dot')
    assert "Thursday" in result.text
    for text in ("private", "hidden", "Monday", "Outside", "Unknown"):
        assert text not in result.text
    assert cards(client, calendar + "&day=2026-12-21") == ["/r/digest#block-mon"]
    assert not cards(client, calendar + "&day=2026-12-22")
    assert not cards(client, calendar + "&day=2026-12-26")
    assert cards(client, calendar + "&week=2026-12-27") == ["/r/weekly"]
    assert not cards(client, calendar + "&week=2026-12-28")
    assert cards(client, "/?shelf=daily") == ["/r/private"]
    path.write_text(path.read_text().replace("Thursday", "Updated"))
    assert "Updated" in page(client, day).text


def test_digest_section_dates_follow_the_open_revision(tmp_path, client):
    path = write(
        tmp_path,
        "mebrew/workdays/2026-12-21_2026-12-25.html",
        "digest",
        """
        <section id="tue"><h2>12 月 22 日　周二</h2><p>Tuesday</p></section>
        <section id="day-2026-12-24"><p>Thursday</p></section>
        <section id="day-2026-12-26"><p>Outside</p></section>
        """,
    )
    first = page(client, "/r/digest")
    rev = first.select_one("#revision [selected]")["value"]
    path.write_text(path.read_text().replace("day-2026-12-24", "day-2026-12-25"))
    current = page(client, "/r/digest")
    assert json.loads(current.main["data-days"]) == {
        "block-tue": "2026-12-22",
        "block-day-2026-12-25": "2026-12-25",
    }
    old = page(client, f"/r/digest?v={rev}")
    assert json.loads(old.main["data-days"]) == {
        "block-tue": "2026-12-22",
        "block-day-2026-12-24": "2026-12-24",
    }


def test_calendar_navigation(tmp_path, client):
    write(tmp_path, "mebrew/workdays/2024-02-29.html", "leap")
    work = "/?shelf=work"
    month = page(client, work + "&month=2024-02")
    assert cards(client, work + "&month=2024-02") == ["/r/leap"]
    assert month.select_one("[data-day]")["data-day"] == "2024-01-29"
    assert month.select_one("[data-week].selected") is None
    assert month.select_one("[data-day].selected")["data-day"] == "2024-02-29"
    for a in month.select(".month a, [data-day], [data-week]"):
        assert a["href"].startswith("/?shelf=calendar&")
    assert not cards(client, month.select_one('[aria-label="下个月"]')["href"])
    for query in (
        "week=9999-12-31",
        "day=2026-02-31",
        "month=0000-00",
        "month=0001-01",
    ):
        assert client.get(work + "&" + query).status_code == 200
