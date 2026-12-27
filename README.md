# 하루한칸 × 주간 베스트 10 (한국·글로벌 영화·OTT·책·음악)

2026년 12월 4주차(**2026.12.27(일) 09:00 KST 집계**) 기준 **한국 4개 부문(40선) + 글로벌 2개 부문(글로벌 영화·글로벌 넷플릭스 20선)**을 한눈에 큐레이션하는 GitHub Pages + GitHub Actions 자동 업데이트 패키지입니다.

## 주요 변경 사항 (2026.12.27 업데이트)
- **업데이트 일정 변경**: 매주 **일요일 오전 9시(KST)** 자동 실행 (`cron: '0 0 * * 0'`, UTC 일요일 00:00)
- **글로벌 TOP 10 추가**: `영화` 탭과 `OTT` 탭 안에서 **한국 TOP 10 ↔ 글로벌 TOP 10** 전환 지원
  - 글로벌 영화: Box Office Mojo (2026.12.26 기준)
  - 글로벌 넷플릭스: FlixPatrol World TV Shows (2026.12.25~26 기준)
- **감사 항목 반영**: `sourcesSummary` 중복 표기 제거, `categoryMeta.all.date` 자동 동기화, 음악 차트 기본 코멘트 개선, `<title>`·`og:title` 통일 및 `canonical` 유지

## 폴더 구조

```text
.
├── index.html                           # 메인 웹 페이지 (data/weekly.json 동적 로드)
├── data/
│   ├── weekly.json                      # 한국 40선 + 글로벌 20선 (총 60선)
│   ├── ott_override.json                # 한국 OTT 수동 업데이트용
│   └── global_override.json             # 글로벌 영화·글로벌 넷플릭스 수동 업데이트용
├── scripts/
│   └── update_weekly.py                 # 자동 업데이트 Python 3 스크립트
├── .github/
│   └── workflows/
│       └── weekly-update.yml            # 매주 일요일 09:00 KST 실행 워크플로
└── README.md
```

## 자동 업데이트 vs. 수동/Secret 필요 부문

| 부문 | 자동 갱신 방식 | API 키 필요 여부 |
| :--- | :--- | :--- |
| 음악 (Apple Music KR) | 공식 Most Played Top Songs RSS 자동 수집 | **불필요 (완전 자동)** |
| 영화 (한국 KOBIS) | KOBIS Open API 주간 박스오피스 | `KOBIS_API_KEY` (선택) |
| 책 (알라딘) | 알라딘 Open API 종합 베스트셀러 | `ALADIN_TTB_KEY` (선택) |
| AI 코멘트·페어링 | Gemini REST API | `GEMINI_API_KEY` (선택) |
| 한국 OTT / 글로벌 영화·글로벌 넷플릭스 | `data/ott_override.json`, `data/global_override.json` | 수동 갱신 (스크래핑 금지) |

## 적용 방법
1. 기존 저장소(`ocusun/weekly-best10`)에 압축을 푼 파일을 덮어쓰기 업로드하고 커밋합니다 (`.github/workflows/weekly-update.yml` 포함).
2. **Actions → Weekly Best 10 Auto Update → Run workflow**로 수동 실행해 정상 커밋 여부를 확인하세요.
