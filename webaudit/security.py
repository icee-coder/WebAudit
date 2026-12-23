def inspect(audit, response):
    url = response.url
    https = url.startswith("https://")
    audit.check("Безопасность")
    if not https:
        audit.add("Нет HTTPS", "Безопасность", "High", url, "Страница открыта по HTTP",
                  "Передаваемые данные могут быть перехвачены.", "Настройте TLS и редирект HTTP на HTTPS.")
    if https:
        audit.check("Безопасность", int(response.certificate_days is not None),
                    int(response.certificate_days is None))
        if response.certificate_days is not None and response.certificate_days < 30:
            audit.add("Скорое истечение сертификата", "Безопасность", "High", url,
                      f"Осталось {response.certificate_days} дн.", "После истечения браузеры покажут предупреждение.",
                      "Проверьте автоматическое продление сертификата.")
    headers = {
        "content-security-policy": ("CSP", "Без CSP браузер не получает ограничений источников скриптов и другого содержимого. "
                                    "При наличии XSS это может увеличить последствия атаки. Само отсутствие CSP не доказывает уязвимость.",
                                    "Проверьте совместимость политики в режиме Content-Security-Policy-Report-Only, затем включите её."),
        "x-frame-options": ("X-Frame-Options", "Без X-Frame-Options и frame-ancestors возможно нежелательное встраивание страницы.",
                            "Настройте frame-ancestors в CSP или X-Frame-Options."),
        "x-content-type-options": ("X-Content-Type-Options", "Без nosniff браузер в некоторых случаях может неверно определить тип содержимого.",
                                   "Установите nosniff."),
        "referrer-policy": ("Referrer-Policy", "Без явной политики браузер применяет свои правила передачи Referer.",
                            "Настройте подходящую политику Referrer-Policy."),
        "permissions-policy": ("Permissions-Policy", "Без явной политики доступ к возможностям браузера определяется правилами по умолчанию.",
                               "Отключите ненужные возможности через Permissions-Policy."),
    }
    if https:
        headers["strict-transport-security"] = ("HSTS", "Без HSTS браузер может начать повторное посещение по HTTP, если политика ещё не сохранена.",
                                               "Настройте HSTS после проверки всех HTTPS-маршрутов.")
    for name, (label, impact, fix) in headers.items():
        audit.check("Безопасность")
        if name == "x-frame-options" and "frame-ancestors" in response.header("content-security-policy").lower():
            continue
        if not response.header(name):
            audit.add(f"Нет {label}", "Безопасность", "Medium" if label == "CSP" else "Low",
                      url, f"Заголовок {name} отсутствует", impact, fix)
    cookies = [v for k, v in response.headers if k.lower() == "set-cookie"]
    audit.check("Безопасность", int(bool(cookies)), int(not cookies))
    for cookie in cookies:
        parts = cookie.split(";")
        name = parts[0].split("=", 1)[0].strip()
        attrs = {part.strip().split("=", 1)[0].lower() for part in parts[1:]}
        missing = [a for a in ("httponly", "samesite") if a not in attrs]
        if https and "secure" not in attrs:
            missing.append("secure")
        if missing:
            audit.add("Проверьте атрибуты cookie", "Безопасность", "Low", url,
                      f"Cookie {name}: нет {', '.join(missing)}",
                      "Защита cookie зависит от назначения и настроек.",
                      "Для чувствительных cookie используйте Secure, HttpOnly и подходящий SameSite.")
