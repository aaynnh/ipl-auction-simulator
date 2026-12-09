from src.sim.form import form_index, impact


def S(*rows): return [[2025 - i, *r] for i, r in enumerate(rows)]      # [matches, runs, balls, sixes, bowl balls, runs conceded, wickets, outs]


def test_no_record_is_neutral():
    assert form_index(S((0, 0, 0, 0, 0, 0, 0, 0), (0, 0, 0, 0, 0, 0, 0, 0))) == 0.0


def test_missed_last_season_is_negative():
    assert form_index(S((0, 0, 0, 0, 0, 0, 0, 0), (12, 300, 220, 10, 0, 0, 0, 10))) == -0.4


def test_dip_negative_rise_positive_and_bounded():
    dip = form_index(S((6, 55, 52, 2, 0, 0, 0, 6), (9, 330, 141, 28, 0, 0, 0, 9)))
    rise = form_index(S((14, 520, 330, 30, 0, 0, 0, 12), (8, 90, 80, 3, 0, 0, 0, 8)))
    assert -1 <= dip < 0 < rise <= 1


def test_small_sample_is_discounted():
    big = form_index(S((14, 520, 330, 30, 0, 0, 0, 12), (8, 90, 80, 3, 0, 0, 0, 8)))
    few = form_index(S((2, 100, 60, 8, 0, 0, 0, 2), (8, 90, 80, 3, 0, 0, 0, 8)))
    assert abs(few) < abs(big)


def test_impact_counts_wickets_and_economy():
    assert impact(0, 0, 24, 24, 3) > impact(0, 0, 24, 40, 3) > impact(0, 0, 24, 40, 0)
