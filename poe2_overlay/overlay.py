"""PySide6 overlay: frameless, translucent, always on top, click-through when locked."""

from __future__ import annotations

import html
import os
from typing import Callable, Optional

from PySide6.QtCore import QObject, QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QFrame, QHBoxLayout,
    QLabel, QMenu, QPushButton, QScrollArea, QSpinBox, QSystemTrayIcon, QVBoxLayout, QWidget,
)

from .guide import GuideState, View
from .logparse import LineParser
from .mapcard import MODE_NAMES, MODES, ZoneMapPanel
from .settings import Settings
from .winapi import apply_overlay_styles, foreground_is, place_market

COLORS = {
    "head": "#f0d68a", "town": "#7fd1ff", "task": "#ffffff", "optional": "#a9a9a9",
    "next": "#9be37a", "hint": "#d8c7a0", "class": "#e6a3ff", "warn": "#ff8a65", "dim": "#8c8c8c",
}


def _e(s: str) -> str:
    return html.escape(s)


def render_html(v: View) -> str:
    c = COLORS
    parts = []
    act = f"{v.act_label} · " if v.act_label else ""
    meta = []
    if v.area_level is not None:
        meta.append(f"區域 Lv{v.area_level}")
    if v.char_level is not None:
        meta.append(f"角色 Lv{v.char_level}")
    zone_color = c["town"] if v.is_town else c["head"]
    parts.append(f"<div style='color:{zone_color};font-size:130%;font-weight:bold'>{_e(act + v.zone_name)}</div>")
    if meta:
        parts.append(f"<div style='color:{c['dim']}'>{_e('　'.join(meta))}</div>")
    if v.step:
        if not v.on_route:
            parts.append(f"<div style='color:{c['warn']}'>不在路線上 · 路線目前在：{_e(v.step.title)}</div>")
        else:
            label = "城鎮待辦" if v.is_town else "本區目標"
            parts.append(f"<div style='color:{c['dim']};margin-top:4px'>{label}（{v.step_index + 1}/{v.step_count}）</div>")
            parts.append(f"<div style='color:{c['head']};font-weight:bold'>{_e(v.step.title)}</div>")
            for t in v.step.tasks:
                parts.append(f"<div style='color:{c['task']}'>• {_e(t)}</div>")
            for t in v.step.optional:
                parts.append(f"<div style='color:{c['optional']}'>○ 選做：{_e(t)}</div>")
            if v.next_zone_name:
                parts.append(f"<div style='color:{c['next']};margin-top:2px'>→ 下一站：{_e(v.next_zone_name)}</div>")
    if v.is_town and v.npcs:
        parts.append(f"<div style='color:{c['town']};margin-top:4px'>NPC</div>")
        for n in v.npcs:
            parts.append(f"<div style='color:{c['optional']}'>　{_e(n)}</div>")
    if v.zone_hints:
        parts.append(f"<div style='color:{c['dim']};margin-top:4px'>區域提示</div>")
        for h in v.zone_hints:
            parts.append(f"<div style='color:{c['hint']}'>※ {_e(h)}</div>")
    if v.class_tips:
        parts.append(f"<div style='color:{c['class']};margin-top:4px'>{_e(v.class_name or '')} 提示</div>")
        for t in v.class_tips:
            parts.append(f"<div style='color:{c['class']}'>◆ {_e(t)}</div>")
    return "".join(parts)


class LineBridge(QObject):
    """Moves log lines from worker threads onto the Qt thread."""
    line = Signal(str)
    done = Signal()


def _make_icon() -> QIcon:
    pm = QPixmap(32, 32)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor("#c9a227"))
    p.setPen(Qt.NoPen)
    p.drawEllipse(2, 2, 28, 28)
    p.setPen(QColor("#1a1a1a"))
    f = QFont()
    f.setBold(True)
    f.setPointSize(13)
    p.setFont(f)
    p.drawText(pm.rect(), Qt.AlignCenter, "2")
    p.end()
    return QIcon(pm)


