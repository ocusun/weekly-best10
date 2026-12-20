# 주간 베스트 10 (영화·OTT·책·음악) — GitHub Pages 자동 업데이트 패키지

2026년 12월 3주차(12.21 KST 기준) 검증 데이터로 시작하는 **주간 베스트 10** 크로스미디어 큐레이션 웹 사이트입니다. GitHub Pages로 무료 호스팅하고, GitHub Actions로 매주 월요일 오전 9시(KST)마다 `data/weekly.json`을 자동으로 갱신할 수 있습니다.

## 폴더 구조

```text
.
├── index.html                           # 메인 웹 페이지 (data/weekly.json 동적 로드)
├── data/
│   ├── weekly.json                      # 4개 부문 40선 랭킹·페어링·메타데이터
│   └── ott_override.json                # OTT 부문 수동 큐레이션용 파일
├── scripts/
│   └── update_weekly.py                 # 주간 자동 업데이트 Python 3 스크립트 (표준 라이브러리 전용)
├── .github/
│   └── workflows/
│       └── weekly-update.yml            # 매주 월요일 09:00 KST 실행 워크플로
└── README.md
```

## 1. GitHub 저장소 생성 및 파일 업로드

1. [GitHub](https://github.com/new)에서 새 공개(Public) 저장소를 만듭니다 (예: `weekly-best10`).
2. 압축을 푼 폴더 안의 **모든 파일과 숨김 폴더(`.github` 포함)**를 저장소 루트에 업로드합니다.
   - 웹 UI에서 업로드할 경우 `.github` 폴더가 누락되지 않도록 주의하세요.
   - 터미널 사용 시:
     ```bash
     git init
     git add .
     git commit -m "feat: initial weekly best 10 site"
     git branch -M main
     git remote add origin https://github.com/<내아이디>/<저장소명>.git
     git push -u origin main
     ```

## 2. GitHub Pages 배포 활성화

1. 저장소 상단 **Settings → Pages**로 이동합니다.
2. **Build and deployment → Source**를 `Deploy from a branch`로 선택합니다.
3. **Branch**를 `main`, 폴더를 `/ (root)`로 지정하고 **Save**를 누릅니다.
4. 약 1~2분 뒤 `https://<내아이디>.github.io/<저장소명>/` 주소로 접속할 수 있습니다.

## 3. 무료 API 키 발급 및 GitHub Secrets 등록 (모두 선택 사항)

API 키가 없어도 **오류 없이 정상 동작**합니다. 키를 등록하면 해당 부문만 추가로 자동 갱신됩니다.

저장소의 **Settings → Secrets and variables → Actions → New repository secret**에서 아래 이름으로 등록하세요.

| Secret 이름 | 용도 | 발급처 (무료) | 미등록 시 동작 |
| :--- | :--- | :--- | :--- |
| `KOBIS_API_KEY` | 영화 주간 박스오피스 TOP 10 | 영화진흥위원회 KOBIS Open API | 기존 영화 순위 유지 |
| `ALADIN_TTB_KEY` | 책 종합 베스트셀러 TOP 10 | 알라딘 Open API (TTB) | 기존 도서 순위 유지 |
| `GEMINI_API_KEY` | ‘왜 떴을까?’, 10초 코멘트, 페어링 자동 생성 | Google AI Studio | 기존/기본 코멘트 유지 |

> 음악 부문은 별도 키가 필요 없는 **한국 Apple Music 공식 Top Songs RSS**를 사용합니다.

## 4. 수동 테스트 실행

1. 저장소 상단 **Actions** 탭을 클릭합니다.
2. 왼쪽 목록에서 **Weekly Best 10 Auto Update**를 선택합니다.
3. 오른쪽 **Run workflow → Run workflow** 버튼을 눌러 즉시 실행합니다.
4. `data/weekly.json`에 변경 사항이 있으면 봇이 자동으로 커밋·푸시하고, 잠시 뒤 GitHub Pages에 반영됩니다.

## 5. 로컬에서 미리보기

`index.html`은 `fetch('./data/weekly.json')`을 사용하므로 파일을 더블 클릭(`file://`)하면 브라우저 보안 정책 때문에 데이터가 차단됩니다. 로컬에서 테스트할 때는 폴더 안에서 아래 명령어를 실행하세요.

```bash
python3 -m http.server 8000
# 브라우저에서 http://localhost:8000 접속
```

## 6. 주의사항 (크롤링 금지 · OTT 수동 관리)

- **비공식 크롤링 없음**: 넷플릭스·티빙·멜론·교보문고 등의 웹 페이지를 무단 스크래핑하지 않으며, 공식 Open API와 공개 RSS만 사용합니다.
- **OTT 수동 업데이트**: `data/ott_override.json`의 `items` 배열과 `date`, `sourceNote`를 수정해 푸시하면 다음 자동 실행(또는 수동 실행) 때 `data/weekly.json`에 안전하게 반영됩니다. 파일을 비우거나 삭제해도 기존 OTT 순위는 사라지지 않습니다.
- **데이터 보호**: 일부 API가 일시적으로 실패하거나 빈 배열을 반환해도 기존 정상 데이터를 덮어쓰지 않도록 설계되어 있습니다.
