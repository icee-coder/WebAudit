"""Small HTML parser for static, evidence-based checks."""
from dataclasses import dataclass, field
from html.parser import HTMLParser
from urllib.parse import urljoin
from .http import normalize

VOID = set("area base br col embed hr img input link meta param source track wbr".split())


@dataclass
class Document(HTMLParser):
    base: str
    title: str = ""
    meta: dict = field(default_factory=dict)
    headings: list = field(default_factory=list)
    images: list = field(default_factory=list)
    links: list = field(default_factory=list)
    resources: list = field(default_factory=list)
    canonical: list = field(default_factory=list)
    jsonld: list = field(default_factory=list)
    controls: list = field(default_factory=list)
    buttons: list = field(default_factory=list)
    ids: set = field(default_factory=set)
    labels: set = field(default_factory=set)
    tags: set = field(default_factory=set)
    lang: str = ""
    _stack: list = field(default_factory=list)
    _capture: str = ""
    _buffer: list = field(default_factory=list)

    def __post_init__(self):
        HTMLParser.__init__(self, convert_charrefs=True)

    def url(self, value):
        if not value or value.startswith(("#", "data:", "mailto:", "tel:", "javascript:")):
            return None
        try:
            return normalize(urljoin(self.base, value.strip()))
        except ValueError:
            return None

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        self.tags.add(tag)
        if a.get("id"):
            self.ids.add(a["id"])
        if tag == "html":
            self.lang = a.get("lang", "")
        if tag == "meta":
            key = (a.get("name") or a.get("property") or a.get("http-equiv") or "").lower()
            if key:
                self.meta.setdefault(key, []).append(a.get("content", ""))
        if tag == "base" and a.get("href"):
            candidate = self.url(a["href"])
            if candidate:
                self.base = candidate
        if tag == "link":
            rel = a.get("rel", "").lower().split()
            url = self.url(a.get("href"))
            if "canonical" in rel:
                self.canonical.append(a.get("href", ""))
            if url and ("stylesheet" in rel or "preload" in rel):
                self.resources.append((url, "css" if "stylesheet" in rel else "preload"))
        if tag == "a":
            url = self.url(a.get("href"))
            if url:
                self.links.append(url)
        if tag == "img":
            self.images.append(a)
            url = self.url(a.get("src") or a.get("data-src"))
            if url:
                self.resources.append((url, "image"))
            srcset = a.get("srcset", "")
            if srcset and not srcset.lstrip().startswith("data:"):
                for entry in srcset.split(","):
                    parts = entry.strip().split()
                    candidate = self.url(parts[0]) if parts else None
                    if candidate:
                        self.resources.append((candidate, "image"))
        if tag in ("script", "iframe", "source", "video", "audio"):
            url = self.url(a.get("src"))
            if url:
                self.resources.append((url, tag))
        if tag == "label" and a.get("for"):
            self.labels.add(a["for"])
        if tag in ("input", "select", "textarea") and a.get("type", "").lower() not in ("hidden", "submit", "reset", "button"):
            self.controls.append((a, "label" in self._stack))
        if tag == "button" or (tag == "a" and a.get("role") == "button"):
            self.buttons.append([a, ""])
        if tag in ("title", "h1", "h2", "h3", "h4", "h5", "h6", "button") or (
            tag == "script" and a.get("type", "").lower() == "application/ld+json"
        ):
            self._capture = tag if tag != "script" else "jsonld"
            self._buffer = []
        if tag not in VOID:
            self._stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_data(self, data):
        if self._capture:
            self._buffer.append(data)

    def handle_endtag(self, tag):
        capture = "jsonld" if tag == "script" else tag
        if capture == self._capture:
            value = "".join(self._buffer).strip()
            if capture == "title":
                self.title += value
            elif capture == "jsonld":
                self.jsonld.append(value)
            elif capture.startswith("h") and len(capture) == 2:
                self.headings.append((capture, value))
            elif capture == "button" and self.buttons:
                self.buttons[-1][1] = value
            self._capture = ""
        if tag in self._stack:
            index = len(self._stack) - 1 - self._stack[::-1].index(tag)
            del self._stack[index:]
