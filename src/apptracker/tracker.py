# src/apptracker/tracker.py
from __future__ import annotations
import time
import threading
import ctypes
from datetime import datetime
from typing import Optional, Tuple
import psutil
from ctypes import wintypes

# === WinAPI (ctypes) ===
user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

GetForegroundWindow = user32.GetForegroundWindow
GetForegroundWindow.restype = wintypes.HWND

GetWindowTextLengthW = user32.GetWindowTextLengthW
GetWindowTextLengthW.argtypes = [wintypes.HWND]
GetWindowTextLengthW.restype = ctypes.c_int

GetWindowTextW = user32.GetWindowTextW
GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
GetWindowTextW.restype = ctypes.c_int

GetWindowThreadProcessId = user32.GetWindowThreadProcessId
GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
GetWindowThreadProcessId.restype = wintypes.DWORD

GetWindowRect = user32.GetWindowRect
GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
GetWindowRect.restype = wintypes.BOOL

MonitorFromWindow = user32.MonitorFromWindow
MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
MonitorFromWindow.restype = wintypes.HMONITOR

class MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
    ]

GetMonitorInfoW = user32.GetMonitorInfoW
GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(MONITORINFO)]
GetMonitorInfoW.restype = wintypes.BOOL

# Idle 체크
class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

def get_idle_seconds() -> float:
    lii = LASTINPUTINFO()
    lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
    user32.GetLastInputInfo(ctypes.byref(lii))
    tick = kernel32.GetTickCount()
    return (tick - lii.dwTime) / 1000.0

def _get_window_text(hwnd: wintypes.HWND) -> str:
    length = GetWindowTextLengthW(hwnd)
    if length <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(length + 1)
    GetWindowTextW(hwnd, buf, length + 1)
    return buf.value

def _is_fullscreen(hwnd: wintypes.HWND) -> bool:
    """창이 모니터를 거의 꽉 채우는지(여백 8px 허용)"""
    if not hwnd:
        return False
    # 창 사각형
    rc = wintypes.RECT()
    if not GetWindowRect(hwnd, ctypes.byref(rc)):
        return False
    w = rc.right - rc.left
    h = rc.bottom - rc.top
    # 모니터 사각형
    MONITOR_DEFAULTTONEAREST = 2
    hmon = MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST)
    mi = MONITORINFO()
    mi.cbSize = ctypes.sizeof(MONITORINFO)
    if not GetMonitorInfoW(hmon, ctypes.byref(mi)):
        return False
    mw = mi.rcMonitor.right - mi.rcMonitor.left
    mh = mi.rcMonitor.bottom - mi.rcMonitor.top
    return abs(w - mw) <= 8 and abs(h - mh) <= 8

def get_active_app() -> Tuple[str, str]:
    name, title, _ = get_active_app_ex()
    return name, title

def get_active_app_ex() -> Tuple[str, str, wintypes.HWND]:
    hwnd = GetForegroundWindow()
    if not hwnd:
        return ("UNKNOWN", "", hwnd)
    pid = wintypes.DWORD(0)
    GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    title = _get_window_text(hwnd)
    try:
        name = psutil.Process(pid.value).name() or f"PID:{pid.value}"
    except Exception:
        name = f"PID:{pid.value}"
    return (name, title, hwnd)

# 콘솔 데모용
def print_foreground_apps(seconds: int = 10, interval: float = 1.0):
    end_time = time.time() + seconds
    while time.time() < end_time:
        name, title = get_active_app()
        ts = datetime.now().strftime("%H:%M:%S")
        t = (title[:77] + "…") if len(title) > 78 else title
        print(f"{ts} | {name:<25} | {t}")
        time.sleep(interval)

# === DB 기록 루프 ===
from .db import start_session, end_session  # 지연 임포트(순환 방지)

def _tracker_loop(stop_event: threading.Event, interval: float, idle_threshold: int, idle_mode: str):
    """
    idle_mode:
      - "strict": idle_threshold 초 이상 무입력이면 IDLE
      - "sticky": IDLE 무시(항상 포그라운드 앱)
      - "smart" : 무입력이고 '풀스크린이 아니면' IDLE, 풀스크린이면 앱
    """
    idle_mode = (idle_mode or "smart").lower()
    current_key: Optional[Tuple[str, str]] = None
    current_session_id: Optional[int] = None
    try:
        while not stop_event.is_set():
            name, title, hwnd = get_active_app_ex()
            idle = get_idle_seconds()
            fullscreen = _is_fullscreen(hwnd)

            if idle_mode == "strict":
                key = ("IDLE", "Idle") if idle >= idle_threshold else (name, title)
            elif idle_mode == "sticky":
                key = (name, title)
            else:  # smart
                key = ("IDLE", "Idle") if (idle >= idle_threshold and not fullscreen) else (name, title)

            if key != current_key:
                if current_session_id is not None:
                    end_session(current_session_id)
                current_session_id = start_session(key[0], key[1])
                current_key = key

            stop_event.wait(interval)
    finally:
        if current_session_id is not None:
            end_session(current_session_id)

def run_tracker(interval: float = 1.0, idle_threshold: int = 60, seconds: Optional[int] = None, idle_mode: str = "smart"):
    """CLI(블로킹 실행)용."""
    stop = threading.Event()
    t = threading.Thread(target=_tracker_loop, args=(stop, interval, idle_threshold, idle_mode), daemon=True)
    print(f"[tracker] start interval={interval}s, idle>{idle_threshold}s, mode={idle_mode}")
    t.start()
    if seconds and seconds > 0:
        stop.wait(seconds)
        stop.set()
    else:
        try:
            while t.is_alive():
                t.join(timeout=0.3)
        except KeyboardInterrupt:
            print("\n[tracker] stop requested.")
            stop.set()
            t.join()
    print("[tracker] done.")

def start_tracker_thread(interval: float = 1.0, idle_threshold: int = 60, idle_mode: str = "smart") -> tuple[threading.Thread, threading.Event]:
    """GUI용: 백그라운드 추적 쓰레드 시작 -> (thread, stop_event)"""
    stop = threading.Event()
    t = threading.Thread(target=_tracker_loop, args=(stop, interval, idle_threshold, idle_mode), daemon=True)
    t.start()
    return t, stop
