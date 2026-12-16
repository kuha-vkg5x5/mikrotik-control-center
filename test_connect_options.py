import connect_options as co
from settings import _clean


def test_parse_port():
    assert co.parse_port("") == 8728 and co.parse_port("", 8729) == 8729
    assert co.parse_port(" 8729 ") == 8729
    assert co.parse_port("abc") is None and co.parse_port("0") is None and co.parse_port("70000") is None


def test_port_problem():
    assert "WinBox" in co.port_problem(8291)
    assert "SSH" in co.port_problem(22)
    assert co.port_problem(8728) == "" and co.port_problem(9000) == ""


def test_connection_hint():
    assert "api" in co.connection_hint(OSError("[WinError 10061] відмовила"), 8728)
    assert "8728" in co.connection_hint(ConnectionRefusedError("refused"), 8728)
    assert "не відповідає" in co.connection_hint(TimeoutError("timed out"), 8728)
    assert "логін" in co.connection_hint(Exception("invalid user name or password (6)"), 8728)
    assert co.connection_hint(Exception("щось дивне"), 8728) == ""


def test_ssl_context_does_not_verify():
    import ssl
    ctx = co.make_ssl_context()
    assert ctx.verify_mode == ssl.CERT_NONE and ctx.check_hostname is False


def test_find_winbox_saved_then_common():
    env = {"ProgramFiles": "C:\\PF", "LOCALAPPDATA": "C:\\LA"}
    assert co.find_winbox("D:\\my\\wb.exe", exists=lambda p: p == "D:\\my\\wb.exe", env=env, home="C:\\U") == "D:\\my\\wb.exe"
    hit = co.winbox_candidates(env, "C:\\U")[3]
    assert co.find_winbox("", exists=lambda p: p == hit, env=env, home="C:\\U") == hit
    assert co.find_winbox("", exists=lambda p: False, env=env, home="C:\\U") is None


def test_winbox_command_has_no_password():
    assert co.winbox_command("wb.exe", " 10.0.0.1 ", "admin") == ["wb.exe", "10.0.0.1", "admin"]
    assert co.winbox_command("wb.exe", "10.0.0.1", "") == ["wb.exe", "10.0.0.1"]


def test_settings_port_and_ssl_validated():
    s = _clean({"api_port": 8729, "use_ssl": True, "winbox_path": " C:\\wb.exe "})
    assert (s["api_port"], s["use_ssl"], s["winbox_path"]) == (8729, True, "C:\\wb.exe")
    s = _clean({"api_port": "x", "use_ssl": "yes"})
    assert (s["api_port"], s["use_ssl"]) == (8728, False)
    assert _clean({"api_port": 99999})["api_port"] == 8728
