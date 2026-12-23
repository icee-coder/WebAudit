import asyncio
from collections import deque
from dataclasses import asdict
from datetime import datetime, timezone
from urllib.robotparser import RobotFileParser

from . import accessibility, performance, responsive, security, seo, technical
from .document import Document
from .http import HttpClient, USER_AGENT, normalize, origin
from .models import Audit, CATEGORIES


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Robots:
    def __init__(self, client):
        self.client = client
        self.cache = {}
        self.locks = {}

    async def load(self, site):
        async with self.locks.setdefault(site, asyncio.Lock()):
            if site not in self.cache:
                result = await self.client.get(site + "/robots.txt", limit=512_000, respect_robots=False)
                parser = RobotFileParser()
                if result.error or result.status >= 500 or result.status in (401, 403, 429):
                    parser.disallow_all = True
                elif result.status >= 400:
                    parser.allow_all = True
                else:
                    parser.parse(result.text().splitlines())
                delay = parser.crawl_delay(USER_AGENT) or 0
                rate = parser.request_rate(USER_AGENT)
                if rate and rate.requests > 0:
                    delay = max(delay, rate.seconds / rate.requests)
                if delay > 60:
                    parser.disallow_all = True
                else:
                    self.client.delays[site] = delay
                self.cache[site] = (parser, result)
            return self.cache[site]

    async def allowed(self, url):
        parser, _ = await self.load(origin(url))
        return parser.can_fetch(USER_AGENT, url)


