# -*- coding: utf-8 -*-
"""flex 결재 문서 작성 (Playwright CDP, 각자 PC 의 로그인된 크롬 사용).

python flex_upload.py <job.json> [--submit] [--force]
  --submit 없으면: 폼을 채우고 첨부까지 한 뒤 '보내기' 직전에서 멈춘다(크롬 창에서 확인 가능)
  --submit 있으면: 채운 값을 다시 읽어 검증 → 통과하면 '보내기'
  --force        : 중복 의심이어도 진행

job.json
{
  "templateKey": "<templates.json 의 키>",
  "fields": {"칸 이름": "값", ...},          # MULTISELECT 는 "값1, 값2"
  "files": ["C:/.../a.pdf", {"path": "C:/.../1.png", "name": "업체_사업자등록증.png"}]
}
종료코드: 0 성공 / 2 입력·검증 오류 / 3 flex 로그인 필요 / 4 중복 의심(제출 안 함)
"""
import json, re, shutil, sys, tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
import flexlib

BASE = "https://flex.team/workflow/archive/my?tab=in-progress"
NAME_HINT = re.compile(r"상호|업체|거래처|예금주|성명|이름")


def won(n):
    return "₩{:,}".format(int(n))


def prepare_files(files):
    """{"path","name"} 은 지정한 이름으로 복사해서 올린다."""
    out, tmp = [], Path(tempfile.mkdtemp(prefix="flex_"))
    for f in files:
        f = {"path": f} if isinstance(f, str) else f
        src = Path(f["path"])
        if not src.exists():
            print(f"[오류] 첨부파일 없음: {src}"); sys.exit(2)
        if f.get("name") and f["name"] != src.name:
            dst = tmp / re.sub(r'[\\/:*?"<>|]', "_", f["name"])
            shutil.copyfile(src, dst); out.append(str(dst))
        else:
            out.append(str(src))
    return out


# 라벨 → 입력칸에 data-fx 표시(칸 순서가 아니라 라벨 텍스트로 찾는다)
TAG_JS = r"""
() => {
  document.querySelectorAll('[data-fx]').forEach(e => e.removeAttribute('data-fx'));
  const ctrls = [...document.querySelectorAll('input,textarea,button')].filter(e =>
    /입력해|선택해/.test(e.getAttribute('placeholder') || e.innerText || ''));
  const res = {};
  for (const f of ctrls) {
    if ((f.getAttribute('placeholder') || '').includes('문서 제목')) continue;
    let c = f, label = '';
    for (let i = 0; i < 10 && c; i++) {
      c = c.parentElement;
      const first = ((c && c.innerText) || '').trim().split('\n')[0];
      if (first && !/입력해|선택해/.test(first)) { label = first.replace(/\s*\*$/, '').trim(); break; }
    }
    if (label && !(label in res)) { f.setAttribute('data-fx', label); res[label] = f.tagName; }
  }
  return res;
}
"""

# 각 라벨 블록의 현재 값 읽기
READ_JS = r"""
(labels) => {
  const out = {};
  const all = [...document.querySelectorAll('div')];
  for (const l of labels) {
    const c = all.filter(e => {
      const t = (e.innerText || '').trim();
      return (t.startsWith(l + '\n') && t.length < 300) ||
             (t === l && e.querySelector('textarea,input:not([type=file])'));
    }).sort((a, b) => a.innerText.length - b.innerText.length)[0];
    if (!c) { out[l] = null; continue; }
    const ta = c.querySelector('textarea,input:not([type=file])');
    out[l] = ta ? ta.value : c.innerText.trim().split('\n').slice(1).join(' ');
  }
  return out;
}
"""


def dup_keys(tpl, f):
    name = next((f[x["name"]] for x in tpl["fields"]
                 if x["type"] == "STRING" and NAME_HINT.search(x["name"]) and f.get(x["name"])), "")
    amt = next((f[x["name"]] for x in tpl["fields"] if x["type"] == "AMOUNT" and f.get(x["name"])), "")
    date = next((f[x["name"]] for x in tpl["fields"] if x["type"] == "DATE" and f.get(x["name"])), "")
    return name, (won(amt) if amt else ""), date


def find_existing(page, tpl, f):
    """내 문서함(진행중·완료) 카드에 같은 이름+금액(+날짜) 문서가 있는지."""
    name, amt, date = dup_keys(tpl, f)
    if not (name and amt):
        return []
    hits = []
    for tab in ("in-progress", "done"):
        page.goto(f"https://flex.team/workflow/archive/my?tab={tab}", wait_until="domcontentloaded")
        page.wait_for_timeout(4000)
        for line in page.inner_text("body").split("\n"):
            if name in line and amt in line and (not date or date in line):
                hits.append(line.strip()[:160])
    return hits


def validate(tpl, f):
    names = {x["name"]: x for x in tpl["fields"]}
    errs = [f"필수값 없음: {x['name']}" for x in tpl["fields"] if x["required"] and not str(f.get(x["name"], "")).strip()]
    for k, v in f.items():
        if k not in names:
            errs.append(f"양식에 없는 칸: {k}"); continue
        opts = names[k].get("options")
        if opts:
            vals = [s.strip() for s in str(v).split(",")] if names[k]["type"] == "MULTISELECT" else [v]
            errs += [f"'{k}' 값 '{x}' 이(가) 선택지에 없음" for x in vals if x not in opts]
    return errs


