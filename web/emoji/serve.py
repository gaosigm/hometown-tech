"""在 8090 端口同时提供静态页面和 /v1 代理（同源，绕开 CORS）。

Strata 的 8080 只给 API 和它自带的界面，而且响应不带 Access-Control-Allow-Origin：
- file:// 打开页面 → Origin: null → 8080 直接 403；
- 别的端口打开 → 跨域，浏览器读不到响应。
所以这里把页面和 /v1 放在同一个源上：页面请求 /v1/...，由本脚本转发到 127.0.0.1:8080。

用法：
    python serve.py
    浏览器打开 http://127.0.0.1:8090/
"""

import os
import sys
import urllib.error
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.abspath(__file__))
UPSTREAM = os.environ.get("EMOJI_UPSTREAM", "http://127.0.0.1:8080")
PORT = int(os.environ.get("EMOJI_PORT", "8090"))
PROXY_PREFIXES = ("/v1", "/health")


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=ROOT, **kwargs)

    def log_message(self, fmt, *args):
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def _is_proxy(self):
        return any(self.path == p or self.path.startswith(p + "/") or self.path.startswith(p + "?")
                   for p in PROXY_PREFIXES)

    def do_GET(self):
        if self._is_proxy():
            self._proxy("GET")
        else:
            super().do_GET()

    def do_POST(self):
        if self._is_proxy():
            self._proxy("POST")
        else:
            self.send_error(405, "use GET for static files")

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.end_headers()

    def _proxy(self, method):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length > 0 else None
        req = urllib.request.Request(UPSTREAM + self.path, data=body, method=method)
        ctype = self.headers.get("Content-Type")
        if ctype:
            req.add_header("Content-Type", ctype)
        try:
            with urllib.request.urlopen(req, timeout=600) as resp:
                data = resp.read()
                self.send_response(resp.status)
                self.send_header("Content-Type", resp.headers.get("Content-Type", "application/json"))
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
        except urllib.error.HTTPError as exc:
            data = exc.read()
            self.send_response(exc.code)
            self.send_header("Content-Type", exc.headers.get("Content-Type", "application/json"))
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except Exception as exc:  # upstream down, timeout, ...
            data = ('{"error":"proxy failed: %s"}' % str(exc).replace('"', "'")).encode()
            self.send_response(502)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)


def main():
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"emoji page on http://127.0.0.1:{PORT}/  (proxy /v1 -> {UPSTREAM})", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
