import pytest

from chart_data import average, bucketize, format_value, nice_ceiling, time_labels


def test_bucketize_basic():
    assert bucketize([1, 3, 2, 6], 2) == [(1, 2, 3), (2, 4, 6)]


def test_bucketize_more_buckets_than_values():
    assert bucketize([5, 7], 10) == [(5, 5, 5), (7, 7, 7)]


@pytest.mark.parametrize("vals,b", [([], 5), ([1, 2], 0), ([1, 2], -3)])
def test_bucketize_empty_or_bad(vals, b):
    assert bucketize(vals, b) == []


def test_bucketize_covers_all_values():
    data = list(range(100))
    out = bucketize(data, 7)
    assert len(out) == 7
    assert out[0][0] == 0 and out[-1][2] == 99
    assert all(lo <= avg <= hi for lo, avg, hi in out)


def test_average():
    assert average([2, 4]) == 3
    assert average([]) is None


def test_time_labels():
    labels = time_labels([0, 10, 20, 30, 40, 50, 60], 4)
    assert [i for i, _ in labels] == [0, 2, 4, 6]
    assert all(len(t) == 8 for _, t in labels)
    assert time_labels([]) == []
    assert len(time_labels([5], 4)) == 1


@pytest.mark.parametrize("v,exp", [(0, 1), (0.3, 1), (3, 5), (7, 10), (12, 20), (80, 100), (100, 100), (101, 200)])
def test_nice_ceiling(v, exp):
    assert nice_ceiling(v) == exp


def test_format_value():
    assert format_value(None, "%") == "-"
    assert format_value(65.0, "bpm") == "65 bpm"
    assert format_value(2.456, "Mbps") == "2.5 Mbps"
    assert format_value(150.7, "Mbps") == "151 Mbps"
