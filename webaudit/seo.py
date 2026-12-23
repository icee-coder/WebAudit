import json
import re
from urllib.parse import urlsplit


def inspect(audit, url, doc, response):
    def issue(title, level, evidence, impact, fix):
        audit.add(title, "SEO", level, url, evidence, impact, fix)

    audit.check("SEO")
    if not doc.title:
        issue("Нет Title", "Medium", "Пустой или отсутствует <title>",
              "Поисковой системе сложнее выбрать заголовок результата.", "Добавьте уникальный содержательный title.")
    elif len(doc.title) > 65:
        issue("Длинный Title", "Low", f"{len(doc.title)} символов",
              "Заголовок может обрезаться в выдаче.", "Сократите формулировку, сохранив ключевой смысл.")
    audit.check("SEO")
    description = (doc.meta.get("description") or [""])[0].strip()
    if not description:
        issue("Нет Meta Description", "Low", "Описание отсутствует или пусто",
              "Поисковая система может выбрать фрагмент текста самостоятельно.", "Добавьте краткое уникальное описание страницы.")
    elif len(description) > 170 or len(description) < 50:
        issue("Необычная длина Description", "Info", f"{len(description)} символов",
              "Длина может влиять на отображение сниппета.", "Проверьте полноту и читаемость описания.")
    audit.check("SEO")
    levels = [int(h[1]) for h, _ in doc.headings]
    if levels.count(1) != 1:
        issue("Количество H1", "Low", f"H1: {levels.count(1)}",
              "Основная тема страницы может быть неочевидна.", "Выделите основную тему ясным заголовком H1.")
    if any(b > a + 1 for a, b in zip(levels, levels[1:])):
        issue("Пропуск уровня заголовка", "Info", str(levels),
              "Иерархия документа может быть менее понятной.", "Проверьте последовательность H1–H6.")
    audit.check("SEO")
    if not doc.canonical or not doc.canonical[0]:
        issue("Нет canonical", "Info", "rel=canonical не найден",
              "При наличии дублей выбор основного URL может быть неоднозначным.",
              "Если существуют дубли, укажите предпочтительный абсолютный URL.")
    elif len(doc.canonical) > 1:
        issue("Несколько canonical", "Medium", str(doc.canonical),
              "Сигналы о предпочтительном URL могут противоречить друг другу.", "Оставьте один корректный canonical.")
    elif doc.canonical:
        try:
            canonical = urlsplit(doc.canonical[0])
            invalid = canonical.scheme not in ("http", "https") or not canonical.hostname
        except ValueError:
            invalid = True
        if invalid:
            issue("Относительный или некорректный canonical", "Info", doc.canonical[0],
                  "Абсолютный адрес снижает неоднозначность обработки.",
                  "Укажите предпочтительный абсолютный HTTP(S) URL.")
    audit.check("SEO")
    directives = ",".join(doc.meta.get("robots", []) + doc.meta.get("googlebot", [])) + "," + response.header("x-robots-tag")
    if re.search(r"\b(noindex|none)\b", directives, re.I):
        issue("Запрет индексации", "Info", directives, "Страница может исключаться из поиска.",
              "Убедитесь, что запрет соответствует назначению страницы.")
    audit.check("SEO")
    if not doc.meta.get("og:title") or not doc.meta.get("og:description"):
        issue("Неполные Open Graph", "Info", "Нет og:title или og:description",
              "Предпросмотр ссылки в соцсетях может быть неполным.", "Добавьте подходящие Open Graph метаданные.")
    audit.check("SEO")
    for raw in doc.jsonld:
        try:
            data = json.loads(raw)
            if not isinstance(data, (dict, list)):
                raise ValueError("Ожидается объект или массив")
        except (ValueError, RecursionError) as exc:
            issue("Некорректный JSON-LD", "Medium", str(exc),
                  "Роботы могут не прочитать структурированные данные.", "Исправьте синтаксис JSON-LD и проверьте схему.")
    return doc.title.strip().casefold(), description.casefold()


def duplicates(audit, records):
    for index, name in enumerate(("Title", "Description")):
        groups = {}
        for url, values in records:
            if values[index]:
                groups.setdefault(values[index], []).append(url)
        for urls in groups.values():
            if len(urls) > 1:
                for url in urls:
                    audit.add(f"Дублирующийся {name}", "SEO", "Low", url, ", ".join(urls[:10]),
                              "Похожие метаданные затрудняют различение страниц.",
                              "Подготовьте уникальные метаданные для самостоятельных страниц.")


def inspect_site_file(audit, root, name, response):
    audit.check("SEO", int(not response.error), int(bool(response.error)))
    if response.error:
        return
    if response.status >= 400:
        audit.add(f"{name} недоступен", "SEO", "Info", root, f"HTTP {response.status}",
                  "Поисковые роботы могут не получить дополнительные указания.",
                  f"Проверьте необходимость и доступность {name}.")
    elif name == "robots.txt" and response.text().lstrip().lower().startswith(("<!doctype html", "<html")):
        audit.add("Вместо robots.txt получен HTML", "SEO", "Medium", root, "Ответ содержит HTML",
                  "Роботы могут не получить правила обхода.", "Настройте отдельный текстовый файл robots.txt.")
    elif name == "sitemap.xml":
        import xml.etree.ElementTree as ET
        try:
            tag = ET.fromstring(response.body).tag.split("}")[-1]
            if tag not in ("urlset", "sitemapindex"):
                raise ValueError(f"Корневой элемент {tag}")
        except (ET.ParseError, ValueError) as exc:
            audit.add("Некорректный sitemap.xml", "SEO", "Medium", root, str(exc),
                      "Карта сайта может не обрабатываться.", "Исправьте XML и проверьте структуру карты сайта.")
