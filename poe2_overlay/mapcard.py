"""Zone guide map card: a static, hand-authored typical-layout reference for the current zone.

Nothing here looks at the running game. PoE2 randomises every zone instance, so the card
only describes what is usually true (data/zone_maps.json); the in-game minimap stays the truth.
"""

from __future__ import annotations

import html
import math
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from .data import LABEL_SIDES, MapDiagram, ZoneMap
from .guide import MAP_DISCLAIMER, UNVERIFIED, boss_line, map_summary

KIND_COLORS = {
    "entrance": "#9be37a", "exit": "#7fd1ff", "waypoint": "#4fe0d0", "boss": "#ff6b5b",
    "boss_optional": "#e8a35a", "quest": "#f0d68a", "poi": "#a9a9a9",
}
KIND_NAMES = {
    "entrance": "入口", "exit": "出口", "waypoint": "傳送點", "boss": "頭目",
    "boss_optional": "選打頭目", "quest": "任務物品", "poi": "地標",
}
KIND_GLYPHS = {
    "entrance": "■", "exit": "◆", "waypoint": "●", "boss": "✖", "boss_optional": "✖", "quest": "★", "poi": "•",
}
DIM, WARN, TEXT = "#8c8c8c", "#ff8a65", "#e6e6e6"
MODES = ("expanded", "collapsed", "hidden")
MODE_NAMES = {"expanded": "展開", "collapsed": "收合（只顯示摘要）", "hidden": "隱藏"}


def _e(s: str) -> str:
    return html.escape(s)


def _unverified(e) -> str:
    return "" if e.verified else f"<span style='color:{WARN}'>{UNVERIFIED}</span>"


def render_card_html(zm: ZoneMap, sources: dict) -> str:
    parts = []
    if zm.bosses:
        parts.append(f"<div style='color:{KIND_COLORS['boss']}'>頭目</div>")
        for b in zm.bosses:
            color = KIND_COLORS["boss_optional" if b.optional else "boss"]
            parts.append(f"<div style='color:{color}'>✖ <span style='color:{TEXT}'>{_e(boss_line(b))}</span>"
                         f"{_unverified(b)}</div>")
    if zm.quest_items:
        parts.append(f"<div style='color:{KIND_COLORS['quest']};margin-top:3px'>任務物品</div>")
        for q in zm.quest_items:
            parts.append(f"<div style='color:{KIND_COLORS['quest']}'>★ <span style='color:{TEXT}'>"
                         f"{_e(q.item)}：{_e(q.where)}</span>{_unverified(q)}</div>")
    if zm.layout_tips:
        parts.append(f"<div style='color:{KIND_COLORS['exit']};margin-top:3px'>地形提示</div>")
        for t in zm.layout_tips:
            parts.append(f"<div style='color:{TEXT}'>▹ {_e(t.text)}{_unverified(t)}</div>")
    foot = [MAP_DISCLAIMER]
    if zm.variants:
        foot.append(f"poe2db 收錄 {zm.variants} 種佈局。")
    names = [sources.get(s, {}).get("name", s) for s in zm.sources()]
    if names:
        foot.append("來源：" + "、".join(names))
    parts.append(f"<div style='color:{DIM};font-size:85%;margin-top:3px'>{_e(''.join(foot))}</div>")
    return "".join(parts)


