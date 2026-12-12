"""Entry point: python -m poe2_overlay [options]"""

from __future__ import annotations

import argparse
import os
import sys
import threading
from pathlib import Path

from . import data as guide_data
from .guide import GuideState, render_text
from .logparse import AreaGenerated, LevelUp, LineParser
from .settings import Settings, default_settings_path
from .sources import LogTailer, ReplaySource, find_client_txt, read_tail_lines, windows_game_exes


def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="poe2_overlay", description="PoE2 唯讀練功導覽覆蓋層")
    p.add_argument("--log", help="Client.txt 路徑（預設自動尋找）")
    p.add_argument("--replay", metavar="FILE", help="重播一份記錄檔（不需要遊戲）")
    p.add_argument("--speed", type=float, default=20.0, help="重播倍速，依時間戳記（預設 20）")
    p.add_argument("--interval", type=float, help="重播時每行固定間隔秒數（覆蓋 --speed）")
    p.add_argument("--max-gap", type=float, default=3.0, help="重播時兩行最多等待秒數")
    p.add_argument("--headless", action="store_true", help="不開視窗，只在終端機印出")
    p.add_argument("--class", dest="class_id", help="職業提示層，如 monk / ranger / witch")
    p.add_argument("--start-area", help="從某區域的第一個步驟開始，如 G1_4")
    p.add_argument("--start-step", help="從指定步驟 ID 開始，如 a4-21")
    p.add_argument("--reset", action="store_true", help="重設進度")
    p.add_argument("--unlocked", action="store_true", help="啟動時不鎖定（可拖曳）")
    p.add_argument("--map-card", choices=("expanded", "collapsed", "hidden"),
                   help="區域地圖卡：展開／收合／隱藏（預設沿用上次設定）")
    p.add_argument("--settings", default=None, help="設定檔路徑")
    p.add_argument("--data-dir", default=guide_data.DATA_DIR)
    p.add_argument("--validate", action="store_true", help="檢查路線資料後結束")
    return p


def catch_up(state: GuideState, parser: LineParser, path: str, has_progress: bool) -> None:
    """Restore the current area and level from the end of an existing log."""
    last_area = last_level = None
    for line in read_tail_lines(path):
        ev = parser.parse(line)
        if isinstance(ev, AreaGenerated):
            last_area = ev
        elif isinstance(ev, LevelUp):
            last_level = ev
    if last_level:
        state.character, state.char_level, state.char_class = (
            last_level.character, last_level.level, last_level.char_class)
    if last_area:
        state.area_id, state.area_level = last_area.area_id.upper(), last_area.area_level
        if not has_progress:
            state.jump_to_area(last_area.area_id)


def _ensure_std_streams() -> None:
    # A windowed (no-console) exe has no stdout/stderr; printing would raise.
    for name in ("stdout", "stderr"):
        stream = getattr(sys, name)
        if stream is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))
        elif hasattr(stream, "reconfigure"):
            # Non-UTF-8 consoles (e.g. cp1252) can't encode the Chinese UI text.
            stream.reconfigure(errors="replace")


def ask_for_client_txt() -> str | None:
    from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

    app = QApplication.instance() or QApplication(sys.argv[:1])
    QMessageBox.information(None, "PoE2 練功導覽",
                            "找不到 Client.txt。\n請選擇遊戲資料夾裡的 logs\\Client.txt（只會讀取，不會修改）。")
    path, _ = QFileDialog.getOpenFileName(None, "選擇 Client.txt", "", "Client.txt (Client.txt);;文字檔 (*.txt)")
    return path or None


