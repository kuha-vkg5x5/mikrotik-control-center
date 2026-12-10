import os
import sys

from resources import resource_path, set_window_icon


class FakeWindow:
    def __init__(self, fail=False):
        self.fail = fail
        self.scheduled = []
        self.icon = None

    def after(self, ms, func):
        self.scheduled.append((ms, func))

    def iconbitmap(self, path):
        if self.fail:
            raise RuntimeError("no icon support")
        self.icon = path


def test_resource_path_normal_run_points_next_to_module():
    path = resource_path("app.ico")
    assert path.endswith("app.ico")
    assert os.path.dirname(path) == os.path.dirname(os.path.abspath(sys.modules["resources"].__file__))


def test_resource_path_inside_frozen_exe(monkeypatch):
    monkeypatch.setattr(sys, "_MEIPASS", "C:/temp/_MEI123", raising=False)
    assert resource_path("app.ico") == os.path.join("C:/temp/_MEI123", "app.ico")


def test_icon_is_applied_after_delay(monkeypatch, tmp_path):
    (tmp_path / "app.ico").write_bytes(b"x")
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    win = FakeWindow()
    assert set_window_icon(win) is True
    ms, func = win.scheduled[0]
    assert ms >= 200            # після того, як customtkinter поставить власну іконку
    func()
    assert win.icon == str(tmp_path / "app.ico")


def test_missing_icon_file_is_ignored(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    win = FakeWindow()
    assert set_window_icon(win) is False
    assert win.scheduled == []


def test_icon_error_does_not_crash(monkeypatch, tmp_path):
    (tmp_path / "app.ico").write_bytes(b"x")
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    win = FakeWindow(fail=True)
    set_window_icon(win)
    win.scheduled[0][1]()       # не має кидати виняток
