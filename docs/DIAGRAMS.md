# App Usage Tracker – 다이어그램 모음

> 모든 다이어그램은 GitHub에서 **Mermaid**로 바로 렌더링됩니다.

## 1) 시스템 컨텍스트(전체 흐름)

`mermaid
flowchart LR
  subgraph OS[Windows OS]
    A[사용자 입력/포그라운드 창]
  end

  subgraph App[App Usage Tracker (exe)]
    T[Tracker Thread\n(ctypes + psutil)]
    DB[(SQLite: usage.db)]
    GUI[Viewer GUI\n(Tkinter + Matplotlib)]
    CLI[CLI (Click)]
  end

  A -- HWND/입력 상태 --> T
  T -- 세션 시작/종료 --> DB
  GUI -- 요약 쿼리/필터 --> DB
  CLI -- 요약/내보내기 --> DB

  subgraph User[User]
    U1[[새로고침/필터/모드]]
    U2[[CSV 내보내기]]
  end

  U1 --> GUI
  U2 --> GUI

sequenceDiagram
  autonumber
  participant OS as Windows API(user32)
  participant Tracker as Tracker Loop
  participant DB as SQLite
  loop every interval sec
    Tracker->>OS: GetForegroundWindow() / GetWindowTextW()
    Tracker->>OS: GetLastInputInfo()
    Tracker->>Tracker: decideKey(strict/smart/sticky, idle_threshold, fullscreen?)
    alt 상태 변경됨
      Tracker->>DB: end_session(prev_id)
      Tracker->>DB: start_session(app_name, window_title)
    else 동일 상태
      Note over Tracker: 대기(interval)
    end
  end

sequenceDiagram
  autonumber
  participant GUI as Viewer GUI
  participant DB as SQLite
  User->>GUI: [새로고침] 클릭 또는 자동 새로고침 tick
  GUI->>GUI: 읽기 파라미터(period, date, ignore, only)
  GUI->>DB: summarize_by_date / summarize_range
  DB-->>GUI: [(app, seconds)] 정렬 리스트
  GUI->>GUI: filter_rows(ignore) → include_rows(only)
  GUI->>GUI: Matplotlib render(세로 막대, 레이블 HH:MM:SS)

stateDiagram-v2
  [*] --> Active
  Active --> Idle: idle_seconds >= threshold AND (mode==strict OR (mode==smart AND !fullscreen))
  Idle --> Active: (입력 발생) OR (mode==smart AND fullscreen)
  note right of Active
    기록 키 = (현재 앱, 창제목)
    sticky: 항상 Active
  end note
  note right of Idle
    기록 키 = (IDLE, "Idle")
  end note

erDiagram
  SESSIONS {
    INTEGER id PK
    TEXT app_name
    TEXT window_title
    TEXT start_time  "YYYY-MM-DD HH:MM:SS (local)"
    TEXT end_time
    REAL duration_seconds
  }

flowchart TD
  A[python -m src.cli] --> B{Command?}
  B -->|track| T[print_foreground_apps]
  B -->|record| R[run_tracker\n--idle-mode --idle-threshold --interval]
  B -->|summarize| S[summarize_by_date/range\n--period --date --ignore --only --top]
  B -->|export| E[CSV write\n--out]

flowchart LR
  SRC[src/*.py + assets] --> PYI[PyInstaller\n--onefile --windowed]
  PYI --> BUILD[build/]
  PYI --> DIST[dist/appwatch.exe]
  DIST --> RUN[사용자 실행]