class DiagramWidget(QWidget):
    """Draws a MapDiagram. x = relative path distance from the entrance (0-100), y = side branches."""

    HEIGHT = 132
    PAD_X, PAD_TOP, PAD_BOTTOM = 16, 18, 26

    def __init__(self, font: QFont, parent=None):
        super().__init__(parent)
        self.diagram: Optional[MapDiagram] = None
        self.small = QFont(font)
        self.small.setPointSize(max(7, font.pointSize() - 3))
        self.setFixedHeight(self.HEIGHT)

    def set_diagram(self, d: Optional[MapDiagram]) -> None:
        self.diagram = d
        self.setVisible(d is not None)
        self.update()

    def _pt(self, x: float, y: float) -> QPointF:
        w = self.width() - 2 * self.PAD_X
        h = self.height() - self.PAD_TOP - self.PAD_BOTTOM
        return QPointF(self.PAD_X + x / 100 * w, self.PAD_TOP + y / 100 * h)

    def paintEvent(self, e):  # noqa: N802
        d = self.diagram
        if d is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QColor(255, 255, 255, 30))
        p.setBrush(QColor(255, 255, 255, 14))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 6, 6)

        p.setFont(self.small)
        fm = QFontMetrics(self.small)
        tag = "示意圖（未驗證）" if not d.verified else "示意圖"
        p.setPen(QColor(WARN if not d.verified else DIM))
        p.drawText(QRectF(6, 2, self.width() - 12, fm.height()), Qt.AlignRight | Qt.AlignVCenter, tag)

        nodes = {n.id: n for n in d.nodes}
        pen = QPen(QColor(200, 200, 200, 150), 2)
        if not d.verified:
            pen.setStyle(Qt.DashLine)
        p.setPen(pen)
        for a, b in d.edges:
            if a in nodes and b in nodes:
                p.drawLine(self._pt(nodes[a].x, nodes[a].y), self._pt(nodes[b].x, nodes[b].y))

        for n in d.nodes:
            self._draw_node(p, n.kind, self._pt(n.x, n.y))
        for n, text, rect in self.label_rects(fm)[0]:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(12, 12, 16, 170))
            p.drawRoundedRect(rect, 3, 3)
            p.setPen(QColor(KIND_COLORS.get(n.kind, TEXT)).lighter(115))
            p.drawText(rect, Qt.AlignCenter, text)

        y = self.height() - 10
        p.setPen(QPen(QColor(DIM), 1))
        p.drawLine(QPointF(self.PAD_X, y), QPointF(self.width() - self.PAD_X, y))
        p.drawPolygon(QPolygonF([QPointF(self.width() - self.PAD_X, y), QPointF(self.width() - self.PAD_X - 6, y - 3),
                                 QPointF(self.width() - self.PAD_X - 6, y + 3)]))
        p.drawText(QRectF(self.PAD_X, y - fm.height() - 1, self.width() - 2 * self.PAD_X, fm.height()),
                   Qt.AlignCenter, "入口 → 越往右離入口越遠（相對路程，不代表方位）")
        p.end()

    @staticmethod
    def _draw_node(p: QPainter, kind: str, c: QPointF) -> None:
        color = QColor(KIND_COLORS.get(kind, "#ffffff"))
        p.setPen(QPen(QColor(10, 10, 14), 1))
        p.setBrush(color)
        r = 5.5
        if kind == "entrance":
            p.drawRect(QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r))
        elif kind == "exit":
            p.drawPolygon(QPolygonF([QPointF(c.x(), c.y() - r - 1), QPointF(c.x() + r + 1, c.y()),
                                     QPointF(c.x(), c.y() + r + 1), QPointF(c.x() - r - 1, c.y())]))
        elif kind in ("boss", "boss_optional"):
            p.drawEllipse(c, r + 1.5, r + 1.5)
            p.setPen(QPen(QColor(20, 20, 20), 2))
            p.drawLine(QPointF(c.x() - 3, c.y() - 3), QPointF(c.x() + 3, c.y() + 3))
            p.drawLine(QPointF(c.x() - 3, c.y() + 3), QPointF(c.x() + 3, c.y() - 3))
        elif kind == "quest":
            path = QPainterPath()
            for i in range(10):
                rr = r + 2 if i % 2 == 0 else r / 2
                a = -1.5708 + i * 0.6283
                pt = QPointF(c.x() + rr * math.cos(a), c.y() + rr * math.sin(a))
                if i == 0:
                    path.moveTo(pt)
                else:
                    path.lineTo(pt)
            path.closeSubpath()
            p.drawPath(path)
        elif kind == "waypoint":
            p.drawEllipse(c, r, r)
            p.setBrush(QColor(10, 10, 14))
            p.drawEllipse(c, 2, 2)
        else:
            p.drawEllipse(c, 3.5, 3.5)

    def _label_rect(self, side: str, c: QPointF, tw: float, th: float) -> QRectF:
        gap = 9
        if side == "above":
            x, y = c.x() - tw / 2, c.y() - gap - th
        elif side == "left":
            x, y = c.x() - gap - tw, c.y() - th / 2
        elif side == "right":
            x, y = c.x() + gap, c.y() - th / 2
        else:
            x, y = c.x() - tw / 2, c.y() + gap - 2
        x = max(2.0, min(x, self.width() - tw - 2))
        y = max(2.0, min(y, self.height() - self.PAD_BOTTOM + 4 - th))
        return QRectF(x - 2, y, tw + 4, th)

    def label_rects(self, fm: QFontMetrics):
        """Place labels on their preferred side, falling back to other sides to avoid overlaps.

        Returns ([(node, text, rect)], number of labels that still overlap something)."""
        d = self.diagram
        if d is None:
            return [], 0
        markers = {n.id: QRectF(self._pt(n.x, n.y) - QPointF(7, 7), self._pt(n.x, n.y) + QPointF(7, 7))
                   for n in d.nodes}
        placed, clashes = [], 0
        for n in d.nodes:
            if not n.label:
                continue
            text = fm.elidedText(n.label, Qt.ElideRight, 150)
            tw, th = fm.horizontalAdvance(text), fm.height()
            c = self._pt(n.x, n.y)
            blockers = [r for i, r in markers.items() if i != n.id] + [r for _, _, r in placed]
            sides = [n.label_at] + [s for s in LABEL_SIDES if s != n.label_at]
            rects = [self._label_rect(s, c, tw, th) for s in sides]
            free = [r for r in rects if not any(r.intersects(b) for b in blockers)]
            if not free:
                clashes += 1
            placed.append((n, text, free[0] if free else rects[0]))
        return placed, clashes


