import json
import os

import pytest

import credentials as cr


def fake_store(path, **kw):
    # «шифр» для тестів: розворот байтів (оборотний, але не відкритий текст)
    return cr.CredentialStore(str(path), protect=lambda b: b[::-1], unprotect=lambda b: b[::-1], **kw)


def test_save_and_get_password_roundtrip(tmp_path):
    s = fake_store(tmp_path / "d.json")
    assert s.save("192.168.50.1", "admin", "p@ss Пароль")
    assert s.get_password("192.168.50.1", "admin") == "p@ss Пароль"
    assert s.list() == [{"host": "192.168.50.1", "username": "admin", "has_password": True}]
    assert s.has("192.168.50.1", "admin") and not s.has("10.0.0.1", "admin")


def test_password_is_never_plaintext_in_file(tmp_path):
    p = tmp_path / "d.json"
    fake_store(p).save("1.1.1.1", "admin", "SuperSecret123")
    raw = p.read_text(encoding="utf-8")
    assert "SuperSecret123" not in raw and "SuperSecret123"[::-1] not in raw      # ні відкритого, ні «розвернутого»
    assert "pw" in json.loads(raw)["profiles"][0]


def test_update_replaces_same_host_and_user_case_insensitive(tmp_path):
    s = fake_store(tmp_path / "d.json")
    s.save("Router.Local", "admin", "one")
    s.save("router.local", "admin", "two")
    assert len(s.list()) == 1 and s.get_password("ROUTER.LOCAL", "admin") == "two"
    s.save("router.local", "other", "x")
    assert len(s.list()) == 2


def test_most_recent_first_and_cap(tmp_path, monkeypatch):
    s = fake_store(tmp_path / "d.json")
    t = iter(range(1000, 2000))
    monkeypatch.setattr(cr.time, "time", lambda: next(t))
    s.save("a", "u", "1"); s.save("b", "u", "2"); s.save("a", "u", "3")
    assert [x["host"] for x in s.list()] == ["a", "b"]
    for i in range(cr.MAX_PROFILES + 5):
        s.save(f"h{i}", "u", "x")
    assert len(s.list()) == cr.MAX_PROFILES and s.list()[0]["host"] == f"h{cr.MAX_PROFILES + 4}"


def test_empty_password_saves_login_only(tmp_path):
    s = fake_store(tmp_path / "d.json")
    assert s.save("1.2.3.4", "admin", "")
    assert s.list()[0]["has_password"] is False and s.get_password("1.2.3.4", "admin") == ""


def test_without_encryption_only_login_is_saved(tmp_path):
    s = cr.CredentialStore(str(tmp_path / "d.json"), protect=None, unprotect=None) if not cr.dpapi_available() else None
    if s is None:
        pytest.skip("на Windows шифрування доступне за замовчуванням")
    assert not s.can_store_password
    assert s.save("1.2.3.4", "admin", "secret")
    assert "secret" not in (tmp_path / "d.json").read_text()
    assert s.list()[0]["has_password"] is False and s.get_password("1.2.3.4", "admin") == ""


def test_invalid_input_and_broken_files(tmp_path):
    p = tmp_path / "d.json"
    s = fake_store(p)
    assert not s.save("", "admin", "x") and not s.save("1.1.1.1", "  ", "x")
    p.write_text("{not json")
    assert s.list() == [] and s.get_password("a", "b") == ""
    p.write_text(json.dumps({"profiles": [1, {"host": "", "username": "u"}, {"host": "h", "username": "u", "pw": "!!"}]}))
    assert [x["host"] for x in s.list()] == ["h"]
    assert s.get_password("h", "u") == ""                      # зіпсований пароль -> порожньо, без винятку
    p.write_text("[1,2]")
    assert s.list() == []


def test_decrypt_failure_returns_empty(tmp_path):
    def bad(_):
        raise OSError("інший користувач Windows")
    s = cr.CredentialStore(str(tmp_path / "d.json"), protect=lambda b: b, unprotect=bad)
    s.save("h", "u", "pw")
    assert s.get_password("h", "u") == ""


def test_encrypt_failure_saves_login_only(tmp_path):
    def bad(_):
        raise OSError("fail")
    s = cr.CredentialStore(str(tmp_path / "d.json"), protect=bad, unprotect=bad)
    assert s.save("h", "u", "pw") and s.list()[0]["has_password"] is False


def test_delete_and_clear(tmp_path):
    s = fake_store(tmp_path / "d.json")
    s.save("a", "u", "1"); s.save("b", "u", "2")
    assert s.delete("A", "u") and [x["host"] for x in s.list()] == ["b"]
    assert not s.delete("nope", "u")
    assert s.clear() and s.list() == [] and s.get_password("b", "u") == ""
    assert fake_store(tmp_path / "none.json").clear()          # немає файлу — теж ок


@pytest.mark.skipif(os.name != "nt", reason="DPAPI є лише у Windows")
def test_real_dpapi_roundtrip_on_windows(tmp_path):
    secret = "Пароль-123 !@#"
    enc = cr.dpapi_protect(secret.encode("utf-8"))
    assert secret.encode("utf-8") not in enc
    assert cr.dpapi_unprotect(enc).decode("utf-8") == secret
    with pytest.raises(OSError):
        cr.dpapi_unprotect(enc[:-3] + b"xyz")                  # пошкоджені дані
    s = cr.CredentialStore(str(tmp_path / "d.json"))
    assert s.can_store_password and s.save("1.1.1.1", "admin", secret)
    assert s.get_password("1.1.1.1", "admin") == secret
    assert secret not in (tmp_path / "d.json").read_text(encoding="utf-8")
