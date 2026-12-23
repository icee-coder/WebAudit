def inspect_page(audit, response):
    audit.check("Техника")
    if response.error:
        audit.add("Страница недоступна", "Техника", "High", response.url, response.error,
                  "Содержимое страницы не удалось проверить.",
                  "Проверьте доступность сервера, DNS и настройки TLS.")
    elif response.status >= 400:
        audit.add("Ошибка HTTP", "Техника", "High" if response.status >= 500 else "Medium",
                  response.url, f"HTTP {response.status}", "Посетители могут не получить страницу.",
                  "Проверьте маршрут и серверные журналы; восстановите страницу или настройте корректный редирект.")
    if response.redirects:
        audit.check("Техника")
        if len(response.redirects) > 1 or response.error:
            audit.add("Цепочка перенаправлений", "Техника", "Medium", response.url,
                      " → ".join(response.redirects + [response.url]),
                      "Дополнительные переходы увеличивают задержку или мешают открытию.",
                      "Направьте исходный адрес сразу на конечный URL и устраните циклы.")


def inspect_document(audit, url, doc):
    if url.startswith("https:"):
        insecure = list(dict.fromkeys(u for u, _ in doc.resources if u.startswith("http:")))
        audit.check("Техника")
        if insecure:
            audit.add("Смешанный контент", "Техника", "High", url, ", ".join(insecure[:10]),
                      "Браузер может блокировать ресурсы или обновлять их адреса.",
                      "Используйте HTTPS для всех ресурсов и проверьте их доступность.")


def inspect_resource(audit, page, target, kind, result):
    audit.check("Техника")
    if result.error.startswith(("Запрещено robots.txt", "robots.txt недоступен", "robots.txt:")):
        audit.check("Техника", 0, 1)
        return
    if result.error or result.status >= 400:
        audit.add("Недоступный ресурс" if kind != "ссылка" else "Битая ссылка", "Техника",
                  "High" if kind in ("script", "css") else "Medium", page,
                  f"{target} — {result.error or 'HTTP ' + str(result.status)}",
                  "Переход или загрузка ресурса могут завершиться ошибкой.",
                  "Исправьте адрес, восстановите файл или удалите устаревшую ссылку.")
    elif kind in ("image", "css", "script") and "text/html" in result.header("content-type").lower():
        audit.add("Вместо ресурса получен HTML", "Техника", "Medium", page,
                  f"{target} — HTTP {result.status}, Content-Type: text/html",
                  "Браузер может не распознать ожидаемый файл.",
                  "Проверьте путь, маршрутизацию и MIME-тип ресурса.")
    if len(result.redirects) > 1:
        audit.add("Цепочка редиректов ресурса", "Техника", "Low", page,
                  " → ".join(result.redirects + [result.url]), "Лишние запросы увеличивают задержку.",
                  "Обновите ссылку на конечный адрес.")