class AppearanceDialog(QDialog):
    def __init__(self, settings: Settings, current_height: int):
        super().__init__()
        self.setWindowTitle("導航外觀設定")
        self.font_size = self._spin(9, 32, settings.font_size, " pt")
        self.panel_width = self._spin(280, 1600, settings.width, " px")
        self.panel_height = self._spin(130, 1400, settings.height or current_height, " px")
        self.auto_height = QCheckBox("依內容自動調整高度")
        self.auto_height.setChecked(not settings.height)
        self.panel_height.setDisabled(self.auto_height.isChecked())
        self.auto_height.toggled.connect(self.panel_height.setDisabled)
        self.opacity = self._spin(30, 100, round(settings.opacity * 100), "%")

        form = QFormLayout()
        form.addRow("導航文字大小", self.font_size)
        form.addRow("視窗寬度", self.panel_width)
        form.addRow("視窗高度", self.panel_height)
        form.addRow("", self.auto_height)
        form.addRow("視窗不透明度", self.opacity)
        hint = QLabel("100% 表示完全不透明。內容太長時，仍可解鎖捲動。")
        hint.setWordWrap(True)
        form.addRow(hint)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel |
                                   QDialogButtonBox.RestoreDefaults)
        buttons.button(QDialogButtonBox.Save).setText("儲存")
        buttons.button(QDialogButtonBox.Cancel).setText("取消")
        buttons.button(QDialogButtonBox.RestoreDefaults).setText("恢復預設")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        buttons.button(QDialogButtonBox.RestoreDefaults).clicked.connect(self._reset_defaults)
        form.addRow(buttons)
        self.setLayout(form)
        self.resize(380, self.sizeHint().height())

    @staticmethod
    def _spin(low, high, value, suffix):
        control = QSpinBox()
        control.setRange(low, high)
        control.setSuffix(suffix)
        control.setValue(value)
        return control

    def _reset_defaults(self):
        defaults = Settings()
        self.font_size.setValue(defaults.font_size)
        self.panel_width.setValue(defaults.width)
        self.panel_height.setValue(360)
        self.auto_height.setChecked(True)
        self.opacity.setValue(round(defaults.opacity * 100))

    def values(self):
        return (self.font_size.value(), self.panel_width.value(),
                0 if self.auto_height.isChecked() else self.panel_height.value(),
                self.opacity.value() / 100)


