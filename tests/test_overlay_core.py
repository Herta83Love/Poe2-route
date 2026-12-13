import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from poe2_overlay import data as guide_data  # noqa: E402
from poe2_overlay.guide import GuideState, render_text  # noqa: E402
from poe2_overlay.logparse import (AreaEntered, AreaGenerated, LevelUp, LineParser,  # noqa: E402
                                   PartyJoined, SceneSource)
from poe2_overlay.sources import LogTailer, ReplaySource, read_tail_lines  # noqa: E402

GD = guide_data.load()
P = LineParser()
PFX = "2026/12/07 20:00:00 18000000 1186a8e1 "


def ev(msg, level="INFO"):
    return P.parse(f"{PFX}[{level} Client 7048] {msg}")


def gen(area, lvl=1):
    return ev(f'Generating level {lvl} area "{area}" with seed 123', "DEBUG")


def test_parse_lines():
    assert gen("G1_1") == AreaGenerated("G1_1", 1, gen("G1_1").ts)
    assert isinstance(ev("[SCENE] Set Source [The Riverbank]"), SceneSource)
    assert ev("[SCENE] Set Source [(null)]") is None
    assert ev(": You have entered The Riverbank.").name == "The Riverbank"
    assert ev(": 你已進入：河岸。").name == "河岸"
    lv = ev(": Jackie (Monk) is now level 7")
    assert isinstance(lv, LevelUp) and lv.level == 7 and lv.char_class == "Monk"
    assert isinstance(ev(": Kalandra has joined the area."), PartyJoined)
    assert ev("#Global chat: You have entered nothing") is None
    assert ev("[HTTP2] User agent: PoE") is None


def test_data_is_consistent():
    assert guide_data.validate(GD) == []
    act1 = {s.area for s in GD.steps if s.act == 1}
    assert {"G1_1", "G1_TOWN", "G1_15"} <= act1
    assert {s.act for s in GD.steps} == {1, 2, 3, 4, 5, 6}
    assert GD.act_label(5) == "舊間歇（0.5.x）"


def test_route_advances_and_town_tasks():
    st = GuideState(GD)
    for e in (gen("G1_1"), gen("G1_town"), gen("G1_2"), gen("G1_4"), gen("G1_5")):
        st.feed(e)
    assert st.view().step.id == "a1-06"
    st.feed(gen("G1_town", 15))
    v = st.view()
    assert v.is_town and v.on_route and v.step.id == "a1-07"
    assert any("倫利" in n for n in v.npcs)


def test_unplanned_town_visit_does_not_skip_steps():
    st = GuideState(GD)
    for e in (gen("G1_1"), gen("G1_town"), gen("G1_2")):
        st.feed(e)
    st.feed(gen("G1_town", 15))  # sell trip from Clearfell
    v = st.view()
    assert v.step.id == "a1-03" and not v.on_route
    st.feed(gen("G1_2", 2))
    assert st.view().on_route


def test_sell_trip_from_grelwood_keeps_red_vale_step():
    st = GuideState(GD)
    for e in (gen("G1_1"), gen("G1_town"), gen("G1_2"), gen("G1_4"), gen("G1_town"), gen("G1_4"), gen("G1_5")):
        st.feed(e)
    assert st.view().step.id == "a1-06"


def test_full_replay_visits_every_step_in_order():
    _, visited = _replay_all("campaign-en.log")
    assert visited == sorted(visited)
    assert set(visited) == set(range(len(GD.steps)))


def test_name_fallback_when_no_area_id_line():
    st = GuideState(GD)
    st.feed(ev(": You have entered The Riverbank."))
    assert st.area_id == "G1_1"
    st.feed(ev("[SCENE] Set Source [皆伐營地]"))
    assert st.area_id == "G1_TOWN"
    assert st.view().step.id == "a1-02"


def test_name_lines_after_area_id_are_ignored():
    st = GuideState(GD)
    st.feed(gen("G2_3a", 20))
    st.feed(ev("[SCENE] Set Source [The Halani Gates]"))
    st.feed(ev(": You have entered The Halani Gates."))
    assert st.area_id == "G2_3A"  # name alone would have resolved to the other variant


def test_party_member_level_up_ignored():
    st = GuideState(GD)
    st.feed(gen("G1_2", 2))
    st.feed(ev(": Kalandra has joined the area."))
    st.feed(ev(": Kalandra (Witch) is now level 9"))
    assert st.char_level is None
    st.feed(gen("G1_4", 4))
    st.feed(ev(": Jackie (Monk) is now level 5"))
    st.feed(ev(": Kalandra (Witch) is now level 10"))
    assert (st.character, st.char_level) == ("Jackie", 5)


def test_class_layer_tips():
    st = GuideState(GD, class_id="monk")
    st.feed(gen("G1_1"))
    st.feed(gen("G1_town"))
    v = st.view()
    assert v.class_name == "武僧" and v.class_tips
    assert "武僧" in render_text(v)


def test_persistence_roundtrip():
    st = GuideState(GD)
    st.jump_to_area("G2_6")
    d = st.to_dict()
    st2 = GuideState(GD)
    st2.load_dict(d)
    assert st2.view().step.area == "G2_6"


def _replay_all(fn):
    st = GuideState(GD)
    visited = []
    ReplaySource(os.path.join(ROOT, "samples", fn),
                 lambda line: st.feed(P.parse(line)) and visited.append(st.cursor),
                 fixed_interval=0).run()
    return st, visited


def test_full_replay_reaches_endgame_both_languages():
    for fn in ("campaign-en.log", "campaign-zh-tw.log"):
        st, _ = _replay_all(fn)
        assert st.view().step.id == "e-02", fn
        assert st.character == "Jackie"


def test_tailer_reads_appended_lines_and_handles_truncation(tmp_path):
    f = tmp_path / "Client.txt"
    f.write_text("old line\n", encoding="utf-8")
    got = []
    t = LogTailer(str(f), got.append)
    t.poll_once()  # starts at end of file
    with open(f, "a", encoding="utf-8") as fh:
        fh.write("a\nb partial")
    t.poll_once()
    assert got == ["a"]
    with open(f, "a", encoding="utf-8") as fh:
        fh.write(" done\r\n")
    t.poll_once()
    assert got == ["a", "b partial done"]
    f.write_text("new\n", encoding="utf-8")
    t.poll_once()
    assert got[-1] == "new"
    assert read_tail_lines(str(f)) == ["new"]


def test_recorded_act1_shortcuts_advance_the_navigation():
    from poe2_overlay.guide import GuideState
    state = GuideState(GD)
    assert state.jump_to_step("a1-06")
    state.enter("G1_4")
    assert state.view().step.id == "a1-08"
    state.enter("G1_6")
    assert state.view().step.id == "a1-10"
    assert state.jump_to_step("a1-20")
    state.enter("G1_14")
    assert state.view().step.id == "a1-26"


def test_act4_transition_does_not_direct_players_into_old_interludes():
    from poe2_overlay.guide import GuideState
    state = GuideState(GD)
    assert state.jump_to_step("a4-24")
    view = state.view()
    assert view.next_zone_name is None
    assert "第 5 章" in view.step.title
