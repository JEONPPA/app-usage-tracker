# src/gui.py
from __future__ import annotations
from src.apptracker.viewer_gui import run_viewer

if __name__ == "__main__":
    # 앱 실행 중에는 백그라운드 추적도 함께 동작
    run_viewer(date_str="today", start_tracker=True, interval=1.0, idle_threshold=60)
