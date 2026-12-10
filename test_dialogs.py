from dialogs import KINDS, dialog_style


def test_known_kinds():
    for kind in ("info", "warning", "error"):
        symbol, color = dialog_style(kind)
        assert symbol and color.startswith("#")


def test_unknown_kind_falls_back_to_info():
    assert dialog_style("???") == KINDS["info"]
    assert dialog_style(None) == KINDS["info"]


def test_kinds_have_distinct_colors():
    colors = [c for _, c in KINDS.values()]
    assert len(set(colors)) == len(colors)
