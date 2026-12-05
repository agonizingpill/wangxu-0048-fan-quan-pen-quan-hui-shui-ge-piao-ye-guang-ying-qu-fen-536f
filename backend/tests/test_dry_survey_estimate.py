"""Check that missing photographs yield two honest bounds and late ones merge them."""
import pytest
from core.errors import DomainError
from domain import dry_survey


def samples(*rows):
    return [{"inclusion_prob":prob,"leaves_visible":visible} for prob,visible in rows]


def test_complete_cells_give_one_weighted_share():
    result=dry_survey.summarize(samples((.5,True),(1.0,False)),4)
    assert result["status"]=="settled"
    assert result["cells_missing"]==0
    assert result["estimate"]==pytest.approx((True/.5)/(1/.5+1/1.0))


def test_estimate_scales_to_the_population():
    result=dry_survey.summarize(samples((.5,True),(1.0,False)),4)
    assert result["population_cells"]==4
    assert result["cells_with_leaves"]==pytest.approx(2/3*4)


def test_every_shot_leaf_is_one():
    assert dry_survey.summarize(samples((.5,True),(1.0,True)),4)["estimate"]==pytest.approx(1)


def test_every_shot_shadow_is_zero():
    assert dry_survey.summarize(samples((.5,False),(1.0,False)),4)["estimate"]==pytest.approx(0)


def test_missing_photo_yields_two_cell_bounds():
    result=dry_survey.summarize(samples((.5,True),(1.0,None)),4)
    assert result["status"]=="provisional"
    assert result["cells_missing"]==1
    weight=1/.5+1/1.0
    assert result["estimate_if_missing_leaf"]==pytest.approx((1/.5+1)/weight)
    assert result["estimate_if_missing_no_leaf"]==pytest.approx((1/.5)/weight)
    assert result["cells_if_missing_no_leaf"]==pytest.approx(2/3*4)
    assert result["cells_if_missing_leaf"]==pytest.approx(4.0)


def test_late_photo_merges_the_bounds():
    pending=dry_survey.summarize(samples((.5,True),(1.0,None)),4)
    settled=dry_survey.summarize(samples((.5,True),(1.0,True)),4)
    assert settled["status"]=="settled"
    assert settled["estimate"]==pytest.approx(pending["estimate_if_missing_leaf"])


def test_missing_bounds_are_weighted_not_naive_counts():
    result=dry_survey.summarize(samples((.2,True),(1.0,None)),2)
    assert result["estimate_if_missing_no_leaf"]==pytest.approx(5/6)
    assert result["estimate_if_missing_leaf"]==pytest.approx(1)


def test_no_samples_is_rejected():
    with pytest.raises(DomainError):
        dry_survey.summarize([],0)


def test_difficulty_peaks_on_uncertain_optical_calls():
    sure=dry_survey.difficulty({"leaf":.02,"shadow":.98})
    unsure=dry_survey.difficulty({"leaf":.49,"shadow":.51})
    assert unsure>sure
    assert unsure==pytest.approx(.49)
    assert sure==pytest.approx(.02)
