def inspect(audit, response, doc):
    url = response.url
    audit.check("Производительность")
    if response.ttfb > 1:
        audit.add("Высокий TTFB", "Производительность", "Medium", url,
                  f"TTFB {response.ttfb:.2f} с в одном запросе",
                  "Начало загрузки может задерживаться.", "Повторите замеры и изучите время обработки запроса на сервере.")
    audit.check("Производительность")
    if not response.header("content-encoding"):
        audit.add("Ответ без сжатия", "Производительность", "Info", url,
                  f"HTML {len(response.body)} байт; Content-Encoding отсутствует",
                  "Сжатие может уменьшить объём передачи HTML.", "Проверьте gzip или Brotli на сервере/CDN.")
    audit.check("Производительность")
    if not response.header("cache-control") and not response.header("expires"):
        audit.add("Нет явной политики кеширования", "Производительность", "Info", url,
                  "Cache-Control и Expires отсутствуют", "Повторные загрузки могут быть менее эффективными.",
                  "Настройте кеширование с учётом персонализации и срока обновления страницы.")
    audit.check("Производительность")
    if len(response.body) > 500_000:
        audit.add("Большой HTML", "Производительность", "Low", url, f"{len(response.body)} байт",
                  "Увеличивается объём обработки страницы.", "Проверьте избыточную разметку и встроенные данные.")


def inspect_resource(audit, page, target, kind, result, declared_width=None):
    if result.error or result.status >= 400:
        return
    audit.check("Производительность")
    length = result.header("content-length")
    size = int(length) if length.isdigit() else result.wire_bytes
    threshold = 500_000 if kind == "image" else 1_000_000
    if size > threshold:
        audit.add("Тяжёлое изображение" if kind == "image" else "Тяжёлый ресурс",
                  "Производительность", "Low", page, f"{target} — {size} байт",
                  "Объём ресурса может замедлить загрузку.",
                  "Проверьте размеры и формат изображения, адаптивные версии или разделение файла.")
    if kind == "image":
        from .images import dimensions
        dims = dimensions(result.body)
        if dims and declared_width and dims[0] > declared_width * 2:
            audit.add("Изображение значительно шире заданного", "Производительность", "Low", page,
                      f"{target} — {dims[0]}×{dims[1]} px, width={declared_width}",
                      "Возможно, передаются лишние пиксели. Отображаемый размер может меняться через CSS.",
                      "Проверьте размеры на разных экранах и настройте srcset/sizes.")
        if result.body.startswith(b"BM"):
            audit.add("Изображение BMP", "Производительность", "Low", page, target,
                      "Файл может занимать больше места, чем современные форматы.",
                      "Рассмотрите WebP, AVIF или подходящий сжатый формат.")
    if kind in ("image", "css", "script") and not result.header("cache-control") and not result.header("expires"):
        audit.add("Нет явного кеширования ресурса", "Производительность", "Info", page, target,
                  "Повторная загрузка ресурса может потребовать обращения к серверу.",
                  "Настройте Cache-Control для статических файлов с версионированием.")
