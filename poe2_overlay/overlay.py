"""PySide6 overlay: frameless, translucent, always on top, click-through when locked."""

from __future__ import annotations

import html
from typing import Callable, Optional

from PySide6.QtCore import QObject, QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QLabel, QMenu, QSystemTrayIcon, QVBoxLayout, QWidget

from .guide import GuideState, View
from .logparse import LineParser
from .mapcard import MODE_NAMES, MODES, ZoneMapPanel
from .settings import Settings
from .winapi import apply_overlay_styles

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


class OverlayWindow(QWidget):
    def __init__(self, state: GuideState, settings: Settings, save: Callable[[], None],
                 parser: Optional[LineParser] = None, title_suffix: str = ""):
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

        self.label = QLabel(self)
        self.label.setTextFormat(Qt.RichText)
        self.label.setWordWrap(True)
        self.label.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        f = QFont()
        f.setFamilies(["Microsoft JhengHei UI", "Microsoft JhengHei", "Noto Sans CJK TC",
                       "Noto Sans TC", "PingFang TC", "sans-serif"])
        f.setPointSize(settings.font_size)
        self.label.setFont(f)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 12)
        lay.addWidget(self.label)
        self.map_panel = ZoneMapPanel(f, self)
        self.map_panel.toggle_requested.connect(self._toggle_map_card, Qt.QueuedConnection)
        lay.addWidget(self.map_panel)

        self.setFixedWidth(settings.width)
        self.move(settings.x, settings.y)
        self.setWindowOpacity(settings.opacity)

        self.menu = self._build_menu()
        self.tray: Optional[QSystemTrayIcon] = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(_make_icon(), self)
            self.tray.setToolTip("PoE2 練功導覽")
            self.tray.setContextMenu(self.menu)
            self.tray.show()
        self.refresh()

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
        self.show()
        apply_overlay_styles(int(self.winId()), on)
        if hasattr(self, "act_lock"):
            self.act_lock.setChecked(on)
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
        om = m.addMenu("透明度")
        for val in (1.0, 0.88, 0.75, 0.6):
            om.addAction(f"{int(val * 100)}%", lambda v=val: self._set_opacity(v))
        m.addSeparator()
        m.addAction("市場觀察", self._open_market)
        m.addAction("結束", QApplication.instance().quit)
        return m

    def _open_market(self):
        from .market_ui import MarketWindow
        if not hasattr(self, '_market'):
            self._market = MarketWindow(self)
            self._market.new_summary = self._market_notice
        self._market.show()
        self._market.raise_()
        self._market.activateWindow()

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

    def _set_opacity(self, v):
        self.settings.opacity = v
        self.setWindowOpacity(v)
        self._save()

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
        self.label.setText(body)
        maps = self.state.data.maps
        self.map_panel.set_card(view.zone_map, self.settings.map_card, maps.sources if maps else {},
                                interactive=not self.settings.click_through)
        self._fit_height()
        # Word-wrapped labels only know their final height after pending layout requests run.
        QTimer.singleShot(0, self._fit_height)

    def _fit_height(self) -> None:
        # adjustSize() caps top-level windows at 2/3 of the screen, which cuts off long map cards.
        for lay in (self.map_panel.layout(), self.layout()):
            lay.invalidate()
            lay.activate()
        lay = self.layout()
        h = lay.heightForWidth(self.width()) if lay.hasHeightForWidth() else lay.sizeHint().height()
        h = max(h, lay.minimumSize().height())
        if h != self.height():
            self.resize(self.width(), h)
        self.repaint()
