from dataclasses import dataclass, field, asdict
from typing import Any

LEVELS = ("Critical", "High", "Medium", "Low", "Info")
CATEGORIES = ("Техника", "SEO", "Производительность", "Безопасность", "Доступность", "Адаптивность")


@dataclass
class Finding:
    title: str
    category: str
    severity: str
    url: str
    evidence: str
    impact: str
    recommendation: str


@dataclass
class Response:
    url: str
    status: int = 0
    headers: list[tuple[str, str]] = field(default_factory=list)
    body: bytes = b""
    elapsed: float = 0
    ttfb: float = 0
    redirects: list[str] = field(default_factory=list)
    error: str = ""
    certificate_days: int | None = None
    truncated: bool = False
    wire_bytes: int = 0

    def header(self, name: str) -> str:
        return ", ".join(v for k, v in self.headers if k.lower() == name.lower())

    def text(self) -> str:
        import re
        match = re.search(r"charset\s*=\s*[\'\" ]*([^;\s\'\" ]+)", self.header("content-type"), re.I)
        encoding = match.group(1) if match else "utf-8"
        try:
            return self.body.decode(encoding, errors="replace")
        except LookupError:
            return self.body.decode("utf-8", errors="replace")


@dataclass
class Audit:
    url: str
    started: str
    config: dict[str, Any]
    findings: list[Finding] = field(default_factory=list)
    pages: list[dict] = field(default_factory=list)
    checks: dict[str, dict[str, int]] = field(default_factory=dict)
    limitations: list[str] = field(default_factory=list)
    screenshots: dict[str, str] = field(default_factory=dict)
    resources_checked: int = 0
    finished: str = ""

    def check(self, category: str, completed: int = 1, skipped: int = 0):
        entry = self.checks.setdefault(category, {"completed": 0, "skipped": 0})
        entry["completed"] += completed
        entry["skipped"] += skipped

    def add(self, title, category, severity, url, evidence, impact, recommendation):
        self.findings.append(Finding(title, category, severity, url, str(evidence), impact, recommendation))

    def to_dict(self):
        return asdict(self)
