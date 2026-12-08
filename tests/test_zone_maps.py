import copy
import json
import os
import shutil
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from poe2_overlay import data as guide_data  # noqa: E402
from poe2_overlay.guide import MAP_DISCLAIMER, UNVERIFIED, GuideState, render_text  # noqa: E402
from poe2_overlay.logparse import LineParser  # noqa: E402

GD = guide_data.load()
MAPS_FILE = os.path.join(ROOT, "data", guide_data.ZONE_MAPS_FILE)
P = LineParser()


def gen(area, lvl=1):
    return P.parse(f'2026/12/07 20:00:00 18000000 1186a8e1 [DEBUG Client 7048] '
                   f'Generating level {lvl} area "{area}" with seed 123')


def raw_maps():
    with open(MAPS_FILE, encoding="utf-8") as f:
        return json.load(f)


def problems_for(mj, tmp_path):
    p = tmp_path / guide_data.ZONE_MAPS_FILE
    p.write_text(json.dumps(mj, ensure_ascii=False), encoding="utf-8")
    gd = copy.copy(GD)
    gd.maps = guide_data.load_zone_maps(str(p))
    return guide_data.validate(gd)


def test_zone_maps_load_and_validate():
    assert GD.maps is not None and not GD.maps.fallback
    assert guide_data.validate(GD) == []
    cov = guide_data.map_coverage(GD)
    assert cov["missing"] == []
    assert cov["cards"] == cov["zones"] > 80
    assert cov["diagrams"] > 60 and cov["bosses"] > 50


def test_every_entry_has_a_known_source_and_towns_have_no_cards():
    for zid, zm in GD.maps.zones.items():
        assert not GD.zones[zid].town, zid
        for e in zm.entries():
            assert e.src and all(s in GD.maps.sources for s in e.src), zid
        if zm.diagram:
            assert any(n.kind == "entrance" for n in zm.diagram.nodes), zid


def test_card_bosses_match_route_hints():
    # Spot checks against bosses named in the route, so cards and route never disagree.
    assert [b.name_en for b in GD.zone_map("G1_1").bosses] == ["The Bloated Miller"]
    assert "Count Geonor" in [b.name_en for b in GD.zone_map("G1_15").bosses]
    assert "Jamanra, the Abomination" in [b.name_en for b in GD.zone_map("G2_12").bosses]
    assert any(n.kind == "boss" for n in GD.zone_map("G1_1").diagram.nodes)


def test_view_shows_card_on_zone_entry_and_text_marks_reference():
    st = GuideState(GD)
    st.feed(gen("G1_1"))
    v = st.view()
    assert v.zone_map is GD.zone_map("G1_1")
    out = render_text(v)
    assert MAP_DISCLAIMER in out and "浮腫米勒" in out
    assert MAP_DISCLAIMER not in render_text(v, map_card=False)
    st.feed(gen("G1_town", 15))
    assert st.view().zone_map is None


def test_unverified_entries_are_marked():
    zm = next(z for z in GD.maps.zones.values() if any(not e.verified for e in z.entries()))
    st = GuideState(GD)
    st.enter(zm.area)
    assert UNVERIFIED in render_text(st.view())


def test_validator_catches_bad_cards(tmp_path):
    mj = raw_maps()
    z = mj["zones"]["G1_1"]
    z["bosses"][0]["src"] = ["nope"]
    z["layout_tips"].append({"text": "", "src": []})
    z["layout_tips"].append("not an object")
    z["diagram"]["nodes"].append({"id": "x", "kind": "volcano", "x": 140, "y": 50, "label_at": "inside"})
    z["diagram"]["nodes"] = [n for n in z["diagram"]["nodes"] if n["kind"] != "entrance"]
    z["diagram"]["edges"].append(["x", "ghost"])
    mj["zones"]["G9_99"] = {"layout_tips": [{"text": "?", "src": ["poe2db_zone"]}]}
    mj["zones"]["G1_2"] = {}
    probs = "\n".join(problems_for(mj, tmp_path))
    for needle in ("unknown source nope", "tip 2: empty text", "tip 3: empty text", "no source",
                   "unknown kind 'volcano'", "unknown label_at 'inside'", "x/y must be 0-100",
                   "no entrance node", "bad edge ['x', 'ghost']", "G9_99: unknown area", "G1_2: empty card"):
        assert needle in probs, needle


def test_override_folder_without_zone_maps_falls_back_to_bundled(tmp_path):
    for fn in ("zones.json", "route.json"):
        shutil.copy(os.path.join(ROOT, "data", fn), tmp_path / fn)
    gd = guide_data.load(str(tmp_path))
    assert gd.maps is not None and gd.maps.fallback
    assert gd.zone_map("G1_1") is not None
    assert guide_data.validate(gd) == []

    mj = raw_maps()
    mj["zones"] = {"G1_1": {"layout_tips": [{"text": "自訂提示", "src": ["poe2db_zone"], "verified": True}]}}
    (tmp_path / guide_data.ZONE_MAPS_FILE).write_text(json.dumps(mj, ensure_ascii=False), encoding="utf-8")
    gd = guide_data.load(str(tmp_path))
    assert not gd.maps.fallback
    assert gd.zone_map("G1_1").layout_tips[0].text == "自訂提示"
    assert gd.zone_map("G1_2") is None


def test_map_panel_renders_offscreen():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6.QtWidgets")
    from PySide6.QtGui import QFont, QFontMetrics
    from PySide6.QtWidgets import QApplication

    from poe2_overlay.mapcard import DiagramWidget, ZoneMapPanel

    app = QApplication.instance() or QApplication([])
    font = QFont()
    font.setPointSize(10)
    panel = ZoneMapPanel(font)
    panel.resize(390, 400)
    zm = GD.zone_map("G1_2")
    panel.set_card(zm, "expanded", GD.maps.sources, interactive=True)
    assert panel.diagram.diagram is zm.diagram and panel.body.isVisibleTo(panel)
    assert "典型佈局參考" in panel.header.text() and "腐敗獸群" in panel.body.text()
    panel.set_card(zm, "collapsed", GD.maps.sources, interactive=False)
    assert panel.diagram.diagram is None and "頭目 1" in panel.header.text()
    panel.set_card(zm, "hidden", GD.maps.sources, interactive=False)
    assert panel.isHidden()
    panel.set_card(None, "expanded", GD.maps.sources, interactive=False)
    assert panel.isHidden()

    w = DiagramWidget(font)
    for width in (330, 390):
        w.resize(width, w.HEIGHT)
        for zid, zm in GD.maps.zones.items():
            if zm.diagram:
                w.set_diagram(zm.diagram)
                assert w.label_rects(QFontMetrics(w.small))[1] == 0, (zid, width)
                w.grab()
    app.processEvents()
