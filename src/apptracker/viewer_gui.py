from __future__ import annotations
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from typing import List, Tuple
import hashlib, csv

from .db import ensure_db, summarize_by_date, summarize_range
from .utils import (
    format_seconds, parse_date, week_range, month_range,
    normalize_ignore_list, normalize_only_list, filter_rows, include_rows
)
from .tracker import start_tracker_thread, get_active_app
from . import __version__

# Matplotlib
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib import cm, rcParams, font_manager as fm

def _setup_font():
    candidates = ["Malgun Gothic", "맑은 고딕", "NanumGothic", "Arial Unicode MS"]
    installed = {f.name for f in fm.fontManager.ttflist}
    for name in candidates:
        if name in installed:
            rcParams["font.family"] = name
            break
    rcParams["axes.unicode_minus"] = False
_setup_font()

_TAB20 = [cm.get_cmap("tab20", 20)(i) for i in range(20)]
def _color_for_name(name: str):
    h = hashlib.md5(name.encode("utf-8")).digest()[0]
    return _TAB20[h % len(_TAB20)]

def run_viewer(
    date_str: str = "today",
    start_tracker: bool = True,
    interval: float = 1.0,
    idle_threshold: int = 60,
):
    ensure_db()

    root = tk.Tk()
    root.title(f"앱 사용시간 뷰어 + 트래커 v{__version__}")

    # -------- 상단 컨트롤 --------
    top = ttk.Frame(root, padding=10); top.pack(fill="x", pady=(0,5))

    ttk.Label(top, text="기간:").pack(side="left")
    period_var = tk.StringVar(value="day")  # day/week/month
    ttk.Combobox(top, textvariable=period_var, values=["day","week","month"], width=7, state="readonly")\
        .pack(side="left", padx=(2,8))

    ttk.Label(top, text="기준 날짜(YYYY-MM-DD):").pack(side="left")
    date_var = tk.StringVar(value=date_str)
    ttk.Entry(top, textvariable=date_var, width=14).pack(side="left", padx=(2,10))

    ttk.Label(top, text="모드:").pack(side="left")
    mode_var = tk.StringVar(value="smart")  # smart/strict/sticky
    ttk.Combobox(top, textvariable=mode_var, values=["smart","strict","sticky"], width=8, state="readonly")\
        .pack(side="left", padx=(2,10))

    # 필터: ignore / only
    ttk.Label(top, text="ignore(쉼표로 구분):").pack(side="left")
    ignore_var = tk.StringVar(value="IDLE")
    ttk.Entry(top, textvariable=ignore_var, width=18).pack(side="left", padx=(2,8))

    ttk.Label(top, text="only(쉼표):").pack(side="left")
    only_var = tk.StringVar(value="")
    ttk.Entry(top, textvariable=only_var, width=20).pack(side="left", padx=(2,4))
    btn_pick = ttk.Button(top, text="앱 선택…")
    btn_pick.pack(side="left", padx=(0,6))

    btn_refresh = ttk.Button(top, text="새로고침")
    btn_toggle  = ttk.Button(top, text="일시중지")
    btn_export  = ttk.Button(top, text="CSV 내보내기…")
    btn_refresh.pack(side="left", padx=(4,4))
    btn_toggle.pack(side="left", padx=(0,4))
    btn_export.pack(side="left")

    # -------- 자동 새로고침 --------
    auto = ttk.Frame(root, padding=(10,0)); auto.pack(fill="x")
    auto_var = tk.BooleanVar(value=False)
    ttk.Checkbutton(auto, text="자동 새로고침", variable=auto_var, command=lambda: _schedule_auto()).pack(side="left")
    ttk.Label(auto, text="간격(초):").pack(side="left", padx=(10,2))
    auto_sec = tk.IntVar(value=5)
    spn = ttk.Spinbox(auto, from_=2, to=3600, textvariable=auto_sec, width=6, command=lambda: _schedule_auto())
    spn.pack(side="left")
    spn.bind("<Return>", lambda e: _schedule_auto())
    spn.bind("<FocusOut>", lambda e: _schedule_auto())

    # -------- 상태 바 --------
    status = tk.StringVar(value="준비"); info = tk.StringVar(value="-")
    bar = ttk.Frame(root, padding=(10,0)); bar.pack(fill="x")
    ttk.Label(bar, textvariable=status, anchor="w").pack(side="left")
    ttk.Label(bar, textvariable=info, anchor="e").pack(side="right")

    # -------- 그래프 --------
    fig = Figure(figsize=(9, 5)); ax = fig.add_subplot(111)
    canvas = FigureCanvasTkAgg(fig, master=root)
    canvas.get_tk_widget().pack(fill="both", expand=True, padx=10, pady=10)

    # -------- 트래커 쓰레드 --------
    tracker_thread = None; stop_event = None; tracking = tk.BooleanVar(value=False)

    def start_tracking():
        nonlocal tracker_thread, stop_event
        if tracking.get(): return
        tracker_thread, stop_event = start_tracker_thread(
            interval=interval, idle_threshold=idle_threshold, idle_mode=mode_var.get()
        )
        tracking.set(True); status.set(f"추적 중 (mode={mode_var.get()})")
        btn_toggle.config(text="일시중지")

    def stop_tracking():
        nonlocal tracker_thread, stop_event
        if not tracking.get(): return
        if stop_event: stop_event.set()
        if tracker_thread: tracker_thread.join(timeout=2.0)
        tracking.set(False); status.set("추적 정지"); btn_toggle.config(text="재개")

    def toggle_tracking():
        if tracking.get(): stop_tracking()
        else: start_tracking()

    def _on_mode_change(_evt=None):
        if tracking.get():
            stop_tracking()
            root.after(150, start_tracking)

    for w in top.winfo_children():
        if isinstance(w, ttk.Combobox):
            w.bind("<<ComboboxSelected>>", _on_mode_change)

    # -------- 데이터/그리기 --------
    last_rows: List[Tuple[str, float]] = []
    last_title: str = ""

    def _aggregate() -> Tuple[List[Tuple[str,float]], str]:
        base = parse_date(date_var.get())
        period = period_var.get()

        if period == "day":
            rows = summarize_by_date(base.strftime("%Y-%m-%d"))
            title = f"{base:%Y-%m-%d} 앱별 사용시간"
        elif period == "week":
            s, e = week_range(base)
            rows = summarize_range(s.strftime("%Y-%m-%d"), e.strftime("%Y-%m-%d"))
            title = f"{s:%Y-%m-%d} ~ {e:%Y-%m-%d} (주간)"
        else:
            s, e = month_range(base)
            rows = summarize_range(s.strftime("%Y-%m-%d"), e.strftime("%Y-%m-%d"))
            title = f"{s:%Y-%m} (월간)"

        rows = filter_rows(rows, normalize_ignore_list(ignore_var.get()))
        rows = include_rows(rows, normalize_only_list(only_var.get()))
        return rows, title

    def _draw(rows: List[Tuple[str,float]], title: str):
        ax.clear()
        if not rows:
            ax.set_title(f"{title} (데이터 없음)"); canvas.draw()
            status.set(("추적 중" if tracking.get() else "추적 정지") + " | 데이터 없음")
            return
        names = [n for n,_ in rows]
        seconds = [s or 0.0 for _,s in rows]
        minutes = [s/60.0 for s in seconds]
        colors = [_color_for_name(n) for n in names]

        x = list(range(len(names)))
        bars = ax.bar(x, minutes, color=colors, edgecolor="#333", linewidth=0.4)
        ax.set_xticks(x); ax.set_xticklabels(names, rotation=35, ha="right")
        ax.set_ylabel("분"); ax.set_xlabel("앱")
        ax.set_title(title); ax.margins(y=0.15)
        labels = [format_seconds(s) for s in seconds]
        try:
            ax.bar_label(bars, labels=labels, padding=2, fontsize=9)
        except Exception:
            for rect, lab in zip(bars, labels):
                ax.annotate(lab,(rect.get_x()+rect.get_width()/2, rect.get_height()),
                            xytext=(0,3), textcoords="offset points",
                            ha="center", va="bottom", fontsize=9)
        fig.tight_layout(); canvas.draw()
        status.set(("추적 중" if tracking.get() else "추적 정지") + f" | 총: {format_seconds(sum(seconds))} / 앱 {len(names)}개")

    def refresh():
        nonlocal last_rows, last_title
        try:
            rows, title = _aggregate()
            _draw(rows, title)
            last_rows, last_title = rows, title
            name, title2 = get_active_app()
            info.set(f"포그라운드: {name} | {title2[:40]}")
        except Exception as e:
            messagebox.showerror("오류", str(e))

    # ---- 자동 새로고침 ----
    auto_job = None
    def _cancel_auto():
        nonlocal auto_job
        if auto_job is not None:
            root.after_cancel(auto_job); auto_job = None
    def _tick_auto():
        refresh(); _schedule_auto()
    def _schedule_auto():
        nonlocal auto_job
        _cancel_auto()
        if auto_var.get():
            sec = max(2, int(auto_sec.get() or 2))
            auto_job = root.after(sec * 1000, _tick_auto)

    # ---- CSV 내보내기 ----
    def export_csv():
        if not last_rows:
            messagebox.showinfo("CSV 내보내기", "내보낼 데이터가 없습니다. 먼저 새로고침을 해보세요."); return
        path = filedialog.asksaveasfilename(
            title="CSV로 저장",
            defaultextension=".csv",
            filetypes=[("CSV 파일", "*.csv"), ("모든 파일", "*.*")]
        )
        if not path: return
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f)
                w.writerow(["title", last_title])
                w.writerow(["app_name", "seconds", "hh:mm:ss", "minutes"])
                for app, sec in last_rows:
                    w.writerow([app, int(sec or 0), format_seconds(sec or 0), f"{(sec or 0)/60:.3f}"])
            messagebox.showinfo("CSV 내보내기", f"저장 완료:\n{path}")
        except Exception as e:
            messagebox.showerror("CSV 내보내기 실패", str(e))

    # ---- 앱 선택 모달 ----
    def pick_apps():
        if not last_rows:
            refresh()
            if not last_rows:
                messagebox.showinfo("앱 선택", "먼저 새로고침으로 데이터를 불러오세요.")
                return
        names = [n for n,_ in last_rows]
        win = tk.Toplevel(root); win.title("앱 선택"); win.geometry("420x420"); win.transient(root)
        ttk.Label(win, text="포함하고 싶은 앱을 선택하세요(여러 개 가능)").pack(pady=6)
        lb = tk.Listbox(win, selectmode="extended"); lb.pack(fill="both", expand=True, padx=10, pady=6)
        for n in names: lb.insert("end", n)
        btns = ttk.Frame(win); btns.pack(fill="x", pady=6)
        def on_ok():
            picked = [names[i] for i in lb.curselection()]
            only_var.set(",".join(picked)); refresh(); win.destroy()
        def on_clear():
            lb.selection_clear(0, "end"); only_var.set(""); refresh()
        ttk.Button(btns, text="선택 적용", command=on_ok).pack(side="left", padx=6)
        ttk.Button(btns, text="초기화", command=on_clear).pack(side="left")
        ttk.Button(btns, text="닫기", command=win.destroy).pack(side="right", padx=6)

    # 버튼 핸들러 연결
    btn_refresh.config(command=refresh)
    btn_toggle.config(command=toggle_tracking)
    btn_export.config(command=export_csv)
    btn_pick.config(command=pick_apps)

    # 초기
    refresh()
    if start_tracker: start_tracking()
    _schedule_auto()

    def on_close():
        _cancel_auto(); stop_tracking(); root.destroy()
    root.protocol("WM_DELETE_WINDOW", on_close)
    root.mainloop()
