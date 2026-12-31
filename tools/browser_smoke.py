"""Run from the repository with uv run python -m tools.browser_smoke."""

import os
import shutil
import socket
import tempfile
import threading
from pathlib import Path
from unittest.mock import patch

import uvicorn
from playwright.sync_api import expect, sync_playwright

from outtray import storage
from outtray.cli import application, link


def verify(tmp):
    os.environ.update(
        CODEX_HOME=str(tmp / "codex"),
        XDG_STATE_HOME=str(tmp / "state"),
        XDG_DATA_HOME=str(tmp / "data"),
        XDG_CONFIG_HOME=str(tmp / "config"),
    )
    root = tmp / "outputs"
    cfg = tmp / "config/outtray"
    cfg.mkdir(parents=True)
    shutil.copyfile("install/handlers.toml", cfg / "handlers.toml")
    folder = storage.create(root, "first", "sample", temporary=True)
    report = folder / "article.html"
    shutil.copyfile("examples/guide.html", report)
    other = folder / "notes.md"
    other.write_text("example")
    with socket.socket() as sock, sync_playwright() as pw:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        server = uvicorn.Server(
            uvicorn.Config(application(root, tmp / "reader"), log_level="warning")
        )
        thread = threading.Thread(
            target=server.run, kwargs={"sockets": [sock]}, daemon=True
        )
        thread.start()
        browser = pw.chromium.launch(
            executable_path=shutil.which("google-chrome"), headless=True
        )
        page = browser.new_page(viewport={"width": 1280, "height": 780})
        page.set_default_timeout(4000)
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        base = f"http://127.0.0.1:{port}"
        response = page.request.get(
            link(root, other).replace("127.0.0.1:8766", f"127.0.0.1:{port}")
        )
        assert response.status == 204 and not response.body()
        page.goto(base)
        expect(page.locator(".card")).to_have_count(0)
        page.click('.shelves a[data-shelf="tmp"]')
        expect(page.locator(".expiry")).to_contain_text("到期")
        page.keyboard.press("/")
        page.keyboard.insert_text("Outtray")
        page.locator(".card").click()
        page.locator("#toc a").first.wait_for()
        url = page.url
        page.locator("section p").first.evaluate(
            "(e)=>getSelection().selectAllChildren(e)"
        )
        page.keyboard.press("a")
        page.fill("#note-text", "跨版本测试")
        page.click("#note-save")
        expect(page.locator(".note")).to_have_count(1)
        with page.expect_response(lambda r: r.url.endswith("/position") and r.ok):
            page.keyboard.press("G")
        expect(page.locator(".expiry")).to_contain_text("到期")
        (folder / "README.md").write_text("[指南](article.html)")
        new = storage.promote(
            root, (folder / ".outtray-id").read_text().strip(), "second"
        )
        page.reload()
        expect(page.locator(".expiry")).to_have_count(0)
        expect(page.locator(".note p")).to_have_text("跨版本测试")
        print("Verified temporary shelf, expiry, promotion and original annotated URL")
        target = (new / report.name).rename(new / "moved.html")
        page.goto(url)
        expect(page.locator(".note p")).to_have_text("跨版本测试")
        page.wait_for_function("scrollY>0 && CSS.highlights.get('notes')?.size===1")
        target.write_text(target.read_text().replace("使用指南", "修订版"))
        page.reload()
        expect(page.locator(".note")).to_have_count(0)
        expect(page.locator("#revision option")).to_have_count(2)
        page.select_option("#revision", index=1)
        expect(page.locator(".note p")).to_have_text("跨版本测试")
        expect(page.locator("button[data-bundle]")).to_have_count(0)
        page.set_viewport_size({"width": 390, "height": 810})
        assert page.evaluate("document.body.scrollWidth<=innerWidth")
        study = new / "study.html"
        study.write_text("""<title>自测</title>
        <meta name="outtray:report" content="1"><meta name="outtray:id" content="study">
        <article><section id="intro" data-study="practice">练习</section>
        <section id="Q01" data-topic="图" data-priority="P0"><h2>拓扑排序</h2>
        <details><summary>答案</summary>入度</details></section>
        <section id="Q02" data-topic="树" data-priority="P1"><h2>遍历</h2>
        <details><summary>答案</summary>前序</details></section></article>""")
        page.goto(base + "/r/study")
        expect(page.locator("select.rating:visible")).to_have_count(1)
        page.click("#clear")
        rating = page.locator("#block-Q02 select.rating")
        with page.expect_response(
            lambda r: r.url.endswith("/ratings") and r.request.method == "POST" and r.ok
        ):
            rating.select_option("partial")
        page.reload()
        page.click('button[data-filter="review"]')
        expect(rating).to_be_visible()
        expect(rating).to_have_value("partial")
        expect(page.locator("#block-Q01")).to_be_hidden()
        page.click("#expand")
        expect(page.locator("#block-Q02 details[open]")).to_be_visible()
        assert page.evaluate("document.body.scrollWidth<=innerWidth")
        daily = root / "mebrew/daily"
        daily.mkdir(parents=True)
        (new / "old-day.html").write_text("""<title>周一</title>
        <meta name="outtray:report" content="1"><meta name="outtray:id" content="first">
        <article><section id="overview"><h2>概览</h2><p><a href="/r/a">12/19</a>
        <a href="http://127.0.0.1:8766/r/b">12/20</a> 12/21</p>
        <p>周一概览</p><p><a href="/r/study">练习材料</a></p></section></article>""")
        (daily / "2026-12-21.ref").write_text("first")
        page.goto(base + "/r/first")
        expect(page.get_by_text("12/20", exact=True)).to_be_hidden()
        expect(page.get_by_text("练习材料")).to_be_visible()
        expect(page.locator("a[rel=next]")).to_have_count(0)
        (daily / "2026-12-22.html").write_text("""<title>周二</title>
        <meta name="outtray:report" content="1"><meta name="outtray:id" content="second">
        <article><section id="overview">新的一天</section></article>""")
        page.reload()
        page.locator("a[rel=next]").first.click()
        expect(page).to_have_url(base + "/r/second")
        page.locator("a[rel=prev]").last.click()
        expect(page).to_have_url(base + "/r/first")
        expect(page.locator("#report h1")).to_have_text("周一")
        assert page.evaluate("document.body.scrollWidth<=innerWidth")
        workdays = root / "mebrew/workdays"
        workdays.mkdir()
        (workdays / "2026-12-21_2026-12-22.html").write_text("""<title>工作日报</title>
        <meta name="outtray:report" content="1"><meta name="outtray:id" content="days">
        <article><section id="day-2026-12-21"><p>周一改动</p></section>
        <section id="day-2026-12-22"><p>周二改动</p></section></article>""")
        weekly = root / "mebrew/weekly"
        weekly.mkdir()
        (weekly / "2026-12-18_2026-12-24.html").write_text("""<title>工作周报</title>
        <meta name="outtray:report" content="1"><meta name="outtray:id" content="week">
        <article><section id="summary"><p>本周工作</p></section></article>""")
        page.goto(base + "/?shelf=daily#workdays")
        expect(page).to_have_url(base + "/?shelf=calendar")
        page.click('[data-day="2026-12-21"]')
        expect(page.locator(".results p")).to_have_text(["周一概览", "周一改动"])
        expect(page.locator(".card[data-kind=workdays]")).to_have_attribute(
            "href", "/r/days#block-day-2026-12-21"
        )
        calendar_link = page.locator('.chronology a[href^="/?shelf=calendar"]').first
        page.locator(".card[data-kind=workdays]").click()
        expect(page).to_have_url(base + "/r/days#block-day-2026-12-21")
        calendar_link.click()
        expect(page.locator("[data-day].selected")).to_have_attribute(
            "data-day", "2026-12-21"
        )
        page.locator(".card[data-kind=daily]").click()
        expect(page).to_have_url(base + "/r/first")
        calendar_link.click()
        expect(page.locator("[data-day].selected")).to_have_attribute(
            "data-day", "2026-12-21"
        )
        page.click('[data-week="2026-12-21"]')
        expect(page.locator(".results p")).to_have_text("本周工作")
        assert page.evaluate("document.body.scrollWidth<=innerWidth")
        page.locator(".card").click()
        expect(page).to_have_url(base + "/r/week")
        calendar_link.click()
        expect(page.locator("[data-week].selected")).to_have_attribute(
            "data-week", "2026-12-21"
        )
        if shutil.which("gio"):
            with patch.dict(os.environ, HOME=str(tmp), XDG_DATA_HOME=str(tmp / "data")):
                verify_deletion(page, base, root, new)
        verify_turn_links(page, base)
        assert not errors, errors
        browser.close()
        server.should_exit = True
        thread.join(3)
        print(
            "Verified empty non-browser response, search, notes, highlight, progress, move, rename, revision, study ratings, review, daily navigation, shared calendar and narrow layout"
        )


