#!/usr/bin/env python3
"""Weekly Best 10 automatic updater (standard library only).

Updates data/weekly.json safely without overwriting valid data with empty arrays
when an optional API key is missing or an external endpoint fails.

Supported optional environment variables (set as GitHub Repository Secrets):
  - KOBIS_API_KEY   : 영화진흥위원회 KOBIS Open API key (weekly/weekend box office)
  - ALADIN_TTB_KEY  : 알라딘 Open API TTB key (Bestseller Top 10)
  - GEMINI_API_KEY  : Gemini API key (optional AI commentary & cross-media pairings)

Music uses the public Korea Apple Music Top Songs RSS feed (no API key required).
OTT uses data/ott_override.json for clean, scraping-free manual curation.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys
import urllib.error
from email.utils import parsedate_to_datetime
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_FILE = ROOT_DIR / "data" / "weekly.json"
OTT_OVERRIDE_FILE = ROOT_DIR / "data" / "ott_override.json"
GLOBAL_OVERRIDE_FILE = ROOT_DIR / "data" / "global_override.json"

KST = dt.timezone(dt.timedelta(hours=9))
USER_AGENT = "WeeklyBest10Bot/1.0 (+https://github.com)"
TIMEOUT_SECONDS = 20

APPLE_MUSIC_RSS_URL = (
    "https://rss.applemarketingtools.com/api/v2/kr/music/most-played/10/songs.json"
)
APPLE_MUSIC_CHART_URL = "https://music.apple.com/kr/new/top-charts"
APPLE_MUSIC_LABEL = "음악 · Apple Music KR"
APPLE_MUSIC_TITLE = "Apple Music KR 인기곡 TOP 10"
KOBIS_LABEL = "영화 · KOBIS"
ALADIN_LABEL = "책 · 알라딘"
KOBIS_WEEKLY_URL = (
    "http://www.kobis.or.kr/kobisopenapi/webservice/rest/boxoffice/searchWeeklyBoxOfficeList.json"
)
ALADIN_LIST_URL = "https://www.aladin.co.kr/ttb/api/ItemList.aspx"
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")


def log(msg: str) -> None:
    print(f"[update_weekly] {msg}", flush=True)


def http_get_json(url: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    if params:
        sep = "&" if "?" in url else "?"
        url = f"{url}{sep}{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as resp:
        raw = resp.read().decode("utf-8")
    # Aladin JS output may occasionally have a trailing semicolon.
    raw = raw.strip().rstrip(";")
    return json.loads(raw)


def http_post_json(url: str, payload: dict[str, Any]) -> dict[str, Any]:
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as resp:
        return json.loads(resp.read().decode("utf-8"))


def kst_issue_label(now_kst: dt.datetime) -> str:
    # Monday-based week-of-month approximation (e.g., 2026년 12월 3주차)
    week_num = (now_kst.day - 1) // 7 + 1
    return f"{now_kst.year}년 {now_kst.month}월 {week_num}주차"


def normalize_title(title: str) -> str:
    return re.sub(r"\s+", "", title).lower()


def normalize_feed_date(value: Any, fallback: dt.datetime | None = None) -> str:
    """Normalize an RSS date (RFC 2822 or ISO) to dotted YYYY.MM.DD.

    Apple Music RSS returns RFC 2822 values such as
    "Sun, 20 Dec 2026 07:00:00 +0900". Slicing the raw string cut the date
    off mid-month, so parse the value explicitly instead. All display dates
    on the site use YYYY.MM.DD (e.g. 2026.12.20).
    """
    raw = str(value or "").strip()
    if raw:
        try:
            return parsedate_to_datetime(raw).strftime("%Y.%m.%d")
        except (TypeError, ValueError, OverflowError):
            pass
        try:
            return dt.datetime.fromisoformat(raw.replace("Z", "+00:00")).strftime("%Y.%m.%d")
        except ValueError:
            pass
        match = re.search(r"\d{4}-\d{2}-\d{2}", raw)
        if match:
            return match.group(0).replace("-", ".")
        try:
            return dt.datetime.strptime(raw, "%Y.%m.%d").strftime("%Y.%m.%d")
        except ValueError:
            pass
    base = fallback or dt.datetime.now(KST)
    return base.strftime("%Y.%m.%d")


def format_dot_date(value: Any) -> str:
    """Convert YYYY-MM-DD / YYYYMMDD occurrences in a display string to YYYY.MM.DD."""
    text = str(value or "").strip()
    if not text:
        return ""
    if re.fullmatch(r"\d{8}", text):
        return f"{text[:4]}.{text[4:6]}.{text[6:8]}"
    text = re.sub(r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)", r"\1.\2.\3", text)
    text = re.sub(r"(?<!\d)(\d{4})(\d{2})(\d{2})(?!\d)", r"\1.\2.\3", text)
    return text


def format_kobis_range(show_range: Any) -> str:
    """Format a KOBIS showRange (e.g. 20261214~20261220) as YYYY.MM.DD~MM.DD."""
    raw = str(show_range or "").strip()
    match = re.fullmatch(r"(\d{4})(\d{2})(\d{2})~(\d{4})(\d{2})(\d{2})", raw)
    if match:
        if match.group(1) == match.group(4):
            return f"{match.group(1)}.{match.group(2)}.{match.group(3)}~{match.group(5)}.{match.group(6)}"
        return (
            f"{match.group(1)}.{match.group(2)}.{match.group(3)}~"
            f"{match.group(4)}.{match.group(5)}.{match.group(6)}"
        )
    return format_dot_date(raw)


def extract_release_date(value: Any) -> str:
    """Return a release date in YYYY.MM.DD from an RSS releaseDate value."""
    raw = str(value or "").strip()
    if not raw:
        return ""
    match = re.search(r"\d{4}[-.]\d{2}[-.]\d{2}", raw)
    if match:
        return match.group(0).replace("-", ".")
    match = re.search(r"\d{4}\d{2}\d{2}", raw)
    if match:
        return format_dot_date(match.group(0))
    return raw


def release_year(release: str) -> int | None:
    match = re.match(r"(\d{4})", str(release or ""))
    return int(match.group(1)) if match else None


def source_label_changed(prev_label: Any, new_label: str) -> bool:
    """True when the category's source label differs from the previous weekly.json.

    Rank-change badges (▲/▼/NEW) are only valid when comparing the same source
    across weeks. If the source label changed, the old ranks are not comparable.
    """
    return str(prev_label or "").strip() != str(new_label or "").strip()


def strip_source_prefix(date_text: Any, label: str) -> str:
    """Drop a duplicated source name from the start of a date caption.

    e.g. label "음악 · Apple Music KR" + date "Apple Music KR 2026.12.20 기준"
    becomes "2026.12.20 기준".
    """
    text = str(date_text or "").strip()
    if not text:
        return ""
    source_name = label.split("·", 1)[1].strip() if "·" in label else label.strip()
    candidates = [source_name]
    if source_name:
        candidates.append(source_name.split()[0])
    for candidate in candidates:
        if candidate and text.startswith(candidate):
            return text[len(candidate):].lstrip(" ·-")
    return text


def normalize_display_date(date_text: Any, label: str = "") -> str:
    """Normalize a category date caption to a non-duplicated YYYY.MM.DD form."""
    text = str(date_text or "").strip()
    if label:
        text = strip_source_prefix(text, label)
    return format_dot_date(text)


def build_sources_summary(category_meta: dict[str, Any]) -> str:
    """Build the footer source summary without repeating the source name twice."""
    parts: list[str] = []
    for cat in ("movie", "movieGlobal", "ott", "ottGlobal", "book", "music"):
        cm = category_meta.get(cat) or {}
        label = str(cm.get("label") or "").strip()
        if not label:
            continue
        date_text = normalize_display_date(cm.get("date"), label)
        parts.append(f"{label}({date_text})" if date_text else label)
    return " · ".join(parts)


def compute_rank_change(
    title: str, new_rank: int, prev_map: dict[str, int], allow_compare: bool = True
) -> tuple[str, str]:
    if not allow_compare:
        return "steady", "—"
    key = normalize_title(title)
    if not prev_map or key not in prev_map:
        return "new", "NEW"
    prev_rank = prev_map[key]
    diff = prev_rank - new_rank
    if diff > 0:
        return "up", f"▲{diff}"
    if diff < 0:
        return "down", f"▼{abs(diff)}"
    return "steady", "—"


MUSIC_COMMENT_TEMPLATES = {
    1: "이번 주 한국 Apple Music 인기곡 차트 정상. 지금 가장 먼저 눌러 듣는 1순위 트랙입니다.",
    2: "2위 자리의 강력한 경쟁자. 한 번 들으면 흐름을 따라 부르게 되는 트랙입니다.",
    3: "상위 3위권을 지키는 곡. 발매 직후부터 꾸준히 재생을 모으며 TOP 3에 안착했습니다.",
    4: "TOP 5 안정권에 든 곡. 리듬감 있는 사운드로 플레이리스트를 채워 줍니다.",
    5: "TOP 5에 자리한 인기 트랙. 매일의 플레이리스트에서 꾸준히 재생되고 있습니다.",
    6: "중위권을 지키는 롱런 트랙. 입소문을 타고 오래 재생되는 곡입니다.",
    7: "7위에서 꾸준한 존재감을 보이는 곡. 한 번 들으면 멈추기 어려운 흐름입니다.",
    8: "8위에 오른 인기 트랙. 오랜 팬과 새 청취자를 함께 불러들이고 있습니다.",
    9: "9위에 자리한 인기 트랙. 꾸준한 재생으로 TOP 10을 지키고 있습니다.",
    10: "10위권을 지키는 트랙. 차트 마지막 자리까지 놓치기 아까운 곡입니다.",
}

MUSIC_WHY_BY_RANK = {
    1: "한국 Apple Music 인기 곡 차트({updated}) 1위. 이번 주 가장 많이 재생된 곡입니다.",
    2: "한국 Apple Music 인기 곡 차트({updated}) 2위. 상위권 경쟁의 한가운데에 서 있습니다.",
    3: "한국 Apple Music 인기 곡 차트({updated}) 3위로 상위 3위권에 안착했습니다.",
    4: "한국 Apple Music 인기 곡 차트({updated}) 4위. TOP 5 안에서 꾸준히 재생되고 있습니다.",
    5: "한국 Apple Music 인기 곡 차트({updated}) 5위. TOP 5를 지키며 롱런 중입니다.",
    6: "한국 Apple Music 인기 곡 차트({updated}) 6위. 중위권에서 꾸준히 회자되고 있습니다.",
    7: "한국 Apple Music 인기 곡 차트({updated}) 7위. 꾸준한 재생으로 순위를 지키고 있습니다.",
    8: "한국 Apple Music 인기 곡 차트({updated}) 8위. 10위권 안에서 꾸준한 인기를 이어가고 있습니다.",
    9: "한국 Apple Music 인기 곡 차트({updated}) 9위. 식지 않는 재생으로 TOP 10을 지키고 있습니다.",
    10: "한국 Apple Music 인기 곡 차트({updated}) 10위. 10위권을 지키며 꾸준히 사랑받고 있습니다.",
}


def music_why_template(rank: int, updated: str) -> str:
    template = MUSIC_WHY_BY_RANK.get(rank, "한국 Apple Music 인기 곡 차트({updated}) {rank}위를 기록했습니다.")
    return template.format(updated=updated, rank=rank)


def music_comment_template(
    rank: int, genre: str, release: str, now_kst: dt.datetime | None = None
) -> str:
    """Pick a comment template by rank band, genre and release age."""
    base = MUSIC_COMMENT_TEMPLATES.get(rank, "한국 Apple Music 인기곡 차트 TOP 10에 오른 트랙입니다.")
    year = release_year(release)
    current_year = (now_kst or dt.datetime.now(KST)).year
    if year is not None and current_year - year >= 5:
        return (
            f"{year}년 발매곡이 {current_year - year}년 만에 {rank}위에 오른 역주행의 주인공. "
            "시간을 건너 다시 사랑받는 스테디 트랙입니다."
        )
    if genre == "록":
        return f"록 사운드가 살아 있는 {rank}위 트랙. 밴드 편성의 힘이 그대로 전해지는 곡입니다."
    if genre and genre not in ("K-Pop", "음악"):
        return f"{genre} 색깔이 뚜렷한 {rank}위 트랙. 차트 안에서 장르의 폭을 넓혀 줍니다."
    return base


def format_int(value: str | int | None) -> str:
    try:
        return f"{int(value):,}"
    except (TypeError, ValueError):
        return "-"


def fetch_kobis_movies(
    api_key: str,
    prev_items: list[dict[str, Any]],
    now_kst: dt.datetime,
    source_changed: bool = False,
) -> tuple[list[dict[str, Any]], str, str] | None:
    if not api_key:
        log("KOBIS_API_KEY not set — preserving existing movie rankings.")
        return None

    # KOBIS weekly box office finalizes previous Mon-Sun on Monday.
    # Query last Sunday (yesterday if run on Sunday 09:00 KST).
    target_date = (now_kst - dt.timedelta(days=1)).strftime("%Y%m%d")
    try:
        data = http_get_json(
            KOBIS_WEEKLY_URL,
            {
                "key": api_key,
                "targetDt": target_date,
                "weekGb": "0",  # 0: 주간 (월~일)
            },
        )
        result = data.get("boxOfficeResult") or {}
        rows = result.get("weeklyBoxOfficeList") or []
        if len(rows) < 5:
            log(f"KOBIS returned too few rows ({len(rows)}) — skipping update.")
            return None

        prev_by_title = {normalize_title(r["title"]): r["rank"] for r in prev_items}
        prev_detail_by_title = {normalize_title(r["title"]): r for r in prev_items}
        show_range = result.get("showRange", target_date)
        show_display = format_kobis_range(show_range)

        items: list[dict[str, Any]] = []
        for idx, row in enumerate(rows[:10], start=1):
            title = (row.get("movieNm") or "").strip()
            if not title:
                continue
            rank = int(row.get("rank") or idx)
            open_dt = (row.get("openDt") or "").strip()
            audi_cnt = format_int(row.get("audiCnt"))
            audi_acc = format_int(row.get("audiAcc"))
            sales_share = row.get("salesShare")

            rank_int = int(row.get("rankInten") or 0)
            old_new = (row.get("rankOldAndNew") or "").upper()
            if source_changed:
                # Source changed: do not carry over rank-change badges from old data.
                change_type, change_text = "steady", "—"
            elif old_new == "NEW":
                change_type, change_text = "new", "NEW"
            elif rank_int > 0:
                change_type, change_text = "up", f"▲{rank_int}"
            elif rank_int < 0:
                change_type, change_text = "down", f"▼{abs(rank_int)}"
            else:
                change_type, change_text = compute_rank_change(title, rank, prev_by_title)

            existing = prev_detail_by_title.get(normalize_title(title))
            metrics = [f"주간 관객 {audi_cnt}명", f"누적 {audi_acc}명"]
            if sales_share:
                metrics.append(f"점유율 {sales_share}%")

            items.append(
                {
                    "id": f"movie-{rank}",
                    "cat": "movie",
                    "rank": rank,
                    "changeType": change_type,
                    "changeText": change_text,
                    "title": title,
                    "creator": (existing or {}).get("creator") or (f"개봉 {open_dt}" if open_dt else "극장 상영작"),
                    "genre": (existing or {}).get("genre") or "영화",
                    "metrics": metrics,
                    "why": (existing or {}).get("why") or f"KOBIS 주간 박스오피스 집계({show_display}) 기준 주간 관객 {audi_cnt}명을 동원했습니다.",
                    "comment": (existing or {}).get("comment") or "극장가 상위권을 유지하며 꾸준히 관객 선택을 받고 있는 화제작.",
                    "deep": (existing or {}).get("deep") or f"영화진흥위원회 KOBIS 집계 기간({show_display}) 기준 누적 관객 {audi_acc}명을 기록 중입니다.",
                    "query": f"{title} 영화",
                }
            )

        if len(items) < 5:
            return None
        # The label ("영화 · KOBIS") already carries the source name, so the
        # date caption must not repeat "KOBIS" inside parentheses.
        date_str = f"{show_display} 주간 기준"
        source_note = f"영화진흥위원회 KOBIS Open API 주간 박스오피스({show_display}) 자동 집계 데이터입니다."
        log(f"Fetched {len(items)} movie items from KOBIS ({show_display}).")
        return items, date_str, source_note
    except Exception as exc:
        log(f"KOBIS fetch failed safely: {exc}")
        return None


def fetch_aladin_books(
    ttb_key: str,
    prev_items: list[dict[str, Any]],
    now_kst: dt.datetime,
    source_changed: bool = False,
) -> tuple[list[dict[str, Any]], str, str] | None:
    if not ttb_key:
        log("ALADIN_TTB_KEY not set — preserving existing book rankings.")
        return None

    try:
        data = http_get_json(
            ALADIN_LIST_URL,
            {
                "ttbkey": ttb_key,
                "QueryType": "Bestseller",
                "MaxResults": 10,
                "start": 1,
                "SearchTarget": "Book",
                "output": "JS",
                "Version": "20131101",
            },
        )
        rows = data.get("item") or []
        if len(rows) < 5:
            log(f"Aladin returned too few rows ({len(rows)}) — skipping update.")
            return None

        prev_by_title = {normalize_title(r["title"]): r["rank"] for r in prev_items}
        prev_detail_by_title = {normalize_title(r["title"]): r for r in prev_items}

        items: list[dict[str, Any]] = []
        for idx, row in enumerate(rows[:10], start=1):
            raw_title = (row.get("title") or "").strip()
            # Keep concise title before " - " subtitle when very long
            title = raw_title.split(" - ")[0].strip() if " - " in raw_title else raw_title
            if not title:
                continue
            rank = int(row.get("bestRank") or idx)
            author = (row.get("author") or "").strip()
            publisher = (row.get("publisher") or "").strip()
            category_name = (row.get("categoryName") or "도서").split(">")
            genre = category_name[1].strip() if len(category_name) > 1 else category_name[0].strip()
            desc = (row.get("description") or "").strip()
            link = (row.get("link") or "").strip()

            change_type, change_text = compute_rank_change(
                title, rank, prev_by_title, allow_compare=not source_changed
            )
            existing = prev_detail_by_title.get(normalize_title(title))
            creator_str = f"{author} · {publisher}" if publisher else author

            items.append(
                {
                    "id": f"book-{rank}",
                    "cat": "book",
                    "rank": rank,
                    "changeType": change_type,
                    "changeText": change_text,
                    "title": title,
                    "creator": creator_str or "국내도서",
                    "genre": genre or "도서",
                    "metrics": [f"알라딘 베스트 {rank}위", publisher or "종합 베스트셀러"],
                    "why": (existing or {}).get("why") or (desc[:90] + ("…" if len(desc) > 90 else "") if desc else "알라딘 주간 베스트셀러 상위권에 오른 화제작입니다."),
                    "comment": (existing or {}).get("comment") or "독자 반응이 빠르게 모이며 이번 주 서점가를 대표하는 한 권.",
                    "deep": (existing or {}).get("deep") or (desc or f"{author} 저자의 작품으로 알라딘 종합 베스트셀러 {rank}위를 기록했습니다."),
                    "query": f"{title} 책",
                    "url": link if link.startswith("http") else "",
                }
            )

        if len(items) < 5:
            return None
        # The label ("책 · 알라딘") already carries the source name; keep the
        # date caption to a plain YYYY.MM.DD period.
        date_str = f"{now_kst.strftime('%Y.%m.%d')} 기준"
        source_note = f"알라딘 Open API 종합 베스트셀러({now_kst.strftime('%Y.%m.%d')} KST 수집) 자동 집계 데이터입니다."
        log(f"Fetched {len(items)} book items from Aladin.")
        return items, date_str, source_note
    except Exception as exc:
        log(f"Aladin fetch failed safely: {exc}")
        return None


def sync_music_chart_date(text: str, updated: str) -> str:
    """Replace stale Apple Music chart/RSS reference dates with updated (YYYY.MM.DD).

    Only touches dates inside Apple Music chart/RSS reference parentheses so
    song release dates (e.g. "2013.10.17 발매") are never modified.
    """
    if not text:
        return text
    pattern = re.compile(
        r"((?:한국\s*)?Apple Music[^()\n]{0,40}?\()\d{4}[.\-]\d{2}[.\-]\d{2}((?:\s*수집)?\))"
    )
    return pattern.sub(lambda m: f"{m.group(1)}{updated}{m.group(2)}", text)


def fetch_apple_music_songs(
    prev_items: list[dict[str, Any]],
    now_kst: dt.datetime,
    source_changed: bool = False,
) -> tuple[list[dict[str, Any]], str, str] | None:
    try:
        data = http_get_json(APPLE_MUSIC_RSS_URL)
        feed = data.get("feed") or {}
        rows = feed.get("results") or []
        if len(rows) < 5:
            log(f"Apple Music RSS returned too few rows ({len(rows)}) — skipping update.")
            return None

        prev_by_title = {normalize_title(r["title"]): r["rank"] for r in prev_items}
        prev_detail_by_title = {normalize_title(r["title"]): r for r in prev_items}
        updated = normalize_feed_date(feed.get("updated"), now_kst)

        items: list[dict[str, Any]] = []
        for rank, row in enumerate(rows[:10], start=1):
            title = (row.get("name") or "").strip()
            artist = (row.get("artistName") or "").strip()
            if not title:
                continue
            genres = row.get("genres") or []
            genre = genres[0].get("name") if genres and isinstance(genres[0], dict) else "K-POP / 음원"
            release = extract_release_date(row.get("releaseDate"))
            link = (row.get("url") or "").strip()

            change_type, change_text = compute_rank_change(
                title, rank, prev_by_title, allow_compare=not source_changed
            )
            existing = prev_detail_by_title.get(normalize_title(title))
            metrics = [f"Apple Music KR {rank}위"]
            if release:
                metrics.append(f"발매 {release}")

            default_deep = f"{artist}의 곡으로 Apple Music Korea Most Played 공식 RSS({updated}) 기준 {rank}위입니다."
            if release:
                default_deep += f" {release} 발매 이후 꾸준히 재생되고 있습니다."

            items.append(
                {
                    "id": f"music-{rank}",
                    "cat": "music",
                    "rank": rank,
                    "changeType": change_type,
                    "changeText": change_text,
                    "title": title,
                    "creator": artist,
                    "genre": genre,
                    "metrics": metrics,
                    "why": sync_music_chart_date((existing or {}).get("why") or "", updated) or music_why_template(rank, updated),
                    "comment": (existing or {}).get("comment") or music_comment_template(rank, genre, release, now_kst),
                    "deep": sync_music_chart_date((existing or {}).get("deep") or "", updated) or default_deep,
                    "query": f"{artist} {title}",
                    "url": link if link.startswith("http") else "",
                }
            )

        if len(items) < 5:
            return None
        # The label ("음악 · Apple Music KR") already carries the source name, so
        # the date caption only needs the YYYY.MM.DD date and 기준 wording.
        date_str = f"{updated} 기준"
        source_note = f"한국 Apple Music 공식 Most Played Top Songs RSS({updated}) 자동 집계 데이터입니다."
        log(f"Fetched {len(items)} music items from Apple Music KR RSS.")
        return items, date_str, source_note
    except Exception as exc:
        log(f"Apple Music RSS fetch failed safely: {exc}")
        return None


def load_ott_override() -> tuple[list[dict[str, Any]], str | None, str | None] | None:
    if not OTT_OVERRIDE_FILE.exists():
        log("data/ott_override.json not found — preserving existing OTT list.")
        return None
    try:
        override = json.loads(OTT_OVERRIDE_FILE.read_text(encoding="utf-8"))
        items = override.get("items") or []
        if not isinstance(items, list) or len(items) == 0:
            log("data/ott_override.json has no items — preserving existing OTT list.")
            return None
        # Ensure normalized ids and cat
        normalized: list[dict[str, Any]] = []
        for idx, item in enumerate(items[:10], start=1):
            copy_item = dict(item)
            copy_item["cat"] = "ott"
            copy_item["rank"] = int(copy_item.get("rank") or idx)
            copy_item["id"] = f"ott-{copy_item['rank']}"
            normalized.append(copy_item)
        log(f"Loaded {len(normalized)} OTT items from data/ott_override.json.")
        return normalized, override.get("date"), override.get("sourceNote")
    except Exception as exc:
        log(f"Failed to read ott_override.json safely: {exc}")
        return None


def load_global_override() -> dict[str, tuple[list[dict[str, Any]], str | None, str | None]]:
    result: dict[str, tuple[list[dict[str, Any]], str | None, str | None]] = {}
    if not GLOBAL_OVERRIDE_FILE.exists():
        log("data/global_override.json not found — preserving existing global rankings.")
        return result
    try:
        data = json.loads(GLOBAL_OVERRIDE_FILE.read_text(encoding="utf-8"))
        for cat in ("movieGlobal", "ottGlobal"):
            block = data.get(cat) or {}
            items = block.get("items") or []
            if not isinstance(items, list) or len(items) == 0:
                continue
            normalized: list[dict[str, Any]] = []
            for idx, item in enumerate(items[:10], start=1):
                c = dict(item)
                c["cat"] = cat
                c["rank"] = int(c.get("rank") or idx)
                c["id"] = f"{cat}-{c['rank']}"
                normalized.append(c)
            result[cat] = (normalized, block.get("date"), block.get("sourceNote"))
            log(f"Loaded {len(normalized)} items for {cat} from data/global_override.json.")
    except Exception as exc:
        log(f"Failed to read global_override.json safely: {exc}")
    return result


def enrich_with_gemini(
    api_key: str,
    rankings: list[dict[str, Any]],
    current_pairings: list[dict[str, Any]],
    issue_label: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str | None]:
    if not api_key:
        log("GEMINI_API_KEY not set — skipping AI commentary enrichment.")
        return rankings, current_pairings, None

    summary_lines = [
        f"{r['id']} | {r['cat']} {r['rank']}위 [{r['changeText']}] | {r['title']} ({r['creator']})"
        for r in rankings
    ]
    prompt = f"""당신은 한국어 럭셔리 문화 매거진 '주간 베스트 10' 에디터입니다.
