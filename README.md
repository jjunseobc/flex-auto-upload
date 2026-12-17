# flex-auto-upload

[flex](https://flex.team) 전자결재(지급 요청 등)를 **증빙 파일만 넣으면 Claude가 읽고 채워 주는** 로컬 도구입니다.

1. 세금계산서·견적서·사업자등록증·통장사본을 끌어다 놓는다
2. Claude가 파일을 읽고 **양식 선택 + 입력값 + 첨부 이름**을 제안한다
3. 값을 확인·수정하고 **[flex에 채워보기]** → 내 크롬에 채워진 폼을 확인한 뒤 **[제출]**

제출은 사람이 확인 버튼을 눌러야만 됩니다.

**화면**: https://jjunseobc.github.io/flex-auto-upload/ (GitHub Pages)
**작업**: 각자 PC의 작은 실행기(`run.cmd`)가 처리 — 화면은 GitHub에서 열리지만 flex 로그인·파일·Claude 분석은 PC 밖으로 나가지 않습니다.

```
GitHub Pages 화면 ──(fetch)──▶ 127.0.0.1:8812 PC 실행기 ──CDP──▶ 내 크롬(flex 로그인) 
                                        └──▶ claude -p (내 Claude Code 로그인)
```

## 보안 설계

- **각자 PC에서만 동작합니다.** 서버가 없고, flex 계정 정보(아이디·비밀번호·토큰)를 저장하거나 다루지 않습니다.
  각자 자기 크롬(전용 프로필)에 직접 flex 로그인을 해 두면, Playwright가 그 크롬에 CDP로 붙어 화면을 조작합니다.
- **회사 정보는 저장소에 없습니다.** 결재 양식(이름·입력칸·선택지)은 실행할 때 각자 flex에서 불러와
  `templates.json`에 저장하며, 이 파일과 `config.json`, `rules.md`, 작업 기록 `jobs/`는 `.gitignore`로 제외됩니다.
- **Claude는 각자 PC의 Claude Code 로그인을 사용합니다**(`claude -p` 헤드리스). API 키를 저장하지 않으며,
  Claude에게는 **Read 도구만** 허용하고 업로드한 파일이 있는 작업 폴더만 열어 줍니다. 파일 안의 지시문은 무시하도록 지시합니다.
- **PC 실행기 보호**: `127.0.0.1`에만 바인딩. Host 가 localhost 가 아니면 거부(DNS 리바인딩 차단).
  Origin 은 localhost 와 `config.json` 의 `allowed_origins`(기본: 이 저장소의 GitHub Pages)만 허용(CORS). POST 는 커스텀 헤더(`X-Flex-Tool`) 필수 →
  다른 웹사이트가 몰래 요청을 보내 제출시키는 것을 막습니다. 첨부는 해당 작업 폴더 안의 파일만 허용합니다.
- 업로드한 파일은 GitHub Pages 가 아니라 **브라우저에서 PC 실행기로 바로** 전달됩니다(인터넷으로 나가지 않음).
- 포크해서 쓰는 경우 `allowed_origins`·`ui_url` 을 자기 Pages 주소로 바꾸세요.
- 크롬 디버그 포트는 `127.0.0.1`에만 열립니다. 이 크롬 프로필에는 flex 외의 개인 계정으로 로그인하지 않는 것을 권장합니다.

## 준비물

- Windows (macOS 도 대부분 동작하지만 `run.cmd` 대신 `python flex_server.py` 로 실행)
- Python 3.10+, Google Chrome
- [Claude Code](https://claude.com/claude-code) 설치 후 로그인 (`claude` 명령이 동작해야 함)

```powershell
pip install -r requirements.txt
```

## 사용법

0. 저장소를 **Code → Download ZIP** 으로 받아 압축 해제 (또는 `git clone`)
1. **`install.cmd` 더블클릭 (1회)** — 관리자 권한 불필요, 현재 사용자에게만 등록
   - PC에 로그인하면 실행기가 **창 없이 자동으로 켜집니다** (로그: `server.log`)
   - 전용 링크 `flex-auto-upload://` 를 등록해서, 실행기가 꺼져 있으면 사이트의 **[실행기 켜기]** 버튼으로 깨웁니다
     (처음엔 크롬이 "flex-auto-upload 열기"를 물어요 → **항상 허용** 체크 후 열기)
   - 바탕화면에 **「flex 실행기 켜기」** 바로가기를 만듭니다. 크롬에서 버튼이 안 먹으면 이걸 더블클릭하세요
   - 실행기는 이미 켜져 있으면 두 번 뜨지 않습니다. 제거: `install.cmd --uninstall`
   - 이후엔 https://jjunseobc.github.io/flex-auto-upload/ 만 열면 됩니다
     (크롬이 "로컬 네트워크 접근"을 물으면 **허용**. 설치 없이 한 번만 쓰려면 `run.cmd`, 로컬 화면은 `run.cmd local` → `http://localhost:8812/`)
2. **[flex 크롬 열기]** → 열린 크롬 창에서 flex 에 **직접 로그인** (처음 1회, 이후 유지)
3. **[flex 양식 불러오기]** → 내 flex 의 결재 양식이 `templates.json` 에 저장됩니다.
   기본으로 태그에 '비용'이 들어간 양식을 쓰며, **사용할 양식 고르기**에서 바꿀 수 있습니다
4. (선택) 브랜드 선택 → 파일 넣기 → **[Claude로 분석]** → 값 확인 → **[flex에 채워보기]** → **[확인했어요 · 제출]**

### 회사별 규칙

`rules.example.md` 를 `rules.md` 로 복사해 "이런 비용은 이 양식", "지불사업장 표기" 같은 규칙을 적으면 Claude가 따릅니다.

### 설정 (`config.json`)

| 키 | 기본값 | 설명 |
|---|---|---|
| `cdp_port` | 9222 | 크롬 디버그 포트 |
| `chrome_profile` | `~/flex-auto-upload-chrome` | 전용 크롬 프로필 폴더(평소 크롬과 분리) |
| `chrome_path` | 자동 탐색 | 크롬 실행 파일 경로 |
| `server_port` | 8812 | 화면 주소 포트 |
| `claude_model` | sonnet | 분석에 쓸 Claude 모델 |
| `enabled_templates` | `[]` | 사용할 양식 키 목록(비우면 '비용' 태그 양식 전체) |
| `allowed_origins` | `["https://jjunseobc.github.io"]` | PC 실행기를 부를 수 있는 웹 화면 출처 |
| `ui_url` | 이 저장소 Pages 주소 | 참고용 화면 주소 |

## 명령줄로 쓰기

```powershell
python flex_sync.py                                  # 양식 불러오기
python flex_extract.py 브랜드명 a.pdf b.png > job.json  # Claude 분석
python flex_upload.py job.json                       # 채우기만(미제출)
python flex_upload.py job.json --submit              # 검증 후 제출
```

`flex_upload.py` 종료코드: 0 성공 / 2 입력·검증 오류 / 3 flex 로그인 필요 / 4 중복 의심(내 문서함에 같은 업체·금액 문서가 있음, `--force` 로 무시)

## 동작 방식

- 양식 정보: flex 웹이 쓰는 `approval-document-template` API 를 로그인된 브라우저 안에서 호출
- 폼 입력: 입력칸을 **순서가 아니라 라벨 텍스트**로 찾아서 채움 → 양식에 칸이 추가돼도 안전
- 채운 뒤 값과 첨부를 다시 읽어 검증하고, 하나라도 다르면 제출하지 않음

flex 의 화면·내부 API 가 바뀌면 동작이 깨질 수 있습니다. 비공식 도구이며 flex 와 관련이 없습니다.

## 라이선스

MIT