def verify_turn_links(page, base):
    page.set_viewport_size({"width": 1280, "height": 780})
    thread = {"id": "root", "title": "示例", "cwd": "/example"}
    turns = [
        {
            "id": key,
            "no": number,
            "title": key,
            "changes": [{"kind": "add", "path": "a.py", "diff": "example"}],
        }
        for key, number in [("later", 5), ("earlier", 2)]
    ]
    page.route(
        "**/api/diff/threads", lambda route: route.fulfill(json={"threads": [thread]})
    )
    page.route(
        "**/api/diff/threads/root",
        lambda route: route.fulfill(json=dict(thread, turns=turns)),
    )
    url = base + "/diff/root"
    page.goto(url)
    expect(page.locator("#turn")).to_have_text("第 5 轮")
    page.click('#turns [data-t="1"]')
    pinned = url + "?turn=earlier"
    expect(page).to_have_url(pinned)
    turns.insert(0, dict(turns[0], id="new", no=6))
    page.reload()
    expect(page.locator("#turn")).to_have_text("第 2 轮")
    page.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=base)
    page.fill("#draft", "请补测试")
    page.press("#draft", "Enter")
    page.click("#refresh")
    expect(page.locator("#turn")).to_have_text("第 2 轮")
    page.click("#copy")
    expect(page.locator("#copy")).to_have_text("已复制")
    message = page.evaluate("navigator.clipboard.readText()")
    assert pinned in message and "请补测试" in message
    page.keyboard.press("]")
    expect(page).to_have_url(url + "?turn=later")
    page.goto(base + "/diff?turn=earlier")
    expect(page.locator("#notice")).to_contain_text("缺少会话 ID")
    page.goto(url + "?turn=gone")
    expect(page.locator("#notice")).to_contain_text("找不到指定轮次")
    expect(page.locator("#turn")).to_be_hidden()
    page.click("#refresh")
    expect(page.locator("#notice")).to_contain_text("找不到指定轮次")
    expect(page).to_have_url(url + "?turn=gone")
    page.get_by_role("button", name="查看最新一轮").click()
    expect(page.locator("#turn")).to_have_text("第 6 轮")
    expect(page).to_have_url(url + "?turn=new")
    print("Verified pinned turn links, refresh, feedback and missing-turn recovery")