async def scan(url, config, progress=lambda message: None):
    settings = asdict(config)
    settings["output"] = str(settings["output"])
    audit = Audit(str(url), now(), settings)
    for category in CATEGORIES:
        audit.check(category, 0, 0)
    try:
        root = normalize(url)
    except ValueError as exc:
        audit.add("Некорректный URL", "Техника", "High", str(url), str(exc),
                  "Проверка не запущена.", "Укажите абсолютный HTTP или HTTPS URL.")
        audit.check("Техника", 0, 1)
        audit.finished = now()
        return audit
    audit.url = root
    client = HttpClient(config)
    robots = Robots(client)
    if config.robots:
        client.robots = robots
    queue = deque([(root, 0)])
    scheduled = {root}
    responses = {}
    candidates = {}
    image_widths = {}
    records = []
    site = None
    maximum = 1 if config.mode == "quick" else config.max_pages
    attempted = 0
    omitted = 0
    page_limit = False
    depth_limit = False
    progress("Проверка страниц")
    try:
        while queue and attempted < maximum:
            batch = []
            count = min(config.concurrency if site else 1, maximum - attempted, len(queue))
            for _ in range(count):
                batch.append(queue.popleft())
            results = await asyncio.gather(*(client.get(u, scope=site) for u, _ in batch))
            for (requested, depth), response in zip(batch, results):
                attempted += 1
                responses[requested] = response
                responses.setdefault(response.url, response)
                if site is None and not response.error:
                    site = origin(response.url)
                    audit.url = response.url
                technical.inspect_page(audit, response)
                page = {"url": requested, "final_url": response.url, "status": response.status,
                        "ttfb_ms": round(response.ttfb * 1000), "elapsed_ms": round(response.elapsed * 1000),
                        "html_bytes": len(response.body), "wire_bytes": response.wire_bytes,
                        "redirects": response.redirects, "error": response.error}
                audit.pages.append(page)
                if response.error or response.status >= 400:
                    for category in CATEGORIES[1:]:
                        audit.check(category, 0, 1)
                    if "CERTIFICATE_VERIFY_FAILED" in response.error:
                        audit.add("Ошибка проверки TLS", "Безопасность", "High", requested, response.error,
                                  "Защищённое соединение не установлено.", "Проверьте цепочку и срок действия сертификата.")
                    continue
                content_type = response.header("content-type").lower()
                if content_type and "html" not in content_type and "xhtml" not in content_type:
                    audit.limitations.append(f"Не HTML: {response.url}")
                    continue
                if response.truncated:
                    audit.limitations.append(f"HTML обрезан по лимиту: {response.url}")
                doc = Document(response.url)
                try:
                    doc.feed(response.text())
                    doc.close()
                except (ValueError, RecursionError) as exc:
                    audit.limitations.append(f"Ошибка разбора {response.url}: {exc}")
                    continue
                page["title"] = doc.title
                technical.inspect_document(audit, response.url, doc)
                records.append((response.url, seo.inspect(audit, response.url, doc, response)))
                security.inspect(audit, response)
                performance.inspect(audit, response, doc)
                accessibility.inspect(audit, response.url, doc)
                responsive.inspect_static(audit, response.url, doc)
                for image in doc.images:
                    target = doc.url(image.get("src") or image.get("data-src"))
                    width = image.get("width", "")
                    if (target and len(image_widths) < config.max_resources and width.isdigit()
                            and len(width) < 6 and 0 < int(width) < 100000):
                        image_widths.setdefault(target, int(width))
                for target, kind in doc.resources + [(u, "ссылка") for u in doc.links]:
                    if target not in candidates:
                        if len(candidates) < config.max_resources + maximum:
                            candidates[target] = (response.url, kind)
                        else:
                            omitted += 1
                if config.mode == "full" and depth < config.max_depth and site:
                    for target in doc.links:
                        if origin(target) == site and target not in scheduled:
                            if len(scheduled) < maximum:
                                scheduled.add(target)
                                queue.append((target, depth + 1))
                            else:
                                page_limit = True
                elif config.mode == "full" and depth >= config.max_depth:
                    depth_limit = True
                progress(f"Страницы: {attempted}/{maximum}")
        if queue or page_limit:
            audit.limitations.append("Обход ограничен количеством страниц.")
        if depth_limit:
            audit.limitations.append("Достигнут заданный предел глубины обхода.")
        seo.duplicates(audit, records)
        if site:
            progress("Проверка robots.txt и sitemap.xml")
            if config.robots:
                _, robot_response = await robots.load(site)
            else:
                robot_response = await client.get(site + "/robots.txt", respect_robots=False)
            seo.inspect_site_file(audit, site, "robots.txt", robot_response)
            sitemap = await client.get(site + "/sitemap.xml")
            seo.inspect_site_file(audit, site, "sitemap.xml", sitemap)
        targets = [(u, p, k) for u, (p, k) in candidates.items() if u not in responses]
        if len(targets) > config.max_resources or omitted:
            audit.check("Техника", 0, max(0, len(targets) - config.max_resources) + omitted)
            audit.limitations.append(f"Проверено не более {config.max_resources} дополнительных ссылок и ресурсов.")
        targets = targets[:config.max_resources]
        progress(f"Проверка ссылок и ресурсов: {len(targets)}")
        for i in range(0, len(targets), config.concurrency):
            batch = targets[i:i+config.concurrency]
            results = await asyncio.gather(*(client.get(u, limit=min(config.max_bytes, 1_000_000)) for u, _, _ in batch))
            for (target, page, kind), result in zip(batch, results):
                audit.resources_checked += 1
                technical.inspect_resource(audit, page, target, kind, result)
                if kind != "ссылка":
                    performance.inspect_resource(audit, page, target, kind, result, image_widths.get(target))
        if config.browser and site:
            progress("Браузерная проверка")
            from .browser import inspect
            await inspect(audit, audit.url, client)
    except asyncio.CancelledError:
        audit.limitations.append("Проверка прервана. Отчёт содержит частичные результаты.")
    finally:
        audit.finished = now()
    if not config.browser:
        audit.check("Адаптивность", 0, 2)
        audit.check("Доступность", 0, 2)
        audit.limitations.append("Браузерный режим выключен. Динамическая разметка и визуальная адаптивность не проверялись.")
    audit.limitations.append("Проверка пассивная. SEO и доступность оцениваются эвристически; ранжирование и соответствие WCAG не гарантируются.")
    audit.limitations.append("TTFB — одиночный лабораторный замер HTTP-клиента, без полевых Core Web Vitals.")
    return audit
