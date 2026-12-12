import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QDialogButtonBox

from poe2_overlay import data, overlay
from poe2_overlay.guide import GuideState
from poe2_overlay.settings import Settings


def test_appearance_from_locked_or_collapsed_overlay(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    active = [True]
    monkeypatch.setenv("POE2_GAME_EXE", "test-game")
    monkeypatch.setattr(overlay, "foreground_is", lambda _: active[0])
    monkeypatch.setattr(overlay, "place_market", lambda *a, **k: None)
    path = str(tmp_path / "settings.json")
    s = Settings(progress={"cursor": 9})
    state = GuideState(data.load())
    state.jump_to_step("a1-09")
    win = overlay.OverlayWindow(state, s, lambda: s.save(path))
    try:
        win.gear_button.click()
        d = win._appearance
        d.font_size.setValue(26)
        d.panel_width.setValue(470)
        d.panel_height.setValue(145)
        d.auto_height.setChecked(False)
        d.opacity.setValue(60)
        d.findChild(QDialogButtonBox).button(QDialogButtonBox.Save).click()
        app.processEvents()
        assert s.click_through and win.width() == 470 and win.height() == 145
        assert win.label.font().pointSize() == 26
        assert win.scroll.verticalScrollBar().maximum() > 0
        again = Settings.load(path)
        assert (again.font_size, again.height, again.opacity, again.progress) == (26, 145, .60, {"cursor": 9})
        win.collapse_button.click()
        win.gear_button.click()
        d = win._appearance
        d.font_size.setValue(11)
        d.reject()
        assert s.font_size == 26
        active[0] = False
        win.sync_visibility()
        assert not win.controls.isVisible()
    finally:
        win._foreground_timer.stop()
        win.controls.close()
        win.close()
