"""Regenerate the example from the synthetic local fixture."""
import asyncio
import threading
from pathlib import Path

from webaudit.config import Config
from webaudit.crawler import scan
from webaudit.report import html_report
from .fixture_site import serve


def main():
    with serve(8765) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            result = asyncio.run(scan("http://127.0.0.1:8765/", Config(
                mode="full", max_pages=3, max_depth=1, allow_private=True,
                interval=0, retries=0, timeout=0.5)))
            result.limitations.insert(0, "Демонстрационный отчёт по синтетическому локальному стенду.")
            target = Path(__file__).resolve().parents[1] / "examples" / "demo.html"
            target.parent.mkdir(exist_ok=True)
            target.write_text(html_report(result), encoding="utf-8")
            print(target)
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    main()
