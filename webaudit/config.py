from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Config:
    mode: str = "quick"
    max_pages: int = 20
    max_depth: int = 2
    concurrency: int = 4
    interval: float = 0.5
    timeout: float = 12
    retries: int = 1
    max_bytes: int = 2_000_000
    max_resources: int = 150
    max_redirects: int = 8
    robots: bool = True
    browser: bool = False
    browser_channel: str | None = None
    allow_private: bool = False
    output: Path = Path("reports")

    def __post_init__(self):
        if self.mode not in {"quick", "full"}:
            raise ValueError("Режим должен быть quick или full")
        if self.browser_channel not in (None, "chrome", "msedge"):
            raise ValueError("Канал браузера должен быть chrome или msedge")
        for name, low, high in (
            ("max_pages", 1, 10000), ("max_depth", 0, 20),
            ("concurrency", 1, 32), ("retries", 0, 3),
            ("max_bytes", 1024, 50_000_000), ("max_resources", 0, 10000),
            ("max_redirects", 0, 20),
        ):
            if not low <= getattr(self, name) <= high:
                raise ValueError(f"{name}: допустимо {low}–{high}")
        if not 0 <= self.interval <= 60 or not 0.1 <= self.timeout <= 300:
            raise ValueError("Некорректный интервал или таймаут")
