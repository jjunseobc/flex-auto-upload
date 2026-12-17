# -*- coding: utf-8 -*-
"""flex 자동 업로드 로컬 서버 — http://localhost:8812/ (이 PC 에서만 접속 가능)

보안:
- 127.0.0.1 에만 바인딩
- Host 헤더가 localhost 가 아니면 거부(DNS 리바인딩 차단)
- Origin 은 localhost 화면과 config.allowed_origins(GitHub Pages 화면)만 허용 → 다른 사이트의 요청 차단
- POST 는 커스텀 헤더 X-Flex-Tool 필수(사전 확인(preflight)을 강제해 몰래 보내는 요청 차단)
"""
import base64, json, os, re, subprocess, sys, threading, time
from datetime import datetime
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path

if sys.stdout is None:   # pythonw(창 없는 실행)면 처음부터 로그를 파일로 → 켜지다 죽어도 원인이 남음
    sys.stdout = sys.stderr = open(Path(__file__).resolve().parent / "server.log", "a", encoding="utf-8", buffering=1)
    print(f"[{datetime.now():%Y-%m-%d %H:%M}] 실행기 시작 시도 (pythonw)")

import flexlib, flex_extract

CFG = flexlib.load_config()
PORT = int(CFG["server_port"])
ALLOWED_HOSTS = {f"localhost:{PORT}", f"127.0.0.1:{PORT}"}
ALLOWED_ORIGINS = {f"http://{h}" for h in ALLOWED_HOSTS} | {o.rstrip("/") for o in CFG.get("allowed_origins", [])}
LOCK = threading.Lock()   # flex 크롬은 한 번에 한 작업만


def safe_name(n):
    return re.sub(r'[\\/:*?"<>|]', "_", os.path.basename(n)).strip() or "file"


def run_py(args):
    with LOCK:
        r = subprocess.run([sys.executable, *args], capture_output=True, text=True, encoding="utf-8",
                           timeout=600, cwd=str(flexlib.HERE), env=dict(os.environ, PYTHONUTF8="1"),
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def state():
    cfg = flexlib.load_config()
    allt = flexlib.load_templates()
    en = flexlib.enabled_templates(cfg)
    brands = sorted({o for t in en.values() for f in t["fields"] if f["name"] == "브랜드" for o in f.get("options", [])})
    return {"templates": allt, "enabled": list(en), "brands": brands, "chrome": flexlib.cdp_alive(cfg),
            "lastBrand": cfg.get("last_brand", "")}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def end_headers(self):
        origin = self.headers.get("Origin")
        if origin in ALLOWED_ORIGINS:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Flex-Tool")
            self.send_header("Access-Control-Allow-Private-Network", "true")
        super().end_headers()

    def do_OPTIONS(self):
        if self.headers.get("Host") not in ALLOWED_HOSTS or self.headers.get("Origin") not in ALLOWED_ORIGINS:
            return self.send_error(403)
        self.send_response(204)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def guard(self, post):
        if self.headers.get("Host") not in ALLOWED_HOSTS:
            return False
        origin = self.headers.get("Origin")
        if origin and origin not in ALLOWED_ORIGINS:
            return False
        if post and self.headers.get("X-Flex-Tool") != "1":
            return False
        return True

    def send_json(self, obj, code=200):
        b = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        if not self.guard(False):
            return self.send_error(403)
        if self.path in ("/", "/index.html"):
            b = (flexlib.HERE / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers(); self.wfile.write(b)
        elif self.path == "/api/state":
            self.send_json(state())
        else:
            self.send_error(404)

    def do_POST(self):
        if not self.guard(True):
            return self.send_error(403)
        n = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(n) or b"{}")
        try:
            p = self.path
            if p == "/api/open-chrome":
                flexlib.ensure_chrome(flexlib.load_config())
                return self.send_json({"ok": True})
            if p == "/api/sync":
                code, log = run_py(["flex_sync.py"])
                return self.send_json({"ok": code == 0, "code": code, "log": log, **state()})
            if p == "/api/settings":
                cfg = flexlib.load_config()
                if "enabled" in body: cfg["enabled_templates"] = body["enabled"]
                if "lastBrand" in body: cfg["last_brand"] = body["lastBrand"]
                flexlib.save_config(cfg)
                return self.send_json({"ok": True, **state()})
            if p == "/api/extract":
                job_id = datetime.now().strftime("%Y%m%d_%H%M%S")
                d = flexlib.JOBS / job_id / "원본"; d.mkdir(parents=True, exist_ok=True)
                paths = []
                for f in body["files"]:
                    fp = d / safe_name(f["name"])
                    fp.write_bytes(base64.b64decode(f["base64"])); paths.append(str(fp))
                t = time.time()
                job = flex_extract.extract(body.get("brand") or "-", paths)
                job["jobId"] = job_id
                (flexlib.JOBS / job_id / "job.json").write_text(json.dumps(job, ensure_ascii=False, indent=2), encoding="utf-8")
                print(f"[분석] {job_id} 파일 {len(paths)}개 {time.time()-t:.0f}초")
                return self.send_json({"ok": True, "job": job})
            if p in ("/api/fill", "/api/submit"):
                job = body["job"]
                if not re.fullmatch(r"\d{8}_\d{6}", job.get("jobId", "")):
                    return self.send_json({"ok": False, "error": "잘못된 작업 ID"})
                d = flexlib.JOBS / job["jobId"]
                # 첨부는 이 작업 폴더 안의 파일만 허용
                for f in job.get("files", []):
                    if not os.path.realpath(f["path"]).startswith(os.path.realpath(d)):
                        return self.send_json({"ok": False, "error": "작업 폴더 밖의 파일은 첨부할 수 없습니다"})
                jp = d / "job.json"
                jp.write_text(json.dumps(job, ensure_ascii=False, indent=2), encoding="utf-8")
                args = ["flex_upload.py", str(jp)] + (["--submit"] if p == "/api/submit" else []) + (["--force"] if body.get("force") else [])
                code, log = run_py(args)
                (d / ("submit.log" if p == "/api/submit" else "fill.log")).write_text(log, encoding="utf-8")
                print(f"[{'제출' if p == '/api/submit' else '채우기'}] {job['jobId']} code={code}")
                return self.send_json({"ok": code == 0, "code": code, "log": log})
            self.send_error(404)
        except Exception as e:
            print("[오류]", e)
            self.send_json({"ok": False, "error": str(e)})


if __name__ == "__main__":
    flexlib.JOBS.mkdir(exist_ok=True)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        ThreadingHTTPServer.allow_reuse_address = False   # 윈도우에서 같은 포트 이중 실행 방지
        httpd = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    except OSError:
        print(f"이미 실행 중입니다(포트 {PORT}).")
        sys.exit(0)
    print(f"[{datetime.now():%Y-%m-%d %H:%M}] flex 자동 업로드 실행기 → http://localhost:{PORT}/")
    httpd.serve_forever()
