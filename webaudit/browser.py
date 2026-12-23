"""Optional Chromium audit. All HTTP requests go through the pinned client."""
import base64
from .http import origin
from .responsive import inspect_layout

METRICS = """() => {
  const vw = document.documentElement.clientWidth;
  const overflow = [], unnamed = [];
  const visible = e => { const r=e.getBoundingClientRect();
    const s=getComputedStyle(e); return r.width>0 && r.height>0 && s.visibility!=='hidden' && s.display!=='none'; };
  for (const e of Array.from(document.querySelectorAll('body *')).slice(0,5000)) {
    if (!visible(e)) continue;
    const r=e.getBoundingClientRect();
    if ((r.right>vw+2 || r.left < -2) && overflow.length<20) overflow.push(e.tagName.toLowerCase());
  }
  for (const e of document.querySelectorAll('button, input:not([type=hidden]), select, textarea, [role=button]')) {
    if (!visible(e)) continue;
    const refs=(e.getAttribute('aria-labelledby')||'').split(/\\s+/)
      .map(id=>document.getElementById(id)?.textContent||'').join(' ').trim();
    const name=e.getAttribute('aria-label') || refs || Array.from(e.labels||[]).map(l=>l.textContent).join(' ').trim()
      || e.textContent.trim() || e.getAttribute('title')
      || (['submit','reset','button'].includes(e.type) && e.value);
    if (!name && unnamed.length<20) unnamed.push(e.tagName.toLowerCase());
  }
  return {viewport:vw, width:document.documentElement.scrollWidth, overflow, unnamed};
}"""


async def inspect(audit, url, client):
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        audit.limitations.append("Playwright не установлен. См. инструкцию установки браузерного режима.")
        audit.check("Адаптивность", 0, 2)
        return
    try:
        async with async_playwright() as p:
            options = {"channel": client.config.browser_channel} if client.config.browser_channel else {}
            browser = await p.chromium.launch(chromium_sandbox=True, **options,
                args=["--disable-background-networking", "--disable-features=WebRtcAllowInputVolumeAdjustment",
                      "--force-webrtc-ip-handling-policy=disable_non_proxied_udp"])
            try:
                for device, width, height in (("Десктоп", 1440, 900), ("Мобильный", 390, 844)):
                    context = await browser.new_context(viewport={"width": width, "height": height},
                                                        service_workers="block", accept_downloads=False)
                    count = 0

                    async def route_request(route):
                        nonlocal count
                        request = route.request
                        if request.method != "GET" or not request.url.startswith(("http://", "https://")):
                            await route.abort()
                            return
                        if origin(request.url) != origin(url) or count >= 60:
                            await route.abort()
                            return
                        count += 1
                        result = await client.get(request.url, scope=origin(url))
                        if result.error:
                            await route.abort()
                            return
                        headers = {k: v for k, v in result.headers if k.lower() in (
                            "content-type", "content-security-policy", "x-content-type-options",
                            "x-frame-options", "referrer-policy", "cache-control")}
                        await route.fulfill(status=result.status, headers=headers, body=result.body)

                    async def close_socket(ws):
                        await ws.close()

                    await context.route("**/*", route_request)
                    await context.route_web_socket("**/*", close_socket)
                    try:
                        page = await context.new_page()
                        response = await page.goto(url, wait_until="domcontentloaded", timeout=45000)
                        if not response or response.status >= 400:
                            raise RuntimeError("Страница не загрузилась")
                        metrics = await page.evaluate(METRICS)
                        inspect_layout(audit, url, device, metrics)
                        png = await page.screenshot(type="png", timeout=10000, animations="disabled")
                        audit.screenshots[device] = base64.b64encode(png).decode("ascii")
                    finally:
                        await context.close()
            finally:
                await browser.close()
    except Exception as exc:
        audit.check("Адаптивность", 0, 1)
        audit.limitations.append(f"Браузерная проверка не завершена ({type(exc).__name__}): проверьте установку Chromium и sandbox.")
    audit.limitations.append("Браузер проверяет главную страницу без сторонних ресурсов, cookies и POST; это может влиять на отображение.")
