# -*- coding: utf-8 -*-
"""내 flex 에서 결재 양식 목록·입력칸을 읽어 templates.json 으로 저장.

python flex_sync.py
- 로그인된 크롬(CDP)의 flex 세션으로 flex 웹이 쓰는 API 를 같은 방식으로 호출한다.
- 결과(templates.json)는 회사 내부 정보이므로 git 에 올리지 않는다(.gitignore).
종료코드: 0 성공 / 3 flex 로그인 필요
"""
import html, json, re, sys
from playwright.sync_api import sync_playwright
import flexlib

TYPE_MAP = {"STRING": "STRING", "SELECT": "SELECT", "DATE": "DATE", "AMOUNT_OF_MONEY": "AMOUNT"}


def strip_html(s):
    s = re.sub(r"</div>|<br\s*/?>", "\n", s or "")
    return html.unescape(re.sub(r"<[^>]+>", "", s)).replace("\xa0", " ").strip()


def sync():
    cfg = flexlib.load_config()
    flexlib.ensure_chrome(cfg)
    with sync_playwright() as p:
        b = p.chromium.connect_over_cdp(f"http://127.0.0.1:{cfg['cdp_port']}")
        page = flexlib.flex_page(b)
        get = lambda u: page.evaluate("async u => { const r = await fetch(u); return [r.status, await r.text()]; }", u)
        st, txt = get("/api/v3/approval-document-template/templates")
        if st in (401, 403) or "auth/login" in page.url:
            print("[로그인 필요] 열린 크롬 창에서 flex 에 로그인한 뒤 다시 실행하세요.")
            sys.exit(3)
        out = {}
        for t in json.loads(txt)["templates"]:
            st, d = get(f"/api/v3/approval-document-template/templates/{t['templateKey']}")
            if st != 200:
                continue
            d = json.loads(d)["template"]
            fields = []
            for f in sorted(d.get("inputFields", []), key=lambda x: x["displayOrder"]):
                if (f.get("prefill") or {}).get("type") not in (None, "NONE", "DEFAULT"):
                    continue   # 요청자 등 자동 입력 칸
                item = {"name": f["name"], "type": TYPE_MAP.get(f["type"], f["type"]), "required": f["required"]}
                if f["type"] == "SELECT":
                    item["options"] = json.loads(f["data"] or "[]")
                fields.append(item)
            out[t["templateKey"]] = {
                "title": t["name"],
                "tags": [g["name"] for g in t.get("tags", [])],
                "guide": strip_html(d.get("content", ""))[:1500],
                "attachmentRequired": d.get("attachmentRequired", False),
                "fields": fields,
            }
        flexlib.TEMPLATES_PATH.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
        return out


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    t = sync()
    print(f"양식 {len(t)}개 저장 → {flexlib.TEMPLATES_PATH}")
    for k, v in t.items():
        print(f"  {k}  {v['title']}  {v['tags']}")
