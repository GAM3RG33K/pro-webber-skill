#!/usr/bin/env python3
"""Deterministic local site for the Pro Webber A/B benchmark.

Routes:
  /health          -> "ok"
  /                -> index linking to the task pages
  /static          -> static article (token ALPHA-7421) with code block + table
  /dynamic         -> JS-rendered article (token BETA-9034) with click-to-reveal
                      conclusion (token GAMMA-1188)
  /docs/           -> index linking to /docs/1, /docs/2, /docs/3
  /docs/<n>        -> static doc pages (tokens DOC-1A, DOC-2B, DOC-3C)
  /search          -> JS search form; "quartz" reveals SEARCH-5520
  /api/search?q=   -> JSON result used by the search page

Every page carries the same navigation/footer noise so a raw-HTML dump is
visibly larger and dirtier than extracted Markdown.
"""

from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

NOISE_TOP = """
<nav class="site-nav">
  <a href="/">Home</a> | <a href="/static">Static</a> | <a href="/dynamic">Dynamic</a> |
  <a href="/docs/">Docs</a> | <a href="/search">Search</a>
</nav>
<aside class="promo">
  <strong>Sponsored:</strong> Subscribe to the newsletter. Buy the ebook.
  Follow every channel. Share this page. Cookie preferences. Accept all.
</aside>
"""

NOISE_BOTTOM = """
<footer class="site-footer">
  <p>Copyright 2026 Benchmark Corp. All rights reserved.</p>
  <p>Privacy policy | Terms of service | Cookie settings | Contact | Sitemap</p>
  <p>This footer is repeated boilerplate that adds no answer content.</p>
</footer>
<script src="/assets/analytics.js"></script>
"""


def page(title: str, body: str) -> str:
    return f"""<!doctype html>
<html><head><meta charset="utf-8"><title>{title}</title></head>
<body>
{NOISE_TOP}
<main>
{body}
</main>
{NOISE_BOTTOM}
</body></html>
"""


STATIC_HTML = page(
    "Static Benchmark",
    """
<h1>Pro Webber Benchmark</h1>
<p>The benchmark token is ALPHA-7421.</p>
<h2>Install</h2>
<pre><code>pip install -U crawl4ai
crawl4ai-setup</code></pre>
<h2>Tool matrix</h2>
<table>
<tr><th>Tool</th><th>Use</th></tr>
<tr><td>Crawl4AI</td><td>Markdown extraction</td></tr>
<tr><td>Browse</td><td>Interaction</td></tr>
</table>
""",
)

DYNAMIC_HTML = page(
    "Dynamic Benchmark",
    """
<h1>Dynamic Benchmark</h1>
<p id="content">Loading...</p>
<button id="reveal">Reveal conclusion</button>
<p id="conclusion"></p>
""",
)
# The answer tokens are served by API routes, never embedded in the HTML.
# A plain fetch sees "Loading..." and no conclusion.
DYNAMIC_HTML = DYNAMIC_HTML.replace(
    "</body>",
    """
<script>
setTimeout(async function () {
  var response = await fetch('/api/dynamic');
  var data = await response.json();
  document.getElementById('content').textContent = data.text;
}, 800);
document.getElementById('reveal').addEventListener('click', async function () {
  var response = await fetch('/api/conclusion');
  var data = await response.json();
  document.getElementById('conclusion').textContent = data.text;
});
</script>
</body>""",
)

DOCS_INDEX = page(
    "Docs Index",
    """
<h1>Documentation</h1>
<ul>
<li><a href="/docs/1">Chapter One</a></li>
<li><a href="/docs/2">Chapter Two</a></li>
<li><a href="/docs/3">Chapter Three</a></li>
</ul>
""",
)

DOC_PAGES = {
    "1": page(
        "Chapter One",
        """
<h1>Chapter One</h1>
<p>Chapter one token is DOC-1A.</p>
<p>Configuration lives in <code>config.yaml</code>.</p>
""",
    ),
    "2": page(
        "Chapter Two",
        """
<h1>Chapter Two</h1>
<p>Chapter two token is DOC-2B.</p>
<p>Run the worker with <code>worker --once</code>.</p>
""",
    ),
    "3": page(
        "Chapter Three",
        """
<h1>Chapter Three</h1>
<p>Chapter three token is DOC-3C.</p>
<p>Metrics are exposed on port 9090.</p>
""",
    ),
}

