from __future__ import annotations
import click
import csv
from src.apptracker.tracker import print_foreground_apps, run_tracker
from src.apptracker.db import ensure_db, summarize_by_date, summarize_range
from src.apptracker.utils import (
    format_seconds, parse_date, week_range, month_range,
    normalize_ignore_list, normalize_only_list, filter_rows, include_rows
)

@click.group(help="App Usage Tracker CLI")
def cli() -> None:
    pass

@cli.command("track", help="콘솔 데모: 포그라운드 앱을 매초 출력")
@click.option("--seconds", "-s", default=10, type=int, show_default=True)
@click.option("--interval", "-i", default=1.0, type=float, show_default=True)
def track(seconds: int, interval: float) -> None:
    print_foreground_apps(seconds=seconds, interval=interval)

@cli.command("record", help="세션을 SQLite에 지속 기록(Ctrl+C 중지).")
@click.option("--interval", "-i", default=1.0, type=float, show_default=True)
@click.option("--idle-threshold", "-t", default=60, type=int, show_default=True)
@click.option("--idle-mode", type=click.Choice(["strict","smart","sticky"]), default="smart", show_default=True)
@click.option("--seconds", "-s", default=0, type=int, show_default=True, help="테스트용 제한 시간(0=무한)")
def record(interval: float, idle_threshold: int, idle_mode: str, seconds: int) -> None:
    ensure_db()
    limit = None if seconds <= 0 else seconds
    run_tracker(interval=interval, idle_threshold=idle_threshold, seconds=limit, idle_mode=idle_mode)

def _collect(period: str, date: str, ignore: str, only: str):
    base = parse_date(date)
    if period == "day":
        rows = summarize_by_date(base.strftime("%Y-%m-%d"))
        title = f"{base:%Y-%m-%d}"
    elif period == "week":
        s,e = week_range(base)
        rows = summarize_range(s.strftime("%Y-%m-%d"), e.strftime("%Y-%m-%d"))
        title = f"{s:%Y-%m-%d}~{e:%Y-%m-%d}"
    else:
        s,e = month_range(base)
        rows = summarize_range(s.strftime("%Y-%m-%d"), e.strftime("%Y-%m-%d"))
        title = f"{s:%Y-%m}"
    rows = filter_rows(rows, normalize_ignore_list(ignore))
    rows = include_rows(rows, normalize_only_list(only))
    return title, rows

@cli.command("summarize", help="기간별 앱 총 사용시간 요약")
@click.option("--period", type=click.Choice(["day","week","month"]), default="day", show_default=True)
@click.option("--date", "-d", default="today", show_default=True)
@click.option("--ignore", default="IDLE", show_default=True, help="제외 앱(쉼표, 부분일치)")
@click.option("--only", default="", show_default=True, help="포함 앱(쉼표, 부분일치)")
@click.option("--top", default=15, show_default=True, help="상위 N개만 표시(0=전체)")
def summarize(period: str, date: str, ignore: str, only: str, top: int) -> None:
    ensure_db()
    title, rows = _collect(period, date, ignore, only)
    if top > 0:
        rows = rows[:top]
    if not rows:
        click.echo("데이터가 없습니다.") 
        return
    click.echo(f"== {title} 앱별 사용시간 ==")
    for name, sec in rows:
        click.echo(f"{name:30} {format_seconds(sec)}")

@cli.command("export", help="현재 요약 데이터를 CSV로 저장")
@click.option("--period", type=click.Choice(["day","week","month"]), default="day", show_default=True)
@click.option("--date", "-d", default="today", show_default=True)
@click.option("--ignore", default="IDLE", show_default=True)
@click.option("--only", default="", show_default=True)
@click.option("--top", default=0, show_default=True, help="상위 N개만(0=전체)")
@click.option("--out", "-o", type=click.Path(dir_okay=False), required=True, help="저장할 CSV 경로")
def export_csv(period: str, date: str, ignore: str, only: str, top: int, out: str) -> None:
    ensure_db()
    title, rows = _collect(period, date, ignore, only)
    if top > 0:
        rows = rows[:top]
    with open(out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["title", title])
        w.writerow(["app_name", "seconds", "hh:mm:ss", "minutes"])
        for app, sec in rows:
            w.writerow([app, int(sec or 0), format_seconds(sec or 0), f"{(sec or 0)/60:.3f}"])
    click.echo(f"CSV 저장 완료: {out}")

if __name__ == "__main__":
    cli()