이번 호: {issue_label}

아래 40개 순위 데이터를 보고 다음 JSON만 순수하게 반환하세요(코드블록·설명 금지).
{{
  "trendVerdict": "이번 주 영화·OTT·책·음악 흐름을 관통하는 한 줄 총평 (70자 이내)",
  "pairings": [
    {{
      "id": "pair-1",
      "theme": "테마 제목",
      "tag": "COMBO 01 · TREND",
      "reason": "왜 이 3개 조합이 잘 어울리는지 1문장",
      "itemIds": ["movie-1 또는 ott-1", "book-1", "music-1"]
    }},
    ...총 3개
  ],
  "notes": {{
    "item_id": {{"why": "왜 떴을까 1줄", "comment": "10초 코멘트 1줄"}}
  }}
}}
주의:
- 사실이 확실하지 않은 매출액·관객수·판매부수는 절대 지어내지 마세요.
- itemIds에는 아래 목록에 존재하는 실제 id만 사용하세요.

[순위 목록]
{chr(10).join(summary_lines)}
"""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent?key={urllib.parse.quote(api_key)}"
    try:
        resp = http_post_json(
            url,
            {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"responseMimeType": "application/json", "temperature": 0.6},
            },
        )
        text = resp["candidates"][0]["content"]["parts"][0]["text"]
        parsed = json.loads(text)

        valid_ids = {r["id"] for r in rankings}
        notes = parsed.get("notes") or {}
        if isinstance(notes, dict):
            for r in rankings:
                n = notes.get(r["id"])
                if isinstance(n, dict):
                    if isinstance(n.get("why"), str) and n["why"].strip():
                        r["why"] = n["why"].strip()
                    if isinstance(n.get("comment"), str) and n["comment"].strip():
                        r["comment"] = n["comment"].strip()

        new_pairings: list[dict[str, Any]] = []
        for idx, p in enumerate((parsed.get("pairings") or [])[:3], start=1):
            ids = [i for i in (p.get("itemIds") or []) if i in valid_ids]
            if len(ids) == 3 and p.get("theme") and p.get("reason"):
                new_pairings.append(
                    {
                        "id": f"pair-{idx}",
                        "theme": str(p["theme"]).strip(),
                        "tag": str(p.get("tag") or f"COMBO 0{idx}").strip(),
                        "reason": str(p["reason"]).strip(),
                        "itemIds": ids,
                    }
                )
        final_pairings = new_pairings if len(new_pairings) == 3 else current_pairings
        verdict = parsed.get("trendVerdict")
        final_verdict = verdict.strip() if isinstance(verdict, str) and verdict.strip() else None
        log("Gemini enrichment completed successfully.")
        return rankings, final_pairings, final_verdict
    except Exception as exc:
        log(f"Gemini enrichment failed safely: {exc}")
        return rankings, current_pairings, None


def main() -> int:
    if not DATA_FILE.exists():
        log(f"ERROR: {DATA_FILE} does not exist.")
        return 1

    current = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    now_kst = dt.datetime.now(KST)
    issue_label = kst_issue_label(now_kst)

    prev_rankings: list[dict[str, Any]] = current.get("rankings") or []
    by_cat: dict[str, list[dict[str, Any]]] = {
        "movie": [r for r in prev_rankings if r.get("cat") == "movie"],
        "ott": [r for r in prev_rankings if r.get("cat") == "ott"],
        "book": [r for r in prev_rankings if r.get("cat") == "book"],
        "music": [r for r in prev_rankings if r.get("cat") == "music"],
        "movieGlobal": [r for r in prev_rankings if r.get("cat") == "movieGlobal"],
        "ottGlobal": [r for r in prev_rankings if r.get("cat") == "ottGlobal"],
    }
    category_meta = dict(current.get("categoryMeta") or {})
    meta = dict(current.get("meta") or {})
    updated_categories: list[str] = []

    # 1. Movie (KOBIS Open API)
    movie_meta = category_meta.get("movie") or {}
    movie_source_changed = source_label_changed(movie_meta.get("label"), KOBIS_LABEL)
    movie_res = fetch_kobis_movies(
        os.getenv("KOBIS_API_KEY", "").strip(),
        by_cat["movie"],
        now_kst,
        source_changed=movie_source_changed,
    )
    if movie_res:
        by_cat["movie"], date_str, source_note = movie_res
        category_meta["movie"]["label"] = KOBIS_LABEL
        category_meta["movie"]["date"] = date_str
        category_meta["movie"]["sourceNote"] = source_note
        updated_categories.append("영화(KOBIS)")

    # 2. OTT (Manual override JSON)
    ott_res = load_ott_override()
    if ott_res:
        ott_items, ott_date, ott_note = ott_res
        if ott_items != by_cat["ott"]:
            by_cat["ott"] = ott_items
            if ott_date:
                category_meta["ott"]["date"] = normalize_display_date(
                    ott_date, category_meta["ott"].get("label", "")
                )
            if ott_note:
                category_meta["ott"]["sourceNote"] = ott_note
            updated_categories.append("OTT(수동)")

    # 3. Book (Aladin Open API)
    book_meta = category_meta.get("book") or {}
    book_source_changed = source_label_changed(book_meta.get("label"), ALADIN_LABEL)
    book_res = fetch_aladin_books(
        os.getenv("ALADIN_TTB_KEY", "").strip(),
        by_cat["book"],
        now_kst,
        source_changed=book_source_changed,
    )
    if book_res:
        by_cat["book"], date_str, source_note = book_res
        category_meta["book"]["label"] = ALADIN_LABEL
        category_meta["book"]["date"] = date_str
        category_meta["book"]["sourceNote"] = source_note
        updated_categories.append("책(알라딘)")

    # 4. Music (Apple Music KR RSS - public, no key required)
    music_enabled = os.getenv("SKIP_APPLE_MUSIC", "").lower() not in ("1", "true", "yes")
    if music_enabled:
        music_meta = category_meta.get("music") or {}
        music_source_changed = source_label_changed(music_meta.get("label"), APPLE_MUSIC_LABEL)
        music_res = fetch_apple_music_songs(
            by_cat["music"], now_kst, source_changed=music_source_changed
        )
        if music_res:
            by_cat["music"], date_str, source_note = music_res
            category_meta["music"]["date"] = date_str
            category_meta["music"]["sourceNote"] = source_note
            category_meta["music"]["label"] = APPLE_MUSIC_LABEL
            category_meta["music"]["title"] = APPLE_MUSIC_TITLE
            category_meta["music"]["chartUrl"] = APPLE_MUSIC_CHART_URL
            updated_categories.append("음악(Apple Music KR)")

    if not updated_categories:
        log("No live feeds updated. Keeping data/weekly.json untouched.")
        return 0

    # 4b. Global Movies & Netflix Global (manual override JSON)
    global_res = load_global_override()
    for gcat, (gitems, gdate, gnote) in global_res.items():
        if gitems != by_cat[gcat]:
            by_cat[gcat] = gitems
            if gcat in category_meta:
                if gdate:
                    category_meta[gcat]["date"] = gdate
                if gnote:
                    category_meta[gcat]["sourceNote"] = gnote
            updated_categories.append(gcat)

    merged_rankings = (
        by_cat["movie"]
        + by_cat["ott"]
        + by_cat["book"]
        + by_cat["music"]
        + by_cat["movieGlobal"]
        + by_cat["ottGlobal"]
    )
    pairings = current.get("pairings") or []

    # 5. Optional Gemini commentary & pairing refresh
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    merged_rankings, pairings, new_verdict = enrich_with_gemini(
        gemini_key, merged_rankings, pairings, issue_label
    )

    meta["issueLabel"] = issue_label
    meta["updatedAt"] = now_kst.isoformat(timespec="seconds")
    meta["dateBadge"] = f"{now_kst.strftime('%Y.%m.%d')}(일) 09:00 KST 집계 · 한국+글로벌 {len(merged_rankings)}선" if now_kst.weekday() == 6 else f"{now_kst.strftime('%Y.%m.%d')} KST 기준 · 한국+글로벌 {len(merged_rankings)}선"
    meta["scheduleLabel"] = "매주 일요일 오전 9시(KST) 자동 업데이트"
    if "all" in category_meta:
        category_meta["all"]["date"] = f"기준일: {now_kst.strftime('%Y.%m.%d')} KST (한국·글로벌 통합)"
    if new_verdict:
        meta["trendVerdict"] = new_verdict
    # Keep the "전체 하이라이트" date in sync on every auto update.
    if isinstance(category_meta.get("all"), dict):
        category_meta["all"]["date"] = f"기준일: {now_kst.strftime('%Y.%m.%d')} KST 기준"
    # Normalize every category date caption so the footer never repeats the
    # source name (e.g. "KOBIS(KOBIS 2026.12.20 기준)") and uses YYYY.MM.DD.
    for cat in ("movie", "movieGlobal", "ott", "ottGlobal", "book", "music"):
        cm = category_meta.get(cat)
        if isinstance(cm, dict) and cm.get("date"):
            cm["date"] = normalize_display_date(cm.get("date"), str(cm.get("label") or ""))
    meta["sourcesSummary"] = build_sources_summary(category_meta)

    output = {
        "meta": meta,
        "categoryMeta": category_meta,
        "pairings": pairings,
        "rankings": merged_rankings,
    }

    # Atomic write
    tmp_file = DATA_FILE.with_suffix(".json.tmp")
    tmp_file.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp_file.replace(DATA_FILE)

    log(f"Updated data/weekly.json successfully ({', '.join(updated_categories)}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