def verify_deletion(page, base, root, keep):
    folder = storage.create(root, "first", "临时问答")
    for key, title in [("scratch", "临时回答"), ("extra", "补充材料")]:
        (folder / f"{key}.html").write_text(f"""<title>{title}</title>
        <meta name="outtray:report" content="1"><meta name="outtray:id" content="{key}">
        <article><section id="body">示例内容</section></article>""")
    page.goto(base + "/r/scratch")
    dialog = page.locator("#delete-bundle")
    page.locator("header button[data-bundle]").click()
    expect(dialog).to_contain_text(folder.name)
    expect(dialog).to_contain_text("补充材料")
    expect(page.locator("#bundle-cancel")).to_be_focused()
    page.keyboard.press("Escape")
    expect(dialog).not_to_be_visible()
    assert folder.is_dir()

    page.goto(base + "/?shelf=all")
    page.fill("#search", "临时回答")
    delete = page.locator("button[data-bundle]:visible")
    delete.click()
    expect(dialog).to_contain_text("临时回答")
    (folder / "附件.txt").write_text("新增内容")
    page.click("#bundle-confirm")
    expect(page.locator("#bundle-error")).not_to_be_empty()
    assert folder.is_dir()
    page.click("#bundle-cancel")
    delete.click()
    expect(dialog).to_contain_text("补充材料")
    page.click("#bundle-confirm")
    expect(dialog).not_to_be_visible()
    expect(page.locator("#search")).to_have_value("临时回答")
    expect(page.locator("#no-matches")).to_be_visible()
    page.fill("#search", "")
    expect(page.locator('.card[href="/r/extra"]')).to_have_count(0)
    assert keep.is_dir()
    assert not folder.exists() and not (root / folder.name).is_symlink()
    assert page.request.get(base + "/r/scratch").status == 404
    assert page.request.get(base + "/r/extra").status == 404
    print("Verified cancellation, stale confirmation and whole-folder deletion")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        verify(Path(tmp))
