from __future__ import annotations
import os
from pathlib import Path
from datetime import datetime, date, timedelta
from typing import Iterable, List, Tuple

APP_DIR_NAME = "AppUsageTracker"

def get_data_dir() -> Path:
    base = os.getenv("LOCALAPPDATA") or str(Path.home())
    p = Path(base) / APP_DIR_NAME
    p.mkdir(parents=True, exist_ok=True)
    return p

def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

def parse_date(s: str) -> date:
    s = (s or "today").lower()
    if s == "today":
        return date.today()
    if s == "yesterday":
        return date.today() - timedelta(days=1)
    return datetime.strptime(s, "%Y-%m-%d").date()

def week_range(d: date) -> Tuple[date, date]:
    start = d - timedelta(days=d.weekday())
    end = start + timedelta(days=6)
    return start, end

def month_range(d: date) -> Tuple[date, date]:
    start = d.replace(day=1)
    if start.month == 12:
        next_month = start.replace(year=start.year+1, month=1, day=1)
    else:
        next_month = start.replace(month=start.month+1, day=1)
    end = next_month - timedelta(days=1)
    return start, end

def format_seconds(sec: float) -> str:
    sec = int(sec or 0)
    h, r = divmod(sec, 3600)
    m, s = divmod(r, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"

# ---------- 필터 공통 유틸 ----------
def _normalize_list(s: str) -> List[str]:
    if not s:
        return []
    return [x.strip().lower() for x in s.split(",") if x.strip()]

def normalize_ignore_list(s: str) -> List[str]:
    return _normalize_list(s)

def normalize_only_list(s: str) -> List[str]:
    return _normalize_list(s)

def filter_rows(rows: Iterable[Tuple[str, float]], ignores: List[str]) -> List[Tuple[str, float]]:
    """이름에 ignore 토큰이 '포함'되면 제외(대소문자 무시)."""
    if not ignores:
        return list(rows)
    out: List[Tuple[str, float]] = []
    for app, sec in rows:
        low = app.lower()
        if any(tok in low for tok in ignores):
            continue
        out.append((app, sec))
    return out

def include_rows(rows: Iterable[Tuple[str, float]], only: List[str]) -> List[Tuple[str, float]]:
    """only 토큰이 하나라도 '포함'된 앱만 남기기(비어있으면 원본 유지)."""
    if not only:
        return list(rows)
    out: List[Tuple[str, float]] = []
    for app, sec in rows:
        low = app.lower()
        if any(tok in low for tok in only):
            out.append((app, sec))
    return out
