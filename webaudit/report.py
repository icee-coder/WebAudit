import csv
import json
from collections import Counter
from datetime import datetime, timezone
from html import escape
from importlib.resources import files
from pathlib import Path
from string import Template
from uuid import uuid4

from .models import CATEGORIES, LEVELS
from .scoring import calculate

COLORS = {"Critical": "#9f2437", "High": "#b64c16", "Medium": "#89620a",
          "Low": "#27669b", "Info": "#536476"}
LABELS = {"Critical": "Критические", "High": "Серьёзные", "Medium": "Средние",
          "Low": "Незначительные", "Info": "Информация"}


def e(value):
    return escape(str(value), quote=True)


def html_report(audit):
    score = calculate(audit)
    counts = Counter(f.severity for f in audit.findings)
    total = len(audit.findings)
    categories = []
    for name, item in score["categories"].items():
        value = item["score"]
        display = "—" if value is None else str(value)
        categories.append(f'<div class="tile"><b>{e(name)}</b><div class="number">{display}</div>'
                          f'<div class="bar"><div class="fill" style="width:{value or 0}%"></div></div>'
                          f'<small>Выполнено {item["completed"]}, пропущено {item["skipped"]}</small></div>')
    distribution = "".join(
        f'<div style="width:{counts[level]/total*100:.2f}%;background:{COLORS[level]}"></div>'
        for level in LEVELS if total and counts[level])
    legend = "".join(f'<span><i class="dot" style="background:{COLORS[l]}"></i>{LABELS[l]} {counts[l]}</span>'
                     for l in LEVELS)
    options = "".join(f'<option value="{e(c)}">{e(c)}</option>' for c in CATEGORIES)
    levels = "".join(f'<option value="{l}">{LABELS[l]}</option>' for l in LEVELS)
    findings = []
    for f in sorted(audit.findings, key=lambda item: LEVELS.index(item.severity)):
        findings.append(
            f'<details data-category="{e(f.category)}" data-severity="{e(f.severity)}">'
            f'<summary><span class="badge" style="background:{COLORS[f.severity]}">{e(f.severity)}</span>'
            f'{e(f.title)} · {e(f.category)}</summary><div class="detail">'
            f'<b>Страница</b><p>{e(f.url)}</p><b>Что обнаружено</b><p>{e(f.evidence)}</p>'
            f'<b>Почему это важно</b><p>{e(f.impact)}</p><b>Что сделать</b><p>{e(f.recommendation)}</p></div></details>')
    priority = [f for f in audit.findings if f.severity in ("Critical", "High")]
    priority.sort(key=lambda f: LEVELS.index(f.severity))
    priority_html = ("<ul>" + "".join(f'<li><b>{e(f.title)}</b> — {e(f.url)}</li>' for f in priority[:20]) + "</ul>"
                     if priority else "<p>Критических и серьёзных замечаний в выполненных проверках нет.</p>")
    successful = sum("title" in p for p in audit.pages)
    if successful:
        summary = (f"Проверено HTML-страниц: {successful}. Найдено замечаний: {total}, "
                   f"из них критических и серьёзных: {len(priority)}. "
                   "Рекомендуется начать с приоритетных замечаний и подтвердить изменения повторным аудитом.")
    else:
        summary = "HTML-страницы проверить не удалось. Оценка сайта недоступна. Проверьте причины в подробных результатах."
    completed, skipped = score["completed"], score["skipped"]
    coverage = (f"Выполнено проверок: {completed}. Пропущено: {skipped}. "
                f"Дополнительных URL проверено: {audit.resources_checked}.")
    screenshots = ""
    if audit.screenshots:
        screenshots = '<section class="panel"><h2>Скриншоты</h2>' + "".join(
            f'<h3>{e(name)}</h3><img alt="{e(name)}" src="data:image/png;base64,{data}">'
            for name, data in audit.screenshots.items()) + "</section>"
    template = Template(files("webaudit").joinpath("templates/report.html").read_text(encoding="utf-8"))
    return template.substitute(site=e(audit.url), date=e(audit.started.replace("+00:00", "")),
        score=("—" if score["overall"] is None else f'{score["overall"]}<small> / 100</small>'),
        summary=e(summary), coverage=e(coverage), distribution=distribution, legend=legend,
        categories="".join(categories), priority=priority_html, options=options, levels=levels,
        findings="".join(findings) or "<p>Замечаний нет.</p>", screenshots=screenshots,
        limitations="".join(f"<li>{e(x)}</li>" for x in audit.limitations))


def csv_cell(value):
    text = str(value)
    if text.lstrip().startswith(("=", "+", "-", "@")) or text.startswith(("\t", "\r", "\n")):
        return "'" + text
    return text


def write_report(audit, output, formats):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    directory = output / f"audit-{stamp}-{uuid4().hex[:8]}"
    directory.mkdir()
    if "html" in formats:
        (directory / "report.html").write_text(html_report(audit), encoding="utf-8")
    if "json" in formats:
        data = audit.to_dict()
        data["scores"] = calculate(audit)
        (directory / "report.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    if "csv" in formats:
        with (directory / "report.csv").open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(("Название", "Категория", "Важность", "URL", "Что обнаружено", "Почему это важно", "Что сделать"))
            for f in audit.findings:
                writer.writerow([csv_cell(v) for v in (f.title, f.category, f.severity, f.url,
                                 f.evidence, f.impact, f.recommendation)])
    return directory.resolve()
