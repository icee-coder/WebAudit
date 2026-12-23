"""Local synthetic site for integration tests and report demonstrations."""
import gzip
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

BAD = """<!doctype html><html><head><title>Каталог</title>
<link rel="stylesheet" href="/missing.css"><script src="/missing.js"></script>
<script type="application/ld+json">{bad json}</script>
<meta name="robots" content="noindex"></head><body>
<h1>Каталог</h1><h3>Раздел</h3><img src="/missing.png"><input name="email">
<button></button><a href="/broken">Битая ссылка</a><a href="/server-error">Ошибка</a>
<a href="/loop-a">Цикл</a><a href="/second">Вторая</a><a href="/blocked">Закрытая</a>
<a href="/slow">Медленная</a></body></html>"""

SECOND = """<!doctype html><html lang="ru"><head><title>Каталог</title>
<meta name="description" content="Описание тестовой страницы каталога с примерами товаров.">
<meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="canonical" href="/second"></head><body><main><h1>Раздел</h1>
<label for="q">Поиск</label><input id="q"></main></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        path = urlsplit(self.path).path
        status, body, headers = 200, b"", {}
        if path == "/":
            body = BAD.encode()
            headers = {"Content-Type": "text/html; charset=utf-8", "Set-Cookie": "session=demo; Path=/"}
        elif path == "/second":
            body = SECOND.encode()
            headers = {"Content-Type": "text/html; charset=utf-8", "X-Content-Type-Options": "nosniff"}
        elif path == "/robots.txt":
            body = b"User-agent: *\nDisallow: /blocked\n"
            headers = {"Content-Type": "text/plain"}
        elif path == "/sitemap.xml":
            body = b'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://example.com/</loc></url></urlset>'
            headers = {"Content-Type": "application/xml"}
        elif path == "/escape":
            status, headers = 302, {"Location": "http://127.0.0.1:1/"}
        elif path in ("/loop-a", "/loop-b", "/redirect", "/chain"):
            status = 302
            headers = {"Location": {"/loop-a": "/loop-b", "/loop-b": "/loop-a",
                                    "/redirect": "/second", "/chain": "/redirect"}[path]}
        elif path == "/server-error":
            status, body = 500, b"server error"
        elif path == "/slow":
            time.sleep(1.2)
            body, headers = b"<html><title>Slow</title></html>", {"Content-Type": "text/html"}
        elif path == "/gzip":
            body = gzip.compress(b"<html><title>Compressed</title></html>" * 1000)
            headers = {"Content-Type": "text/html", "Content-Encoding": "gzip"}
        elif path == "/large":
            body, headers = b"x" * 100000, {"Content-Type": "image/png"}
        elif path == "/blocked":
            body = b"robots disallow was ignored"
        else:
            status, body = 404, b"not found"
        self.send_response(status)
        for k, v in headers.items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass


def serve(port=8765):
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    return server


if __name__ == "__main__":
    with serve() as server:
        print("Тестовый сайт http://127.0.0.1:8765/", flush=True)
        server.serve_forever()
