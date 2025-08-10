from __future__ import annotations
import typer
from src.apptracker.tracker import print_foreground_apps

def main(seconds: int = 10, interval: float = 1.0):
    """현재 포그라운드 앱을 매초 출력합니다."""
    print_foreground_apps(seconds=seconds, interval=interval)

if __name__ == "__main__":
    typer.run(main)
