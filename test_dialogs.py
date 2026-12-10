from dialogs import KINDS, dialog_style


def test_known_kinds():
    for kind in ("info", "warning", "error"):
        symbol, color = dialog_style(kind)
        assert symbol and color.startswith("#")


def test_unknown_kind_falls_back_to_info():
    assert dialog_style("???") == dialog_style("info")
    assert dialog_style(None) == dialog_style("info")


def test_kinds_have_distinct_colors():
    colors = [dialog_style(k)[1] for k in KINDS]
    assert len(set(colors)) == len(colors)
