import json

from settings import DEFAULTS, load_settings, save_settings


# --- Читання ---

def test_missing_file_gives_defaults(tmp_path):
    assert load_settings(str(tmp_path / "nope.json")) == DEFAULTS


def test_corrupted_json_gives_defaults(tmp_path):
    p = tmp_path / "s.json"
    p.write_text("{це не json", encoding="utf-8")
    assert load_settings(str(p)) == DEFAULTS


def test_json_that_is_not_a_dict_gives_defaults(tmp_path):
    p = tmp_path / "s.json"
    p.write_text("[1, 2, 3]", encoding="utf-8")
    assert load_settings(str(p)) == DEFAULTS


def test_partial_file_is_merged_with_defaults(tmp_path):
    p = tmp_path / "s.json"
    p.write_text(json.dumps({"host": "10.0.0.1"}), encoding="utf-8")
    result = load_settings(str(p))
    assert result["host"] == "10.0.0.1"
    assert result["username"] == DEFAULTS["username"]


def test_invalid_theme_falls_back_to_default(tmp_path):
    p = tmp_path / "s.json"
    p.write_text(json.dumps({"theme": "Neon", "accent": 5}), encoding="utf-8")
    result = load_settings(str(p))
    assert result["theme"] == DEFAULTS["theme"]
    assert result["accent"] == DEFAULTS["accent"]


def test_empty_or_wrong_type_host_is_ignored(tmp_path):
    p = tmp_path / "s.json"
    p.write_text(json.dumps({"host": "   ", "username": 123}), encoding="utf-8")
    result = load_settings(str(p))
    assert result["host"] == DEFAULTS["host"]
    assert result["username"] == DEFAULTS["username"]


# --- Запис ---

def test_save_then_load_roundtrip(tmp_path):
    p = str(tmp_path / "s.json")
    data = {"host": "10.1.1.1", "username": "root", "theme": "Light", "accent": "Green", "wan_names": "ether2", "custom_accent": "#112233"}
    assert save_settings(data, p) is True
    result = load_settings(p)
    assert {k: result[k] for k in data} == data


def test_password_is_never_saved(tmp_path):
    p = tmp_path / "s.json"
    save_settings({"host": "10.1.1.1", "password": "secret123"}, str(p))
    text = p.read_text(encoding="utf-8")
    assert "secret123" not in text
    assert "password" not in json.loads(text)


def test_unknown_keys_are_dropped(tmp_path):
    p = tmp_path / "s.json"
    save_settings({"host": "10.1.1.1", "foo": "bar"}, str(p))
    assert "foo" not in json.loads(p.read_text(encoding="utf-8"))


def test_save_to_unwritable_path_returns_false(tmp_path):
    bad = str(tmp_path / "no_such_dir" / "s.json")
    assert save_settings(DEFAULTS, bad) is False


def test_save_leaves_no_temp_file(tmp_path):
    p = tmp_path / "s.json"
    save_settings(DEFAULTS, str(p))
    assert [f.name for f in tmp_path.iterdir()] == ["s.json"]


def test_wan_names_default_and_roundtrip(tmp_path):
    p = str(tmp_path / "s.json")
    assert load_settings(p)["wan_names"] == DEFAULTS["wan_names"]
    data = {**DEFAULTS, "wan_names": "ether2, WAN"}
    assert save_settings(data, p)
    assert load_settings(p)["wan_names"] == "ether2, WAN"
    (tmp_path / "s.json").write_text('{"wan_names": 5}', encoding="utf-8")
    assert load_settings(p)["wan_names"] == DEFAULTS["wan_names"]


def test_custom_accent_validation(tmp_path):
    p = tmp_path / "s.json"
    p.write_text('{"accent": "Custom", "custom_accent": "#aabbcc"}', encoding="utf-8")
    r = load_settings(str(p))
    assert r["accent"] == "Custom" and r["custom_accent"] == "#AABBCC"
    for bad in ('"red"', '"#12"', '"#GGGGGG"', "5", "null"):
        p.write_text('{"custom_accent": %s}' % bad, encoding="utf-8")
        assert load_settings(str(p))["custom_accent"] == DEFAULTS["custom_accent"]


def test_new_accents_accepted(tmp_path):
    p = tmp_path / "s.json"
    for name in ("Teal", "Pink", "Custom"):
        p.write_text('{"accent": "%s"}' % name, encoding="utf-8")
        assert load_settings(str(p))["accent"] == name


# --- Розміри вікон ---

def test_layout_defaults_and_roundtrip(tmp_path):
    p = str(tmp_path / "s.json")
    r = load_settings(p)
    assert (r["log_height"], r["table_font"], r["window"], r["maximized"], r["dialog_sizes"]) == (80, 11, "", False, {})
    data = dict(r, log_height=200, table_font=14, window="1400x800+20+30", maximized=True,
                dialog_sizes={"internet": [900, 650]})
    assert save_settings(data, p) is True
    assert load_settings(p) == data


def test_layout_values_are_clamped_and_cleaned(tmp_path):
    p = tmp_path / "s.json"
    p.write_text(json.dumps({"log_height": 99999, "table_font": 2, "window": "junk", "maximized": "yes",
                             "dialog_sizes": {"a": [10, 10], "b": [800, 600]}}), encoding="utf-8")
    r = load_settings(str(p))
    assert r["log_height"] == 600 and r["table_font"] == 10 and r["window"] == ""
    assert r["maximized"] is False and r["dialog_sizes"] == {"b": [800, 600]}
    p.write_text(json.dumps({"log_height": "abc", "table_font": None, "dialog_sizes": [1]}), encoding="utf-8")
    r = load_settings(str(p))
    assert r["log_height"] == 80 and r["table_font"] == 11 and r["dialog_sizes"] == {}
