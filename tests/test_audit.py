import asyncio
import csv
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from webaudit.config import Config
from webaudit.crawler import scan, Robots
from webaudit.document import Document
from webaudit.http import HttpClient, normalize, public_ip, resolve
from webaudit.images import dimensions
from webaudit import security, seo, performance
from webaudit.models import Audit, Response
from webaudit.report import html_report, write_report, csv_cell
from webaudit.scoring import calculate
from webaudit.responsive import inspect_layout
from tests.fixture_site import serve


class Integration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = serve(0)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}/"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def config(self, **kwargs):
        return Config(allow_private=True, interval=0, retries=0, timeout=2, **kwargs)

    def test_quick_detects_real_issues(self):
        result = asyncio.run(scan(self.url, self.config()))
        titles = [f.title for f in result.findings]
        self.assertEqual(len(result.pages), 1)
        for title in ("Нет Meta Description", "Изображение без ALT", "Поле без подписи",
                      "Нет CSP", "Битая ссылка", "Недоступный ресурс",
                      "Некорректный JSON-LD", "Запрет индексации", "Не задан масштаб для мобильных устройств",
                      "Проверьте атрибуты cookie", "Цепочка редиректов ресурса"):
            self.assertIn(title, titles)
        self.assertTrue(any("Цикл перенаправлений" in f.evidence for f in result.findings))
        self.assertFalse(any("session=demo" in f.evidence for f in result.findings))
        self.assertGreater(calculate(result)["overall"], 0)
        self.assertGreater(calculate(result)["skipped"], 0)

    def test_full_depth_duplicates_and_robots(self):
        result = asyncio.run(scan(self.url, self.config(mode="full", max_pages=10, max_depth=1)))
        self.assertTrue(any(f.title == "Дублирующийся Title" for f in result.findings))
        self.assertFalse(any(p["url"].endswith("/blocked") and not p["error"] for p in result.pages))
        self.assertTrue(any("Запрещено robots.txt" in p["error"] for p in result.pages))
        limited = asyncio.run(scan(self.url, self.config(mode="full", max_pages=2)))
        self.assertEqual(len(limited.pages), 2)
        self.assertTrue(any("ограничен" in s for s in limited.limitations))

    def test_redirect_limits_compression_and_size(self):
        async def run():
            client = HttpClient(self.config(max_redirects=1))
            loop = await client.get(self.url + "loop-a")
            chain = await client.get(self.url + "chain")
            gz = await client.get(self.url + "gzip", limit=1024)
            large = await client.get(self.url + "large", limit=1024)
            return loop, chain, gz, large
        loop, chain, gz, large = asyncio.run(run())
        self.assertTrue(loop.error)
        self.assertIn("лимит", chain.error)
        self.assertTrue(gz.truncated)
        self.assertLessEqual(len(gz.body), 1024)
        self.assertTrue(large.truncated)

    def test_timeout_partial_and_private_block(self):
        config = Config(allow_private=True, interval=0, retries=0, timeout=0.15)
        partial = asyncio.run(scan(self.url + "slow", config))
        self.assertIsNone(calculate(partial)["overall"])
        self.assertTrue(partial.pages[0]["error"])
        blocked = asyncio.run(scan(self.url, Config(interval=0, retries=0)))
        self.assertIsNone(calculate(blocked)["overall"])
        self.assertIn("непубличные", blocked.pages[0]["error"])
        partial = asyncio.run(scan(self.url, Config(allow_private=True, interval=0, retries=0,
            timeout=0.15, mode="full", max_pages=10, max_depth=1)))
        self.assertIsNotNone(calculate(partial)["overall"])
        self.assertTrue(any(p["url"].endswith("/slow") and p["error"] for p in partial.pages))

    def test_redirect_scope(self):
        async def run():
            return await HttpClient(self.config()).get(self.url + "escape", scope=self.url.rstrip("/"))
        result = asyncio.run(run())
        self.assertIn("за пределы", result.error)

    def test_exports_and_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            completed = subprocess.run([sys.executable, "-m", "webaudit", self.url,
                "--allow-private", "--interval", "0", "--retries", "0", "--output", tmp],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
            self.assertEqual(completed.returncode, 0, completed.stderr)
            folder = next(Path(tmp).iterdir())
            html = (folder / "report.html").read_text(encoding="utf-8")
            data = json.loads((folder / "report.json").read_text(encoding="utf-8"))
            with (folder / "report.csv").open(encoding="utf-8-sig", newline="") as f:
                rows = list(csv.reader(f))
            self.assertIn("Резюме для заказчика", html)
            self.assertIn("data-severity", html)
            self.assertGreater(len(data["findings"]), 5)
            self.assertEqual(len(rows) - 1, len(data["findings"]))

    def test_browser_missing_is_explicit(self):
        with patch.dict(sys.modules, {"playwright": None, "playwright.async_api": None}):
            result = asyncio.run(scan(self.url, self.config(browser=True, max_resources=0)))
        self.assertTrue(any("Playwright" in x for x in result.limitations))

    @unittest.skipUnless(os.environ.get("WEBAUDIT_TEST_BROWSER"), "Playwright не запрошен")
    def test_real_browser(self):
        result = asyncio.run(scan(self.url + "second", self.config(browser=True,
            browser_channel=os.environ["WEBAUDIT_TEST_BROWSER"], max_resources=0)))
        self.assertEqual(set(result.screenshots), {"Десктоп", "Мобильный"}, result.limitations)
        self.assertIn("data:image/png;base64,", html_report(result))
        async def check_filter():
            from playwright.async_api import async_playwright
            async with async_playwright() as p:
                browser = await p.chromium.launch(channel=os.environ["WEBAUDIT_TEST_BROWSER"], chromium_sandbox=True)
                try:
                    page = await browser.new_page()
                    await page.set_content(html_report(result))
                    await page.select_option("#category", "SEO")
                    return await page.locator("#findings details:visible").count()
                finally:
                    await browser.close()
        self.assertGreater(asyncio.run(check_filter()), 0)


class Unit(unittest.TestCase):
    def test_normalization_and_invalid_urls(self):
        self.assertEqual(normalize("HTTPS://Example.COM:443/a b#fragment"), "https://example.com/a%20b")
        for value in ("file:///tmp/a", "http://u:p@example.com", "http://[bad", "http://x:bad", "http://x/\n"):
            with self.assertRaises(ValueError, msg=value):
                normalize(value)
        self.assertFalse(public_ip("127.0.0.1"))
        self.assertFalse(public_ip("::ffff:127.0.0.1"))
        self.assertFalse(public_ip("169.254.169.254"))
        self.assertFalse(public_ip("64:ff9b::7f00:1"))
        self.assertTrue(public_ip("8.8.8.8"))
        with patch("socket.getaddrinfo", return_value=[(2, 1, 6, "", ("127.0.0.1", 80))]):
            with self.assertRaises(ValueError):
                resolve("example.com", 80, False)
        audit = asyncio.run(scan("not a url", Config()))
        self.assertIsNone(calculate(audit)["overall"])

    def test_document_and_layout(self):
        doc = Document("https://example.com/path/")
        doc.feed('<html lang="ru"><title>Title</title><label>Имя<input></label>'
                 '<img alt="" src="a.png" srcset="b.png 2x"><h1>Заголовок</h1></html>')
        self.assertEqual(doc.title, "Title")
        self.assertTrue(doc.controls[0][1])
        self.assertEqual(len(doc.resources), 2)
        audit = Audit("https://example.com", "now", {})
        inspect_layout(audit, audit.url, "Мобильный",
                       {"width": 500, "viewport": 390, "overflow": ["div"], "unnamed": ["button"]})
        self.assertEqual(len(audit.findings), 3)

    def test_escaping_and_score(self):
        audit = Audit("https://example.com/<script>", "now", {})
        audit.pages.append({"title": "ok"})
        audit.check("SEO", 10, 5)
        audit.add('<img src=x onerror=alert(1)>', "SEO", "High", audit.url,
                  "=1+1", "impact", "fix")
        html = html_report(audit)
        self.assertNotIn("<img src=x", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertEqual(calculate(audit)["categories"]["SEO"]["score"], 95)
        self.assertIsNone(calculate(audit)["categories"]["Техника"]["score"])
        self.assertEqual(csv_cell(" =1+1"), "' =1+1")
        with tempfile.TemporaryDirectory() as tmp:
            folder = write_report(audit, tmp, {"csv"})
            self.assertIn("'=1+1", (folder / "report.csv").read_text(encoding="utf-8-sig"))

    def test_config_validation(self):
        for kwargs in ({"concurrency": 0}, {"timeout": 0}, {"max_pages": 0}, {"interval": -1}):
            with self.assertRaises(ValueError):
                Config(**kwargs)

    def test_security_seo_and_image_evidence(self):
        audit = Audit("https://example.com/", "now", {})
        response = Response(audit.url, 200, [("Set-Cookie", "session=secret; Secure")],
                            certificate_days=12)
        security.inspect(audit, response)
        self.assertTrue(any(f.title == "Скорое истечение сертификата" for f in audit.findings))
        self.assertFalse(any("secret" in f.evidence for f in audit.findings))
        seo.inspect_site_file(audit, audit.url, "robots.txt",
                              Response(audit.url, 200, body=b"<html>error</html>"))
        self.assertTrue(any("robots.txt получен HTML" in f.title for f in audit.findings))
        png = bytes.fromhex("89504e470d0a1a0a0000000d494844520000078000000438")
        self.assertEqual(dimensions(png), (1920, 1080))
        performance.inspect_resource(audit, audit.url, "https://example.com/image.png", "image",
                                     Response(audit.url, 200, body=png), 300)
        self.assertTrue(any("значительно шире" in f.title for f in audit.findings))


if __name__ == "__main__":
    unittest.main()
