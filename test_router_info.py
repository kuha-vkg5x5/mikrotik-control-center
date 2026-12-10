import pytest

from router_info import (format_router_details, format_router_summary,
                         parse_router_info)

RESOURCE = {
    "board-name": "RB951Ui-2HnD",
    "version": "7.14.3 (stable)",
    "architecture-name": "mipsbe",
    "cpu": "MIPS 24Kc V7.4",
    "cpu-count": "1",
    "cpu-frequency": "600",
    "uptime": "3d4h5m6s",
    "total-memory": str(128 * 1024 * 1024),
    "free-memory": str(64 * 1024 * 1024),
    "total-hdd-space": str(16 * 1024 * 1024),
    "free-hdd-space": str(8 * 1024 * 1024),
}
IDENTITY = {"name": "Office-GW"}
ROUTERBOARD = {"model": "RB951Ui-2HnD", "serial-number": "ABC123", "current-firmware": "7.14.3"}


# --- parse_router_info ---

def test_full_data_is_parsed():
    info = parse_router_info(RESOURCE, IDENTITY, ROUTERBOARD)
    assert info["name"] == "Office-GW"
    assert info["model"] == "RB951Ui-2HnD"
    assert info["serial"] == "ABC123"
    assert info["version"] == "7.14.3 (stable)"
    assert info["cpu"] == "MIPS 24Kc V7.4 x1 @ 600 MHz"
    assert info["ram_total"] == "128 MB"
    assert info["ram_free"] == "64 MB"


def test_missing_routerboard_falls_back_to_board_name():
    """Віртуальний роутер (CHR) не має /system/routerboard."""
    info = parse_router_info({"board-name": "CHR"}, IDENTITY, {})
    assert info["model"] == "CHR"
    assert info["serial"] == "-"
    assert info["firmware"] == "-"


def test_empty_input_gives_dashes_and_does_not_crash():
    info = parse_router_info({}, {}, {})
    assert info["name"] == "-"
    assert info["ram_total"] == "-"
    assert info["cpu"] == "-"


def test_none_input_is_treated_as_empty():
    assert parse_router_info(None, None, None)["name"] == "-"


@pytest.mark.parametrize("bad", ["abc", "", None, "12.5x"])
def test_non_numeric_memory_gives_dash(bad):
    assert parse_router_info({"total-memory": bad}, {}, {})["ram_total"] == "-"


def test_blank_values_are_treated_as_missing():
    assert parse_router_info({"version": "   "}, {}, {})["version"] == "-"


# --- форматування ---

def test_summary_contains_key_facts():
    text = format_router_summary(parse_router_info(RESOURCE, IDENTITY, ROUTERBOARD))
    assert "Office-GW" in text
    assert "RB951Ui-2HnD" in text
    assert "RouterOS 7.14.3 (stable)" in text
    assert "3d4h5m6s" in text
    assert "128 MB" in text


def test_details_has_all_labels_and_values():
    text = format_router_details(parse_router_info(RESOURCE, IDENTITY, ROUTERBOARD))
    for expected in ("Ім'я (Identity): Office-GW", "Серійний номер: ABC123",
                     "Архітектура: mipsbe", "RAM (вільно / всього): 64 MB / 128 MB"):
        assert expected in text
    assert len(text.splitlines()) == 11


def test_details_of_empty_info_does_not_crash():
    assert "Модель: -" in format_router_details(parse_router_info({}, {}, {}))
