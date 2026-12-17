from flow_layout import plan_rows


def test_everything_fits_in_one_row():
    assert plan_rows([(100, True), (100, True), (80, False)], 400) == [[0, 1, 2]]


def test_wraps_when_too_narrow():
    assert plan_rows([(100, True)] * 5, 250) == [[0, 1], [2, 3], [4]]


def test_single_wide_item_gets_own_row():
    assert plan_rows([(500, True), (50, True)], 300) == [[0], [1]]
    assert plan_rows([], 300) == []
