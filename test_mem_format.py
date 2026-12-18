from mem_format import detail_lines, format_size, usage
from internet_view import smooth_curve


def test_format_size():
    assert format_size(512 * 1024 * 1024) == "512 MB"
    assert format_size(1536) == "1.5 KB"
    assert format_size(0) == "0 B"


def test_usage_and_lines():
    u = usage(1000, 250)
    assert u == {"total": 1000, "used": 750, "free": 250, "pct": 75.0}
    assert usage(None, None)["pct"] == 0.0
    text = detail_lines(usage(512 * 1024 ** 2, 384 * 1024 ** 2))
    assert "Всього: 512 MB" in text and "Зайнято: 128 MB" in text and "Вільно: 384 MB" in text
    assert detail_lines(usage(0, 0)) == ""


def test_smooth_curve_ends_and_is_monotonic():
    pts = smooth_curve(0, 10, 40, 50)
    assert pts[0] == (0, 10) and pts[-1] == (40, 50)
    ys = [y for _, y in pts]
    assert ys == sorted(ys)
    assert abs(pts[1][1] - 10) < abs(pts[len(pts) // 2][1] - 10)   # повільний старт — не пряма лінія


def test_quality_shares():
    from internet_view import quality_shares
    samples = [(0, 2), (1, 2), (2, 1), (3, 0), (9, 2)]
    out = quality_shares(samples, 0, 10, 2)
    assert len(out) == 2
    first = out[0][1]
    assert abs(first[2] - 0.5) < 1e-9 and abs(first[1] - 0.25) < 1e-9 and abs(first[0] - 0.25) < 1e-9
    assert out[1][1][2] == 1.0
    assert quality_shares([], 0, 10, 5) == []
