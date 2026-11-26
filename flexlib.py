# -*- coding: utf-8 -*-
"""공용: 설정, 크롬(CDP) 실행/연결, 양식(templates.json) 로드.

각자 PC 의 크롬을 디버그 포트로 띄우고, 그 크롬에 각자 flex 로그인을 해 둔 상태에서
Playwright(connect_over_cdp)로 붙는다. 계정 정보는 이 프로그램이 다루지 않는다.
"""
import json, os, shutil, subprocess, time, urllib.request
from pathlib import Path

HERE = Path(__file__).parent
CONFIG_PATH = HERE / "config.json"
TEMPLATES_PATH = HERE / "templates.json"
RULES_PATH = HERE / "rules.md"
JOBS = HERE / "jobs"

DEFAULTS = {
    "cdp_port": 9222,
    "chrome_profile": str(Path.home() / "flex-auto-upload-chrome"),
    "chrome_path": "",
    "server_port": 8812,
    "claude_model": "sonnet",
    "enabled_templates": [],     # 비어 있으면 '비용' 태그 양식 전체
    # 이 출처의 웹 화면(GitHub Pages)만 PC 실행기를 호출할 수 있다. 포크했다면 자기 주소로 바꾼다.
    "allowed_origins": ["https://jjunseobc.github.io"],
    "ui_url": "https://jjunseobc.github.io/flex-auto-upload/",
}


def load_config():
    cfg = dict(DEFAULTS)
    if CONFIG_PATH.exists():
        cfg.update(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
    cfg["chrome_profile"] = os.path.expandvars(os.path.expanduser(cfg["chrome_profile"]))
    return cfg


def save_config(cfg):
    CONFIG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


def find_chrome(cfg):
    if cfg.get("chrome_path") and Path(cfg["chrome_path"]).exists():
        return cfg["chrome_path"]
    for c in [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
              r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
              str(Path(os.environ.get("LOCALAPPDATA", "")) / "Google/Chrome/Application/chrome.exe"),
              "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]:
        if Path(c).exists():
            return c
    return shutil.which("chrome") or shutil.which("google-chrome")


def cdp_alive(cfg):
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{cfg['cdp_port']}/json/version", timeout=2)
        return True
    except Exception:
        return False


def ensure_chrome(cfg, url="https://flex.team/"):
    """디버그 포트 크롬이 없으면 전용 프로필로 띄운다(처음 1회는 그 창에서 직접 flex 로그인)."""
    if cdp_alive(cfg):
        return
    chrome = find_chrome(cfg)
    if not chrome:
        raise RuntimeError("크롬을 찾지 못했습니다. config.json 의 chrome_path 를 지정해 주세요.")
    Path(cfg["chrome_profile"]).mkdir(parents=True, exist_ok=True)
    subprocess.Popen([chrome, f"--remote-debugging-port={cfg['cdp_port']}",
                      "--remote-debugging-address=127.0.0.1",
                      f"--user-data-dir={cfg['chrome_profile']}",
                      "--no-first-run", "--no-default-browser-check", url])
    for _ in range(30):
        if cdp_alive(cfg):
            time.sleep(2)
            return
        time.sleep(1)
    raise RuntimeError(f"크롬 디버그 포트({cfg['cdp_port']})를 열지 못했습니다.")


def flex_page(browser):
    ctx = browser.contexts[0]
    page = next((pg for pg in ctx.pages if "flex.team" in pg.url), None) or ctx.new_page()
    if "flex.team" not in page.url:
        page.goto("https://flex.team/", wait_until="domcontentloaded")
        page.wait_for_timeout(2500)
    return page


def load_templates():
    if not TEMPLATES_PATH.exists():
        return {}
    return json.loads(TEMPLATES_PATH.read_text(encoding="utf-8"))


def enabled_templates(cfg=None):
    cfg = cfg or load_config()
    t = load_templates()
    keys = cfg.get("enabled_templates") or [k for k, v in t.items() if any("비용" in g for g in v.get("tags", []))]
    return {k: t[k] for k in keys if k in t}
