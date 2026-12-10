import os

import app_paths


def test_env_override(tmp_path, monkeypatch):
    monkeypatch.setenv(app_paths.ENV_OVERRIDE, str(tmp_path / "d"))
    assert app_paths.data_dir() == str(tmp_path / "d")
    assert os.path.isdir(tmp_path / "d")
    assert app_paths.data_path("x.json") == str(tmp_path / "d" / "x.json")


def test_default_dir_is_created(tmp_path, monkeypatch):
    monkeypatch.delenv(app_paths.ENV_OVERRIDE, raising=False)
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    assert os.path.isdir(app_paths.data_dir())
    assert str(tmp_path) in app_paths.data_dir()


def test_migrate_copies_old_files(tmp_path):
    old, new = tmp_path / "old", tmp_path / "new"
    old.mkdir(); new.mkdir()
    (old / "settings.json").write_text("S")
    (old / "app_lock.json").write_text("L")
    (old / "fw_history_r1.json").write_text("H")
    (old / "other.txt").write_text("no")
    (old / "backups").mkdir()
    (old / "backups" / "a.rsc").write_text("B")
    moved = app_paths.migrate_legacy(str(old), str(new))
    assert set(moved) == {"settings.json", "app_lock.json", "fw_history_r1.json", "backups"}
    assert (new / "settings.json").read_text() == "S"
    assert (new / "backups" / "a.rsc").read_text() == "B"
    assert not (new / "other.txt").exists()
    assert (old / "settings.json").exists()  # оригінали не видаляємо


def test_migrate_never_overwrites(tmp_path):
    old, new = tmp_path / "old", tmp_path / "new"
    old.mkdir(); new.mkdir()
    (old / "settings.json").write_text("OLD")
    (new / "settings.json").write_text("NEW")
    assert app_paths.migrate_legacy(str(old), str(new)) == []
    assert (new / "settings.json").read_text() == "NEW"


def test_migrate_same_dir_and_missing(tmp_path):
    assert app_paths.migrate_legacy(str(tmp_path), str(tmp_path)) == []
    assert app_paths.migrate_legacy(str(tmp_path / "nope"), str(tmp_path)) == []


def test_history_path_defaults_to_data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv(app_paths.ENV_OVERRIDE, str(tmp_path))
    from fw_history import history_path
    assert history_path("My Router") == str(tmp_path / "fw_history_My_Router.json")