def main(argv=None) -> int:
    _ensure_std_streams()
    args = build_arg_parser().parse_args(argv)
    gd = guide_data.load(args.data_dir)
    problems = guide_data.validate(gd)
    if args.validate:
        for pr in problems:
            print("問題:", pr)
        cov = guide_data.map_coverage(gd)
        print(f"地圖卡 {cov['cards']}/{cov['zones']} 區域（示意圖 {cov['diagrams']}）：頭目 {cov['bosses']}、"
              f"任務物品 {cov['quest_items']}、地形提示 {cov['tips']}；未驗證 {cov['unverified']}/{cov['entries']} 筆")
        if cov["missing"]:
            print("尚無地圖卡：", "、".join(cov["missing"]))
        print(f"區域 {len(gd.zones)}、步驟 {len(gd.steps)}、職業 {len(gd.classes)}；"
              f"{'OK' if not problems else f'{len(problems)} 個問題'}")
        return 1 if problems else 0

    replay = bool(args.replay)
    from . import update
    installed = update.installed_version() if not (replay or args.headless or args.settings) else None
    if installed and not update.acquire_app_mutex():
        return 0
    settings_path = args.settings or (os.path.join(os.path.dirname(default_settings_path()), "replay.json")
                                      if replay else default_settings_path())
    settings = Settings.load(settings_path)
    if args.class_id:
        settings.class_id = args.class_id
    if args.unlocked:
        settings.click_through = False
    if args.map_card:
        settings.map_card = args.map_card

    state = GuideState(gd, lang=settings.lang, class_id=settings.class_id)
    has_progress = bool(settings.progress) and not args.reset and not replay
    if has_progress:
        state.load_dict(settings.progress)
        state.class_id = settings.class_id
    if args.start_area:
        state.jump_to_area(args.start_area)
    if args.start_step and not state.jump_to_step(args.start_step):
        print(f"找不到步驟 {args.start_step}", file=sys.stderr)
        return 2

    parser = LineParser(settings.entered_patterns or None)
    log_path = None
    if not replay:
        log_path = args.log or settings.client_txt
        if not log_path or not os.path.isfile(log_path):
            log_path = find_client_txt()
        if (not log_path or not os.path.isfile(log_path)) and not args.headless:
            log_path = ask_for_client_txt()
        if not log_path or not os.path.isfile(log_path):
            print("找不到 Client.txt，請用 --log 指定，例如：\n"
                  r'  --log "C:\Program Files (x86)\Grinding Gear Games\Path of Exile 2\logs\Client.txt"',
                  file=sys.stderr)
            return 2
        settings.client_txt = log_path
        catch_up(state, parser, log_path, has_progress)

    lock = threading.Lock()

    def save():
        with lock:
            settings.progress = state.to_dict()
            settings.save(settings_path)

    if args.headless:
        return run_headless(state, parser, args, log_path, save)

    from PySide6.QtCore import QObject, QTimer, Signal
    from PySide6.QtWidgets import QApplication
    from .overlay import OverlayWindow

    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    game_exes = windows_game_exes(log_path) if log_path else ()
    win = OverlayWindow(state, settings, save, parser,
                        title_suffix="（重播）" if replay else "", game_exes=game_exes)
    win.sync_visibility()
    pending = None
    if installed:
        class UpdateBridge(QObject):
            result = Signal(object)

        bridge = UpdateBridge(app)
        checking = False
        check_timer = QTimer(app)

        def receive(result):
            nonlocal pending, checking
            checking = False
            if settings.auto_update:
                pending = result
                if pending and win.tray:
                    win.tray.showMessage("PoE2 跑章導航", "新版已下載，退出導航時會自動安裝。")

        def check():
            nonlocal checking
            if settings.auto_update and not checking and not pending:
                checking = True
                cache = Path(default_settings_path()).parent / "updates"
                update.check_in_background(installed, cache, bridge.result.emit)

        def toggle(enabled):
            nonlocal pending
            settings.auto_update = enabled
            if not enabled:
                pending = None
            save()
            if enabled:
                check()

        bridge.result.connect(receive)
        from PySide6.QtGui import QAction
        auto = QAction("自動更新", win.menu)
        win.menu.insertAction(win.menu.actions()[-1], auto)
        auto.setCheckable(True)
        auto.setChecked(settings.auto_update)
        auto.toggled.connect(toggle)
        check_timer.timeout.connect(check)
        check_timer.start(6 * 60 * 60 * 1000)
        QTimer.singleShot(3000, check)
    if replay:
        src = ReplaySource(args.replay, win.bridge.line.emit, speed=args.speed, max_gap=args.max_gap,
                           fixed_interval=args.interval, on_done=win.bridge.done.emit)
    else:
        src = LogTailer(log_path, win.bridge.line.emit)
    src.start()
    rc = app.exec()
    src.stop()
    save()
    if pending and settings.auto_update and rc == 0:
        update.launch_installer(*pending, restart=False)
    return rc


def run_headless(state, parser, args, log_path, save) -> int:
    map_card = args.map_card != "hidden"

    def on_line(line: str) -> None:
        if state.feed(parser.parse(line)):
            print(render_text(state.view(), map_card), flush=True)
            print("-" * 40, flush=True)
            save()

    print(render_text(state.view(), map_card), flush=True)
    if args.replay:
        ReplaySource(args.replay, on_line, speed=args.speed, max_gap=args.max_gap,
                     fixed_interval=args.interval).run()
        return 0
    tailer = LogTailer(log_path, on_line)
    tailer.start()
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
    tailer.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
