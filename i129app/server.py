"""Local review app. Binds to 127.0.0.1 only. Standard library HTTP server."""
import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import config, fill, pipeline

STATIC = Path(__file__).parent / "static"
IMAGE_EXT = (".jpg", ".jpeg", ".png")


def list_passports():
    out = []
    for p in sorted(config.PASSPORT_DIR.rglob("*")):
        if p.suffix.lower() in IMAGE_EXT:
            rid = pipeline.record_id(p)
            rec = pipeline.load(rid)
            status = "new"
            if rec:
                status = "exported" if rec["exported"] else "signed off" if rec["signoff"] else \
                    f"{len(pipeline.open_flags(rec))} open flag(s)" if pipeline.open_flags(rec) else "ready for sign-off"
            out.append({"id": rid, "file": str(p.relative_to(config.PASSPORT_DIR)), "status": status})
    return out


def public(rec):
    """What the browser gets: no raw OCR dumps, just what the reviewer needs."""
    r = {k: rec[k] for k in ("id", "file", "created", "seconds", "in_us", "intake_issues", "signoff", "exported")}
    r["fields"] = rec["fields"]
    r["model_b"] = {"status": rec["model_b"]["status"], "results": rec["model_b"]["results"]}
    m = rec["ext"].get("mrz") or {}
    r["mrz"] = {"valid": m.get("valid"), "checks": m.get("checks")}
    r["open"] = pipeline.open_flags(rec)
    return r


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):  # keep PII out of the console
        pass

    def _send(self, code, body, ctype="application/json"):
        if not isinstance(body, (bytes, bytearray)):
            body = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            if u.path in ("/", "/index.html"):
                return self._send(200, (STATIC / "index.html").read_bytes(), "text/html; charset=utf-8")
            if u.path == "/api/status":
                warn = []
                try:
                    fill.check_template()
                    tpl = "ok"
                except fill.TemplateError as e:
                    tpl = str(e)
                if config.cloud_sync_warning():
                    warn.append(config.cloud_sync_warning())
                return self._send(200, {"demo_mode": config.DEMO_MODE, "template": tpl, "warnings": warn})
            if u.path == "/api/passports":
                return self._send(200, list_passports())
            if u.path == "/api/record":
                rec = pipeline.load(q.get("id", ""))
                return self._send(200, public(rec)) if rec else self._send(404, {"error": "not processed yet"})
            if u.path == "/api/image":
                for p in config.PASSPORT_DIR.rglob("*"):
                    if p.suffix.lower() in IMAGE_EXT and pipeline.record_id(p) == q.get("id"):
                        return self._send(200, p.read_bytes(), mimetypes.guess_type(p.name)[0] or "image/jpeg")
                return self._send(404, {"error": "no image"})
            if u.path == "/api/pdf":
                rec = pipeline.load(q.get("id", ""))
                if rec and rec["exported"]:
                    return self._send(200, Path(rec["exported"]).read_bytes(), "application/pdf")
                return self._send(404, {"error": "not exported"})
            return self._send(404, {"error": "not found"})
        except Exception as e:
            return self._send(500, {"error": str(e)})

    def do_POST(self):
        u = urlparse(self.path)
        try:
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(n) or b"{}")
            if u.path == "/api/process":
                rel = body.get("file", "")
                p = (config.PASSPORT_DIR / rel).resolve()
                if config.PASSPORT_DIR.resolve() not in p.parents or not p.exists():
                    return self._send(400, {"error": "file must be inside passport_images/"})
                return self._send(200, public(pipeline.process(p, use_model_b=body.get("model_b", True))))
            if u.path == "/api/resolve":
                rec = pipeline.resolve(body["id"], body["field"], body["action"], body.get("by"), body.get("value"))
                return self._send(200, public(rec))
            if u.path == "/api/signoff":
                return self._send(200, public(pipeline.signoff(body["id"], body.get("name"))))
            if u.path == "/api/export":
                pipeline.export(body["id"])
                return self._send(200, public(pipeline.load(body["id"])))
            return self._send(404, {"error": "not found"})
        except PermissionError as e:
            return self._send(403, {"error": str(e)})
        except (KeyError, ValueError) as e:
            return self._send(400, {"error": str(e)})
        except Exception as e:
            return self._send(500, {"error": f"{type(e).__name__}: {e}"})


def main():
    srv = ThreadingHTTPServer((config.HOST, config.PORT), Handler)
    print(f"I-129 form filler running at http://{config.HOST}:{config.PORT}  (demo mode: {config.DEMO_MODE})")
    print("Synthetic data only. Press Ctrl+C to stop.")
    srv.serve_forever()


if __name__ == "__main__":
    main()