class ZoneMapPanel(QWidget):
    """Expandable map-card panel under the route text; hidden when the zone has no card."""

    toggle_requested = Signal()

    def __init__(self, font: QFont, parent=None):
        super().__init__(parent)
        self.header = QLabel(self)
        self.header.setTextFormat(Qt.RichText)
        self.header.setWordWrap(True)
        self.header.setFont(font)
        self.header.setTextInteractionFlags(Qt.LinksAccessibleByMouse)
        self.header.linkActivated.connect(lambda _: self.toggle_requested.emit())
        self.diagram = DiagramWidget(font, self)
        self.body = QLabel(self)
        self.body.setTextFormat(Qt.RichText)
        self.body.setWordWrap(True)
        self.body.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        body_font = QFont(font)
        body_font.setPointSize(max(8, font.pointSize() - 1))
        self.body.setFont(body_font)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.setSpacing(4)
        lay.addWidget(self.header)
        lay.addWidget(self.diagram)
        lay.addWidget(self.body)
        self.zone_map: Optional[ZoneMap] = None

    def set_text_font(self, font: QFont) -> None:
        self.header.setFont(font)
        body_font = QFont(font)
        body_font.setPointSize(max(8, font.pointSize() - 1))
        self.body.setFont(body_font)

    def set_card(self, zm: Optional[ZoneMap], mode: str, sources: dict, interactive: bool) -> None:
        self.zone_map = zm
        if zm is None or mode == "hidden":
            self.hide()
            return
        expanded = mode == "expanded"
        arrow = "▾" if expanded else "▸"
        head = (f"<span style='color:#c9a227;font-weight:bold'>{arrow} 區域地圖卡</span>"
                f"<span style='color:{DIM}'>（典型佈局參考，非本次實際地圖）</span>")
        if not expanded:
            head += f"<br><span style='color:{TEXT}'>{_e(map_summary(zm))}</span>"
        if interactive:
            head += f"　<a href='toggle' style='color:#7fd1ff'>{'收合' if expanded else '展開'}</a>"
        elif not expanded:
            head += f"<span style='color:{DIM}'>　（右鍵選單 →區域地圖卡 可展開）</span>"
        self.header.setText(head)
        self.diagram.set_diagram(zm.diagram if expanded else None)
        self.body.setVisible(expanded)
        if expanded:
            self.body.setText(render_card_html(zm, sources))
        self.show()
