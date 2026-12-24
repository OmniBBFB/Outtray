"""Run from the repository with uv run python -m tools.browser_smoke."""

import os
import shutil
import socket
import tempfile
import threading
from pathlib import Path

import uvicorn
from playwright.sync_api import expect, sync_playwright

from outtray import storage
from outtray.cli import application, link


def verify(tmp):
    os.environ.update(
        XDG_STATE_HOME=str(tmp / "state"), XDG_CONFIG_HOME=str(tmp / "config")
    )
    root = tmp / "outputs"
    folder = storage.create(root, "first", "sample")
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
        new = storage.move(
            root, (folder / ".outtray-id").read_text().strip(), "second", folder.name
        )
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
        assert not errors, errors
        browser.close()
        server.should_exit = True
        thread.join(3)
        print(
            "Verified empty non-browser response, search, notes, highlight, progress, move, rename, revision, study ratings, review and narrow layout"
        )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        verify(Path(tmp))