class OverlayWindow(QWidget):
    def __init__(self, state: GuideState, settings: Settings, save: Callable[[], None],
                 parser: Optional[LineParser] = None, title_suffix: str = "",
                 game_exes: tuple[str, ...] = ()):
        super().__init__()
        self.state = state
        self.settings = settings
        self._save = save
        self.parser = parser or LineParser(settings.entered_patterns or None)
        self.bridge = LineBridge()
        self.bridge.line.connect(self.on_line)
        self._drag_from: Optional[QPoint] = None
        self._title_suffix = title_suffix

        self.setWindowTitle("PoE2 練功導覽" + title_suffix)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self._apply_flags()

        self._game_exe = (os.environ.get("POE2_GAME_EXE") or game_exes) if not title_suffix else None
        self._in_game = not self._game_exe
        self._area_id = None
        self.scroll = QScrollArea(self)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.scroll.setStyleSheet("QScrollArea {background:transparent;} "
            "QScrollArea > QWidget > QWidget {background:transparent;} "
            "QScrollBar:vertical {background:#241d2c;width:12px;} "
            "QScrollBar::handle:vertical {background:#987eb0;min-height:28px;border-radius:4px;} "
            "QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0px;}")
        self.body = QWidget()
        self.body.setAttribute(Qt.WA_TranslucentBackground)
        self.scroll.setWidget(self.body)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(1, 4, 1, 6)
        outer.addWidget(self.scroll)
        self.label = QLabel(self.body)
        self.label.setTextFormat(Qt.RichText)
        self.label.setWordWrap(True)
        self.label.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        f = QFont()
        f.setFamilies(["Microsoft JhengHei UI", "Microsoft JhengHei", "Noto Sans CJK TC",
                       "Noto Sans TC", "PingFang TC", "sans-serif"])
        f.setPointSize(settings.font_size)
        self.label.setFont(f)
        lay = QVBoxLayout(self.body)
        lay.setContentsMargins(14, 8, 14, 10)
        lay.addWidget(self.label)
        self.map_panel = ZoneMapPanel(f, self.body)
        self.map_panel.toggle_requested.connect(self._toggle_map_card, Qt.QueuedConnection)
        lay.addWidget(self.map_panel)

        self.move(settings.x, settings.y)
        self._fit_width()
        self.setWindowOpacity(settings.opacity)

        self.menu = self._build_menu()
        self.tray: Optional[QSystemTrayIcon] = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(_make_icon(), self)
            self.tray.setToolTip("PoE2 練功導覽")
            self.tray.setContextMenu(self.menu)
            self.tray.show()
        self._build_controls()
        self.refresh()
        self._foreground_timer = QTimer(self)
        self._foreground_timer.timeout.connect(self.sync_visibility)
        self._foreground_timer.start(160)
        self.sync_visibility()

    def _build_controls(self):
        self.controls = QWidget(None, Qt.Tool | Qt.FramelessWindowHint |
            Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus)
        self.controls.setAttribute(Qt.WA_ShowWithoutActivating)
        self.controls.setAttribute(Qt.WA_TranslucentBackground)
        bar = QHBoxLayout(self.controls)
        bar.setContentsMargins(0, 0, 0, 0)
        bar.setSpacing(3)
        self.collapse_button = QPushButton()
        self.scroll_button = QPushButton()
        self.market_button = QPushButton("市場觀察")
        self.gear_button = QPushButton("⚙")
        self.gear_button.setToolTip("導航外觀設定")
        self.gear_button.setAccessibleName("導航外觀設定")
        self.gear_button.setFixedWidth(34)
        self.gear_button.clicked.connect(self._open_appearance)
        self.collapse_button.clicked.connect(self._toggle_collapsed)
        self.scroll_button.clicked.connect(
            lambda: self.set_click_through(not self.settings.click_through))
        self.market_button.clicked.connect(self._open_market)
        for b in (self.collapse_button, self.scroll_button, self.market_button, self.gear_button):
            b.setFocusPolicy(Qt.NoFocus)
            b.setFixedHeight(28)
            b.setStyleSheet("QPushButton {color:#fff;background:#302348;border-radius:5px;"
                            "padding:2px 8px;} QPushButton:hover{background:#604b76;}")
            bar.addWidget(b)
        self._sync_buttons()
        QApplication.instance().aboutToQuit.connect(self.controls.close)

    def _sync_buttons(self):
        self.collapse_button.setText("展開導航" if self.settings.panel_collapsed else "收合導航")
        self.scroll_button.setText("解鎖捲動" if self.settings.click_through else "鎖定穿透")

    def _toggle_collapsed(self):
        self.settings.panel_collapsed = not self.settings.panel_collapsed
        self._sync_buttons()
        self.sync_visibility()
        self._save()

    def sync_visibility(self):
        self._in_game = not self._game_exe or foreground_is(self._game_exe)
        visible = self._in_game and not self.settings.panel_collapsed
        if self.isVisible() != visible:
            self.setVisible(visible)
        if self._in_game:
            self.controls.adjustSize()
            screen = self.screen().availableGeometry()
            w, h = self.controls.width(), self.controls.height()
            x = max(screen.left(), min(self.x() + self.width() - w, screen.right() - w + 1))
            y = max(screen.top(), min(self.y() - h - 4, screen.bottom() - h + 1))
            self.controls.move(x, y)
            if not self.controls.isVisible():
                self.controls.show()
                apply_overlay_styles(int(self.controls.winId()), False)
        elif self.controls.isVisible():
            self.controls.hide()
        editor = getattr(self, "_appearance", None)
        if editor is not None and editor.isVisible():
            on_top = self._in_game or editor.isActiveWindow()
            if on_top != getattr(editor, "_topmost", None):
                place_market(int(editor.winId()), on_top)
                editor._topmost = on_top
        if hasattr(self, "_market") and self._market.isVisible():
            on_top = bool(self._game_exe and self._in_game)
            if on_top != getattr(self, "_market_topmost", None):
                place_market(int(self._market.winId()), on_top)
                self._market_topmost = on_top

    # ---- window behaviour ---------------------------------------------
    def _apply_flags(self) -> None:
        flags = Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus
        if self.settings.click_through:
            flags |= Qt.WindowTransparentForInput
        self.setWindowFlags(flags)

    def showEvent(self, e):  # noqa: N802
        super().showEvent(e)
        apply_overlay_styles(int(self.winId()), self.settings.click_through)

    def set_click_through(self, on: bool) -> None:
        self.settings.click_through = on
        self._apply_flags()
        if hasattr(self, "act_lock") and self.act_lock.isChecked() != on:
            self.act_lock.blockSignals(True)
            self.act_lock.setChecked(on)
            self.act_lock.blockSignals(False)
        self._sync_buttons()
        self.sync_visibility()
        self.refresh()
        self._save()

    def paintEvent(self, e):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor(12, 12, 16, 210))
        border = QColor("#c9a227") if not self.settings.click_through else QColor(255, 255, 255, 40)
        p.setPen(border)
        p.drawRoundedRect(self.rect().adjusted(0, 0, -1, -1), 10, 10)

    def mousePressEvent(self, e):  # noqa: N802
        if e.button() == Qt.LeftButton:
            self._drag_from = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):  # noqa: N802
        if self._drag_from is not None:
            self.move(e.globalPosition().toPoint() - self._drag_from)

    def mouseReleaseEvent(self, e):  # noqa: N802
        if self._drag_from is not None:
            self._drag_from = None
            self.settings.x, self.settings.y = self.x(), self.y()
            self._save()

    def contextMenuEvent(self, e):  # noqa: N802
        self.menu.exec(e.globalPos())

    # ---- menu ---------------------------------------------------------
    def _build_menu(self) -> QMenu:
        m = QMenu()
        self.act_lock = QAction("鎖定（滑鼠穿透）", m, checkable=True)
        self.act_lock.setChecked(self.settings.click_through)
        self.act_lock.toggled.connect(self.set_click_through)
        m.addAction(self.act_lock)
        m.addSeparator()
        m.addAction("上一步", self._prev)
        m.addAction("下一步", self._next)
        m.addAction("跳到目前區域的步驟", self._jump_current)
        m.addAction("重設進度", self._reset)
        m.addSeparator()
        cm = m.addMenu("職業提示")
        grp = QActionGroup(cm)
        none = QAction("不顯示", cm, checkable=True)
        none.setChecked(self.state.class_id is None)
        none.triggered.connect(lambda: self._set_class(None))
        grp.addAction(none)
        cm.addAction(none)
        for cid, layer in sorted(self.state.data.classes.items()):
            a = QAction(f"{layer.names.get('zh-TW', cid)}（{layer.build}）", cm, checkable=True)
            a.setChecked(self.state.class_id == cid)
            a.triggered.connect(lambda _=False, c=cid: self._set_class(c))
            grp.addAction(a)
            cm.addAction(a)
        mm = m.addMenu("區域地圖卡（典型佈局參考）")
        mgrp = QActionGroup(mm)
        self.map_actions = {}
        for mode in MODES:
            a = QAction(MODE_NAMES[mode], mm, checkable=True)
            a.setChecked(self.settings.map_card == mode)
            a.triggered.connect(lambda _=False, md=mode: self._set_map_card(md))
            mgrp.addAction(a)
            mm.addAction(a)
            self.map_actions[mode] = a
        m.addAction("導航外觀設定", self._open_appearance)
        m.addSeparator()
        m.addAction("收合／展開導航", self._toggle_collapsed)
        m.addAction("市場觀察", self._open_market)
        m.addAction("結束", QApplication.instance().quit)
        return m

    def _open_appearance(self):
        dialog = getattr(self, "_appearance", None)
        if dialog is None:
            dialog = self._appearance = AppearanceDialog(self.settings, self.height())
            dialog.accepted.connect(lambda: self._apply_appearance(dialog.values()))
            dialog.finished.connect(self._forget_appearance)
            area = self.screen().availableGeometry()
            dialog.move(area.center() - dialog.rect().center())
        dialog.showNormal()
        place_market(int(dialog.winId()), True, reveal=True)
        dialog.raise_()
        dialog.activateWindow()

    def _forget_appearance(self, _result):
        dialog, self._appearance = self._appearance, None
        dialog.deleteLater()

    def _fit_width(self):
        area = self.screen().availableGeometry()
        width = min(self.settings.width, area.width())
        self.setFixedWidth(width)
        x = max(area.left(), min(self.x(), area.right() - width + 1))
        self.move(x, self.y())

    def _apply_appearance(self, values):
        self.settings.font_size, self.settings.width, self.settings.height, self.settings.opacity = values
        font = self.label.font()
        font.setPointSize(self.settings.font_size)
        self.label.setFont(font)
        self.map_panel.set_text_font(font)
        self._fit_width()
        self.setWindowOpacity(self.settings.opacity)
        self.refresh()
        self.sync_visibility()
        self._save()

    def _open_market(self):
        from .market_ui import MarketWindow
        if not hasattr(self, '_market'):
            self._market = MarketWindow()
            self._market.new_summary = self._market_notice
        dialog = self._market
        if not dialog.isVisible():
            area = self.screen().availableGeometry()
            dialog.move(area.center() - dialog.rect().center())
        dialog.showNormal()
        dialog.raise_()
        dialog.activateWindow()
        self._market_topmost = True
        place_market(int(dialog.winId()), True, reveal=True)

    def _market_notice(self, message):
        if self.tray and QSystemTrayIcon.supportsMessages():
            self.tray.showMessage('PoE2 市場觀察', message)

    def _prev(self):
        self.state.step_back()
        self._changed()

    def _next(self):
        self.state.step_forward()
        self._changed()

    def _jump_current(self):
        if self.state.area_id:
            self.state.jump_to_area(self.state.area_id)
        self._changed()

    def _reset(self):
        self.state.reset()
        self._changed()

    def _set_class(self, cid):
        self.state.class_id = cid
        self.settings.class_id = cid
        self._changed()

    def _set_map_card(self, mode: str) -> None:
        self.settings.map_card = mode
        if mode in self.map_actions:
            self.map_actions[mode].setChecked(True)
        self._changed()

    def _toggle_map_card(self) -> None:
        self._set_map_card("collapsed" if self.settings.map_card == "expanded" else "expanded")

    # ---- data flow ----------------------------------------------------
    def on_line(self, line: str) -> None:
        if self.state.feed(self.parser.parse(line)):
            self._changed()

    def _changed(self) -> None:
        self.refresh()
        self._save()

    def refresh(self) -> None:
        view = self.state.view()
        body = render_html(view)
        if not self.settings.click_through:
            body += (f"<div style='color:{COLORS['warn']};margin-top:6px'>"
                     "未鎖定：可拖曳移動，右鍵開選單。鎖定後滑鼠會穿透。</div>")
        if view.zone_name != self._area_id:
            self.scroll.verticalScrollBar().setValue(0)
            self._area_id = view.zone_name
        self.label.setText(body)
        maps = self.state.data.maps
        self.map_panel.set_card(view.zone_map, self.settings.map_card, maps.sources if maps else {},
                                interactive=not self.settings.click_through)
        self._fit_height()
        # Word-wrapped labels only know their final height after pending layout requests run.
        QTimer.singleShot(0, self._fit_height)

    def _fit_height(self) -> None:
        area = self.screen().availableGeometry()
        available = max(100, area.bottom() - max(self.y(), area.top()) - 10)
        width = max(80, self.width() - 16)
        lay = self.body.layout()
        lay.invalidate()
        lay.activate()
        body_h = lay.heightForWidth(width) if lay.hasHeightForWidth() else lay.sizeHint().height()
        body_h = max(30, body_h, lay.minimumSize().height())
        self.body.setMinimumHeight(body_h)
        h = min(available, self.settings.height or body_h + 10)
        if h != self.height():
            self.resize(self.width(), h)
        self.repaint()
