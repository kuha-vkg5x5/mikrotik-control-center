import pytest

from oui import is_private_mac, load_oui, lookup_vendor, normalize_mac

TABLE = {"3C0754": "Apple", "4C5E0C": "MikroTik"}


@pytest.mark.parametrize("raw", ["3c:07:54:aa:bb:cc", "3C-07-54-AA-BB-CC", "3c07.54aa.bbcc", "3C0754AABBCC", " 3c:07:54:aa:bb:cc "])
def test_mac_formats_are_normalized(raw):
    assert normalize_mac(raw) == "3C0754AABBCC"


@pytest.mark.parametrize("bad", [None, "", "-", "abc", "3c:07:54:aa:bb", "3c:07:54:aa:bb:cc:dd", "zz:07:54:aa:bb:cc", 123])
def test_invalid_mac_gives_none(bad):
    assert normalize_mac(bad) is None


def test_vendor_is_found_by_prefix():
    assert lookup_vendor("3C:07:54:11:22:33", TABLE) == "Apple"
    assert lookup_vendor("4c-5e-0c-00-00-01", TABLE) == "MikroTik"


def test_unknown_prefix_gives_none():
    assert lookup_vendor("00:11:22:33:44:55", TABLE) is None


def test_invalid_mac_gives_no_vendor():
    assert lookup_vendor("-", TABLE) is None


@pytest.mark.parametrize("mac", ["02:00:00:00:00:01", "DA:A1:19:00:00:01", "06:11:22:33:44:55", "FE:11:22:33:44:55"])
def test_locally_administered_mac_is_private(mac):
    assert is_private_mac(mac) is True


@pytest.mark.parametrize("mac", ["3C:07:54:00:00:01", "00:11:22:33:44:55", "-", None])
def test_global_or_invalid_mac_is_not_private(mac):
    assert is_private_mac(mac) is False


def test_private_mac_has_no_vendor_even_if_prefix_matches():
    assert lookup_vendor("3E:07:54:11:22:33", {"3E0754": "Fake"}) is None


def test_load_oui_reads_csv_and_skips_comments(tmp_path):
    p = tmp_path / "oui.csv"
    p.write_text("# коментар\n3c0754;Apple\n\nбитий рядок\n4C5E0C;MikroTik\n", encoding="utf-8")
    assert load_oui(str(p)) == {"3C0754": "Apple", "4C5E0C": "MikroTik"}


def test_load_oui_missing_file_gives_empty_table(tmp_path):
    assert load_oui(str(tmp_path / "nope.csv")) == {}


def test_bundled_oui_file_knows_common_vendors():
    """Перевіряє справжній oui.csv із проєкту."""
    assert lookup_vendor("3C:07:54:00:00:01") == "Apple"
    assert lookup_vendor("4C:5E:0C:00:00:01") == "MikroTik"
    assert "Raspberry" in lookup_vendor("DC:A6:32:00:00:01")
