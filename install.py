# -*- coding: utf-8 -*-
"""PC 실행기 자동 시작 설정 (Windows, 관리자 권한 불필요 — 현재 사용자 레지스트리만 사용)

python install.py            설치: ① 로그인할 때 실행기 자동 시작  ② 사이트에서 깨울 수 있는 전용 링크 flex-auto-upload:// 등록
python install.py --uninstall  둘 다 제거

실행기는 창 없이(pythonw) 돌아가며 127.0.0.1 에서만 접속을 받는다. 로그는 server.log.
전용 링크는 실행기를 켜기만 하고, 링크에 붙은 값은 전혀 쓰지 않는다.
"""
import subprocess, sys, winreg
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCHEME = "flex-auto-upload"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "FlexAutoUpload"


def pythonw():
    p = Path(sys.executable).with_name("pythonw.exe")
    if not p.exists():
        sys.exit("pythonw.exe 를 찾지 못했습니다: " + str(p))
    return str(p)


def command():
    return f'"{pythonw()}" "{HERE / "flex_server.py"}"'


def install():
    cmd = command()
    # ① 로그인 시 자동 시작
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, cmd)
    # ② 전용 링크 flex-auto-upload://  (사이트의 [실행기 켜기] 가 이 링크를 연다)
    base = rf"Software\Classes\{SCHEME}"
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, base) as k:
        winreg.SetValueEx(k, "", 0, winreg.REG_SZ, "URL:flex auto upload")
        winreg.SetValueEx(k, "URL Protocol", 0, winreg.REG_SZ, "")
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, base + r"\shell\open\command") as k:
        winreg.SetValueEx(k, "", 0, winreg.REG_SZ, cmd)
    # 지금 바로 한 번 켜기(이미 켜져 있으면 실행기가 알아서 종료)
    subprocess.Popen([pythonw(), str(HERE / "flex_server.py")], cwd=str(HERE))
    print("설치 완료")
    print("  - 로그인할 때 실행기가 자동으로 켜집니다(창 없음)")
    print(f"  - 사이트에서 꺼진 실행기를 깨울 수 있습니다({SCHEME}://)")
    print("  - 지금 실행기를 켰습니다")


def uninstall():
    for root, path, name in [(winreg.HKEY_CURRENT_USER, RUN_KEY, RUN_NAME)]:
        try:
            with winreg.OpenKey(root, path, 0, winreg.KEY_SET_VALUE) as k:
                winreg.DeleteValue(k, name)
        except FileNotFoundError:
            pass
    for sub in [r"\shell\open\command", r"\shell\open", r"\shell", ""]:
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, rf"Software\Classes\{SCHEME}{sub}")
        except FileNotFoundError:
            pass
    print("제거 완료 (켜져 있는 실행기는 작업 관리자에서 pythonw 를 끄거나 재부팅하면 꺼집니다)")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.platform != "win32":
        sys.exit("Windows 전용입니다. macOS/Linux 는 python flex_server.py 로 실행하세요.")
    uninstall() if "--uninstall" in sys.argv else install()
