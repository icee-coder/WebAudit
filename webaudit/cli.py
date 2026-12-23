import argparse
import asyncio
import logging
from collections import Counter
from pathlib import Path

from .config import Config
from .crawler import scan
from .models import LEVELS
from .report import write_report
from .scoring import calculate


def parser():
    p = argparse.ArgumentParser(prog="webaudit", description="Пассивный технический аудит сайта")
    p.add_argument("url", nargs="?", help="Абсолютный HTTP(S) URL")
    p.add_argument("--mode", choices=("quick", "full"), default="quick", help="Режим обхода")
    p.add_argument("--max-pages", type=int, default=20, help="Лимит страниц полного обхода")
    p.add_argument("--max-depth", type=int, default=2, help="Глубина обхода от главной")
    p.add_argument("--concurrency", type=int, default=4, help="Число одновременных запросов")
    p.add_argument("--interval", type=float, default=0.5, help="Минимальный интервал запросов к origin, с")
    p.add_argument("--timeout", type=float, default=12, help="Таймаут сетевой операции, с")
    p.add_argument("--retries", type=int, default=1, help="Повторные попытки")
    p.add_argument("--max-bytes", type=int, default=2_000_000, help="Лимит байтов ответа")
    p.add_argument("--max-resources", type=int, default=150, help="Лимит дополнительных URL")
    p.add_argument("--max-redirects", type=int, default=8, help="Лимит редиректов")
    p.add_argument("--no-robots", action="store_true", help="Не учитывать robots.txt при наличии разрешения")
    p.add_argument("--allow-private", action="store_true", help="Разрешить локальные адреса для доверенных тестов")
    p.add_argument("--browser", action="store_true", help="Включить Playwright Chromium")
    p.add_argument("--browser-channel", choices=("chrome", "msedge"), help="Использовать установленный Chrome или Edge")
    p.add_argument("--format", default="html,json,csv", help="Форматы через запятую")
    p.add_argument("--output", type=Path, default=Path("reports"), help="Каталог отчётов")
    p.add_argument("--verbose", action="store_true", help="Подробное журналирование")
    return p


def main():
    p = parser()
    args = p.parse_args()
    formats = set(s.strip().lower() for s in args.format.split(","))
    if not formats or not formats <= {"html", "json", "csv"}:
        p.error("Поддерживаются html, json, csv")
    try:
        config = Config(mode=args.mode, max_pages=args.max_pages, max_depth=args.max_depth,
            concurrency=args.concurrency, interval=args.interval, timeout=args.timeout,
            retries=args.retries, max_bytes=args.max_bytes, max_resources=args.max_resources,
            max_redirects=args.max_redirects, robots=not args.no_robots, browser=args.browser or bool(args.browser_channel),
            browser_channel=args.browser_channel,
            allow_private=args.allow_private, output=args.output)
    except ValueError as exc:
        p.error(str(exc))
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.WARNING,
                        format="%(levelname)s %(name)s: %(message)s")
    url = args.url or input("Введите URL сайта: ").strip()
    if not url:
        p.error("URL не указан")
    try:
        audit = asyncio.run(scan(url, config, lambda msg: print(f"[WebAudit] {msg}", flush=True)))
    except KeyboardInterrupt:
        print("\nПроверка прервана до получения результатов.")
        return 130
    directory = write_report(audit, config.output, formats)
    scores = calculate(audit)
    counts = Counter(f.severity for f in audit.findings)
    print(f"Оценка: {scores['overall'] if scores['overall'] is not None else 'н/д'}/100")
    print("Замечания: " + ", ".join(f"{level} {counts[level]}" for level in LEVELS))
    print(f"Отчёт: {directory}")
    return 0 if scores["overall"] is not None else 2
