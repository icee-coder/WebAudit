from .models import CATEGORIES

WEIGHTS = {"Critical": 25, "High": 12, "Medium": 5, "Low": 2, "Info": 0}


def calculate(audit):
    categories = {}
    for category in CATEGORIES:
        check = audit.checks.get(category, {})
        completed, skipped = check.get("completed", 0), check.get("skipped", 0)
        penalty = sum(WEIGHTS[f.severity] for f in audit.findings if f.category == category)
        score = max(0, 100 - round(4 * penalty / completed)) if completed else None
        categories[category] = {"score": score, "completed": completed, "skipped": skipped}
    scores = [v["score"] for v in categories.values() if v["score"] is not None]
    has_html = any("title" in p for p in audit.pages)
    overall = round(sum(scores) / len(scores)) if scores and has_html else None
    return {"overall": overall, "categories": categories,
            "completed": sum(v["completed"] for v in categories.values()),
            "skipped": sum(v["skipped"] for v in categories.values())}
