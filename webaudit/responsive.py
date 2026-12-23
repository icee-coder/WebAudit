def inspect_static(audit, url, doc):
    audit.check("Адаптивность")
    if not doc.meta.get("viewport"):
        audit.add("Не задан масштаб для мобильных устройств", "Адаптивность", "Medium", url,
                  "В HTML нет настройки viewport, которая задаёт ширину страницы на телефоне.",
                  "Телефон может показать страницу слишком мелко и уменьшить текст.",
                  "Добавьте в раздел head: <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">.")


def inspect_layout(audit, url, device, metrics):
    audit.check("Адаптивность")
    if metrics["width"] > metrics["viewport"] + 1:
        audit.add("Горизонтальный скролл", "Адаптивность", "Medium", url,
                  f"{device}: ширина {metrics['width']} при viewport {metrics['viewport']}",
                  "Часть содержимого может требовать горизонтальной прокрутки.",
                  "Проверьте фиксированные ширины и адаптивные контейнеры.")
    if metrics["overflow"]:
        audit.add("Элементы за границами экрана", "Адаптивность", "Low", url,
                  f"{device}: {', '.join(metrics['overflow'][:8])}",
                  "Элементы могут быть частично скрыты.", "Проверьте позиционирование и перенос содержимого.")
    audit.check("Доступность")
    if metrics["unnamed"]:
        audit.add("Видимые элементы без имени", "Доступность", "Medium", url,
                  f"{device}: {', '.join(metrics['unnamed'][:8])}",
                  "Интерактивные элементы могут быть непонятны при использовании диктора.",
                  "Проверьте вычисляемые доступные имена и подписи элементов.")
