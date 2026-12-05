"""Check the shift survey draw keeps its stated probabilities and exact slots."""
import pytest
from domain import dry_survey


def test_allocate_caps_each_cell_at_one():
    probs=dry_survey.allocate([.6,.6,.3,.3,.2],4)
    assert probs==pytest.approx([1.0,1.0,.75,.75,.5])
    assert sum(probs)==pytest.approx(4)


def test_allocate_is_probability_like():
    probs=dry_survey.allocate([.5]*6,4)
    assert sum(probs)==pytest.approx(4)
    assert all(0<prob<=1 for prob in probs)


def test_draw_selects_exactly_its_picks():
    cells=[{"alert_code":f"A{index}"} for index in range(8)]
    probs=dry_survey.allocate([.4,.4,.4,.3,.3,.2,.1,.1],4)
    chosen=dry_survey.draw(cells,probs,"shift-2026-12-05")
    assert len(chosen)==4
    assert len({row["alert_code"] for row in chosen})==4


def test_draw_probability_matches_declaration():
    cells=[{"alert_code":f"A{index}"} for index in range(12)]
    probs=dry_survey.allocate([.5,.5,.5,.5,.4,.4,.3,.3,.2,.2,.1,.1],4)
    hits={row["alert_code"]:0 for row in cells}
    runs=4000
    for run in range(runs):
        for row in dry_survey.draw(cells,probs,f"seed-{run}"):
            hits[row["alert_code"]]+=1
    for cell,prob in zip(cells,probs,strict=True):
        assert hits[cell["alert_code"]]/runs==pytest.approx(prob,abs=.03)


def test_draw_prefers_harder_cells():
    cells=[{"alert_code":f"A{index}"} for index in range(4)]
    probs=dry_survey.allocate([.5,.5,.05,.05],2)
    hits={row["alert_code"]:0 for row in cells}
    runs=2000
    for run in range(runs):
        for row in dry_survey.draw(cells,probs,f"seed-{run}"):
            hits[row["alert_code"]]+=1
    assert hits["A0"]>hits["A2"] and hits["A1"]>hits["A3"]


def test_small_shift_every_cell_is_selected():
    pool=[{"alert_code":f"A{index}","difficulty":.5} for index in range(3)]
    probs,chosen=dry_survey.choose(pool,"seed")
    assert probs==[1.0,1.0,1.0]
    assert chosen==pool


def test_choose_uses_four_when_more_cells_are_available():
    pool=[{"alert_code":f"A{index}","difficulty":.4} for index in range(9)]
    probs,chosen=dry_survey.choose(pool,"seed")
    assert len(chosen)==4
    assert sum(probs)==pytest.approx(4)


def test_hardest_cells_are_always_drawn_until_they_fill_the_list():
    pool=[{"alert_code":f"A{index}","difficulty":0.0} for index in range(7)]
    pool[0]["difficulty"]=.5
    pool[1]["difficulty"]=.5
    probs,chosen=dry_survey.choose(pool,"seed")
    assert probs[0]==1.0 and probs[1]==1.0
    assert {"A0","A1"}.issubset({row["alert_code"] for row in chosen})
    assert len(chosen)==4


def test_confident_cells_keep_a_small_chance():
    pool=[{"alert_code":f"A{index}","difficulty":.5} for index in range(3)]
    pool+= [{"alert_code":f"S{index}","difficulty":0.0} for index in range(6)]
    probs,_=dry_survey.choose(pool,"seed")
    shares=[prob for prob in probs[3:]]
    assert all(0<prob<1 for prob in shares)
    assert sum(probs)==pytest.approx(4)


def test_choose_is_deterministic_for_one_shift():
    pool=[{"alert_code":f"A{index}","difficulty":index/10} for index in range(8)]
    first=dry_survey.choose(pool, dry_survey.default_seed("FOUNT-NORTH-AM"))
    second=dry_survey.choose(pool, dry_survey.default_seed("FOUNT-NORTH-AM"))
    assert [row["alert_code"] for row in first[1]]==[row["alert_code"] for row in second[1]]
