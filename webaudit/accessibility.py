def inspect(audit, url, doc):
    def issue(title, level, evidence, impact, fix):
        audit.add(title, "Доступность", level, url, evidence, impact, fix)

    audit.check("Доступность")
    if not doc.lang:
        issue("Не указан язык страницы", "Medium", "В теге html не указан язык страницы (атрибут lang).",
              "Экранный диктор может выбрать неверное произношение.", "Укажите язык документа в атрибуте lang.")
    audit.check("Доступность")
    if "main" not in doc.tags:
        issue("Нет основного ориентира", "Low", "Элемент main отсутствует",
              "Навигация по областям страницы может быть неудобной.", "Обозначьте основное содержимое элементом main.")
    for image in doc.images:
        audit.check("Доступность")
        if "alt" not in image:
            issue("Изображение без ALT", "Medium", image.get("src", "img без src"),
                  "Смысл изображения может быть недоступен экранному диктору.",
                  "Добавьте содержательный alt или alt=\"\" для декоративного изображения.")
    for attrs, wrapped in doc.controls:
        audit.check("Доступность")
        labelled = (wrapped or attrs.get("id") in doc.labels or bool(attrs.get("aria-label"))
                    or any(i in doc.ids for i in attrs.get("aria-labelledby", "").split()))
        if not labelled:
            issue("Поле без подписи", "Medium", f"{attrs.get('name', '')} id={attrs.get('id', '')}",
                  "Назначение поля может быть неясно пользователям диктора.",
                  "Свяжите label с полем через for/id или задайте доступное имя.")
    for attrs, text in doc.buttons:
        audit.check("Доступность")
        if not (text or attrs.get("aria-label") or attrs.get("aria-labelledby") or attrs.get("title")):
            issue("Кнопка без доступного имени", "Medium", attrs.get("id", "button"),
                  "Назначение кнопки может быть непонятно.", "Добавьте текст или aria-label.")