def main():
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(2)
    job = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    submit, force = "--submit" in sys.argv, "--force" in sys.argv
    tpl = flexlib.load_templates().get(job["templateKey"])
    if not tpl:
        print("[오류] templates.json 에 없는 양식입니다. flex_sync.py 를 먼저 실행하세요."); sys.exit(2)
    types = {x["name"]: x["type"] for x in tpl["fields"]}
    f = {k: str(v) for k, v in job["fields"].items() if str(v).strip()}
    errs = validate(tpl, f)
    if errs:
        print("[오류]", *errs, sep="\n  "); sys.exit(2)
    files = prepare_files(job.get("files", []))

    cfg = flexlib.load_config()
    flexlib.ensure_chrome(cfg)
    with sync_playwright() as p:
        b = p.chromium.connect_over_cdp(f"http://127.0.0.1:{cfg['cdp_port']}")
        page = flexlib.flex_page(b)
        page.bring_to_front()
        page.goto(BASE, wait_until="domcontentloaded"); page.wait_for_timeout(3500)
        if "auth/login" in page.url:
            print("[로그인 필요] 열린 크롬 창에서 flex 에 로그인해 주세요."); sys.exit(3)

        if not force:
            dup = find_existing(page, tpl, f)
            if dup:
                print("[중복 의심] 이미 올라간 문서가 있어 중단합니다:", *dup, sep="\n  - "); sys.exit(4)

        page.goto(BASE + "&workflow-action=create&workflow-template-key=" + job["templateKey"], wait_until="domcontentloaded")
        page.wait_for_timeout(5000)
        if not page.get_by_text("보내기", exact=True).count():
            print("[오류] 작성 폼이 열리지 않음:", page.url); sys.exit(2)
        tags = page.evaluate(TAG_JS)

        for label, val in f.items():
            if label not in tags:
                print(f"[오류] 폼에서 '{label}' 칸을 못 찾음. 찾은 칸: {list(tags)}"); sys.exit(2)
            loc = page.locator(f'[data-fx="{label}"]')
            kind = types.get(label, "STRING")
            if kind in ("SELECT", "MULTISELECT"):
                loc.click(); page.wait_for_timeout(700)
                for opt in ([s.strip() for s in val.split(",")] if kind == "MULTISELECT" else [val]):
                    page.get_by_text(opt, exact=True).last.click(); page.wait_for_timeout(400)
                if kind == "MULTISELECT":
                    page.keyboard.press("Escape")
                page.wait_for_timeout(300)
            elif kind == "DATE":
                loc.click(); page.wait_for_timeout(900)
                page.get_by_placeholder("날짜 입력").fill(val); page.wait_for_timeout(400)
                page.keyboard.press("Enter"); page.wait_for_timeout(500)
                page.keyboard.press("Escape"); page.wait_for_timeout(400)
            else:
                loc.click(); loc.fill(val); page.wait_for_timeout(150)
            page.evaluate(TAG_JS)   # 선택 후 DOM 이 바뀌므로 다시 표시

        if files:
            page.locator("input[type=file]").first.set_input_files(files)
            page.wait_for_timeout(4000)

        # 검증
        got = page.evaluate(READ_JS, list(f.keys()))
        body = page.inner_text("body")
        problems = []
        for k, v in f.items():
            g = (got.get(k) or "").replace(",", "").replace("원", "").strip()
            want = v.replace(",", "")
            if types.get(k) == "DATE":
                y, m, d = want.split("-")
                ok = any(s in g for s in (want, f"{int(y)}년 {int(m)}월 {int(d)}일", f"{y}. {m}. {d}", f"{y}.{m}.{d}"))
            elif types.get(k) == "MULTISELECT":
                ok = all(s.strip() in (got.get(k) or "") for s in v.split(","))
            else:
                ok = want in g
            print(f"  {'OK ' if ok else 'XX '} {k}: {got.get(k)!r}")
            if not ok: problems.append(k)
        for fp in files:
            ok = Path(fp).stem[:20] in body
            print(f"  {'OK ' if ok else 'XX '} 첨부: {Path(fp).name}")
            if not ok: problems.append("첨부:" + Path(fp).name)
        if problems:
            print("[검증 실패] 제출하지 않음:", problems); sys.exit(2)

        if not submit:
            print("[작성 완료·미제출] 크롬 창에서 확인 후 '보내기'를 누르거나 --submit 으로 다시 실행"); return

        page.get_by_text("보내기", exact=True).last.click(); page.wait_for_timeout(2500)
        for label in ["결재 요청", "요청하기", "확인", "보내기"]:
            btn = page.get_by_role("button", name=label, exact=True)
            if btn.count():
                try:
                    btn.last.click(timeout=1500); page.wait_for_timeout(1500); break
                except Exception:
                    pass
        page.wait_for_timeout(3000)
        if "workflow-action=create" in page.url and page.get_by_text("보내기", exact=True).count():
            print("[확인 필요] 보내기 후에도 폼이 남아 있음 — 크롬 창 확인"); sys.exit(2)
        dup = find_existing(page, tpl, f)
        print("[제출 완료]", dup[0] if dup else "(목록에서 문서를 찾지 못함 — flex 에서 확인)")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