SEARCH_HTML = page(
    "Search Benchmark",
    """
<h1>Search Benchmark</h1>
<p>Search the catalog for the hidden result.</p>
<form id="search-form">
  <label for="q">Query</label>
  <input id="q" name="q" type="text" aria-label="Search query">
  <button type="submit">Search</button>
</form>
<p id="status"></p>
<p id="result"></p>
""",
)
SEARCH_HTML = SEARCH_HTML.replace(
    "</body>",
    """
<script>
document.getElementById('search-form').addEventListener('submit', async function (event) {
  event.preventDefault();
  var q = document.getElementById('q').value;
  document.getElementById('status').textContent = 'Searching...';
  try {
    var response = await fetch('/api/search?q=' + encodeURIComponent(q));
    var data = await response.json();
    document.getElementById('status').textContent = data.message || '';
    document.getElementById('result').textContent = data.result || '';
  } catch (err) {
    document.getElementById('status').textContent = 'Search failed';
  }
});
</script>
</body>""",
)

INDEX = page(
    "Pro Webber Benchmark",
    """
<h1>Pro Webber Benchmark</h1>
<ul>
<li><a href="/static">Static article</a></li>
<li><a href="/dynamic">Dynamic article</a></li>
<li><a href="/docs/">Documentation set</a></li>
<li><a href="/search">Catalog search</a></li>
</ul>
""",
)


class Handler(BaseHTTPRequestHandler):
    def _browser_fetch(self) -> bool:
        """Accept only same-origin fetches made by a real browser page.

        A plain curl sees the endpoint in the page source but is rejected, so
        the dynamic/click/search tasks require actual rendering or interaction.
        """
        referer = self.headers.get("Referer", "")
        return (
            self.headers.get("Sec-Fetch-Site") in {"same-origin", "same-site"}
            and self.headers.get("Sec-Fetch-Mode") in {"cors", "no-cors", "same-origin"}
            and (referer.startswith("http://localhost:8791/") or referer.startswith("http://127.0.0.1:8791/"))
        )

    def _send(self, body: str, ctype: str = "text/html; charset=utf-8", status: int = 200) -> None:
        payload = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        if path.startswith("/api/") and not self._browser_fetch():
            self._send(
                json.dumps({"error": "browser fetch required"}),
                "application/json; charset=utf-8",
                403,
            )
            return
        if path == "/health":
            self._send("ok", "text/plain; charset=utf-8")
        elif path == "/static":
            self._send(STATIC_HTML)
        elif path == "/dynamic":
            self._send(DYNAMIC_HTML)
        elif path == "/docs/":
            self._send(DOCS_INDEX)
        elif path.startswith("/docs/"):
            doc = DOC_PAGES.get(path.rsplit("/", 1)[-1])
            if doc is None:
                self._send("not found", "text/plain; charset=utf-8", 404)
            else:
                self._send(doc)
        elif path == "/search":
            self._send(SEARCH_HTML)
        elif path == "/api/dynamic":
            self._send(
                json.dumps(
                    {
                        "text": (
                            "Dynamic article token BETA-9034. This paragraph is "
                            "rendered by JavaScript after load."
                        )
                    }
                ),
                "application/json; charset=utf-8",
            )
        elif path == "/api/conclusion":
            self._send(
                json.dumps({"text": "Conclusion token GAMMA-1188."}),
                "application/json; charset=utf-8",
            )
        elif path == "/api/search":
            q = parse_qs(parsed.query).get("q", [""])[0].strip().lower()
            if q == "quartz":
                self._send(
                    json.dumps({"message": "1 result", "result": "SEARCH-5520"}),
                    "application/json; charset=utf-8",
                )
            else:
                self._send(
                    json.dumps({"message": "0 results", "result": ""}),
                    "application/json; charset=utf-8",
                )
        elif path == "/":
            self._send(INDEX)
        elif path == "/assets/analytics.js":
            self._send("/* no-op analytics */", "application/javascript; charset=utf-8")
        else:
            self._send("not found", "text/plain; charset=utf-8", 404)

    def log_message(self, *args) -> None:  # silence request logs
        pass


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8791)
    parser.add_argument("--host", default="127.0.0.1")
    args = parser.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"serving on http://{args.host}:{args.port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
