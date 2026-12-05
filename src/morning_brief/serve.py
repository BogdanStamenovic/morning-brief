"""Read-only HTTP server for the briefs folder, bound to localhost.

Exists because Discord caps bot uploads at 10 MB (server boost tier 0) and a brief is
about 100 MB. `tailscale serve` proxies it tailnet-only; serving a raw path needs root,
proxying does not. Range requests are supported because iOS Safari will not play a
video without them, and stdlib http.server does not do Range.
"""

from __future__ import annotations

import os
import re
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


class RangeHandler(SimpleHTTPRequestHandler):
    def send_head(self):  # type: ignore[override]
        rng = self.headers.get("Range")
        path = Path(self.translate_path(self.path))
        if not rng or not path.is_file():
            return super().send_head()
        m = re.match(r"bytes=(\d*)-(\d*)", rng)
        size = path.stat().st_size
        if not m:
            self.send_error(416)
            return None
        start = int(m.group(1)) if m.group(1) else max(0, size - int(m.group(2) or 0))
        end = int(m.group(2)) if m.group(1) and m.group(2) else size - 1
        if start >= size:
            self.send_error(416)
            return None
        end = min(end, size - 1)
        f = open(path, "rb")  # noqa: SIM115 - closed by copyfile caller
        f.seek(start)
        self.send_response(206)
        self.send_header("Content-Type", self.guess_type(str(path)))
        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Accept-Ranges", "bytes")
        self.end_headers()
        self._remaining = end - start + 1
        return f

    def copyfile(self, source, outputfile):  # type: ignore[override]
        remaining = getattr(self, "_remaining", None)
        if remaining is None:
            return super().copyfile(source, outputfile)
        try:
            while remaining > 0:
                chunk = source.read(min(1 << 16, remaining))
                if not chunk:
                    break
                outputfile.write(chunk)
                remaining -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            self._remaining = None

    def end_headers(self):  # type: ignore[override]
        if "Range" not in self.headers:
            self.send_header("Accept-Ranges", "bytes")
        super().end_headers()

    def do_POST(self):  # noqa: N802 - read-only
        self.send_error(405)

    def log_message(self, fmt, *args):  # quiet; journald gets errors only
        pass


def serve(root: Path, port: int) -> None:
    root.mkdir(parents=True, exist_ok=True)
    os.chdir(root)
    httpd = ThreadingHTTPServer(("127.0.0.1", port), partial(RangeHandler, directory=str(root)))
    httpd.serve_forever()
