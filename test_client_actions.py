import client_actions as ca
from core_mikrotik import MikroTikManager


# ---------- чиста логіка ----------

def test_host_of():
    assert ca.host_of("192.168.50.10:443") == "192.168.50.10"
    assert ca.host_of("192.168.50.10") == "192.168.50.10"
    assert ca.host_of(None) == ""


def test_wifi_ids_match_mac_in_any_format():
    rows = [{".id": "*1", "mac-address": "AA:BB:CC:DD:EE:01"}, {".id": "*2", "mac-address": "AA:BB:CC:DD:EE:02"}, {"mac-address": "AA:BB:CC:DD:EE:01"}]
    assert ca.wifi_ids(rows, "aa-bb-cc-dd-ee-01") == ["*1"]
    assert ca.wifi_ids(rows, "не mac") == []


def test_lease_ids_only_dynamic():
    leases = [
        {".id": "*A", "mac-address": "AA:BB:CC:DD:EE:01", "dynamic": True},
        {".id": "*B", "mac-address": "AA:BB:CC:DD:EE:01", "dynamic": False},          # статична оренда — не чіпаємо
        {".id": "*C", "address": "192.168.50.10", "dynamic": "true"},
        {".id": "*D", "mac-address": "AA:BB:CC:DD:EE:99", "dynamic": True},
    ]
    assert ca.lease_ids(leases, "AA:BB:CC:DD:EE:01", "192.168.50.10") == ["*A", "*C"]


def test_connection_ids_match_client_on_any_side_and_cap():
    conns = [{".id": "*1", "src-address": "192.168.50.10:5000", "dst-address": "8.8.8.8:53"},
             {".id": "*2", "src-address": "1.2.3.4:1", "reply-dst-address": "192.168.50.10:80"},
             {".id": "*3", "src-address": "192.168.50.11:5000", "dst-address": "8.8.8.8:53"}]
    assert ca.connection_ids(conns, "192.168.50.10") == ["*1", "*2"]
    assert ca.connection_ids(conns, "") == []
    many = [{".id": f"*{i}", "src-address": "10.0.0.5:1"} for i in range(ca.MAX_CONNECTIONS + 50)]
    assert len(ca.connection_ids(many, "10.0.0.5")) == ca.MAX_CONNECTIONS


def test_chunks_and_wol_helpers():
    assert ca.chunks(list(range(5)), 2) == [[0, 1], [2, 3], [4]]
    assert ca.wol_interface("bridge", []) == "bridge"
    assert ca.wol_interface("-", [{"name": "br0"}]) == "br0"
    assert ca.wol_interface("", []) is None
    assert ca.format_mac("aabbccddeeff") == "AA:BB:CC:DD:EE:FF"
    assert ca.format_mac("xyz") is None


# ---------- методи MikroTikManager на фейковому API ----------

class Path:
    def __init__(self, api, parts):
        self.api, self.parts = api, parts

    def __iter__(self):
        data = self.api.tables.get(self.parts)
        if isinstance(data, Exception):
            raise data
        if data is None:
            raise KeyError(self.parts)
        return iter(list(data))

    def remove(self, *ids):
        self.api.removed.append((self.parts, ids))


class Api:
    def __init__(self, tables, wol_error=None):
        self.tables, self.removed, self.calls, self.wol_error = tables, [], [], wol_error

    def path(self, *parts):
        return Path(self, parts)

    def __call__(self, cmd, **kw):
        self.calls.append((cmd, kw))
        if self.wol_error:
            raise self.wol_error
        return iter([])


def manager(api):
    m = MikroTikManager.__new__(MikroTikManager)
    import threading
    m.api, m.lock = api, threading.RLock()
    return m


def test_reconnect_wifi_client_removes_registration_only():
    api = Api({("interface", "wifi", "registration-table"): [{".id": "*5", "mac-address": "AA:BB:CC:DD:EE:01"}],
               ("ip", "dhcp-server", "lease"): [{".id": "*L", "mac-address": "AA:BB:CC:DD:EE:01", "dynamic": True}]})
    res = manager(api).reconnect_client("192.168.50.10", "AA:BB:CC:DD:EE:01")
    assert res["ok"] and res["method"] == "wifi"
    assert api.removed == [(("interface", "wifi", "registration-table"), ("*5",))]       # оренду не чіпали


def test_reconnect_wired_client_removes_dynamic_lease_and_connections():
    conns = [{".id": f"*{i}", "src-address": "192.168.50.10:%d" % (1000 + i)} for i in range(150)]
    api = Api({("ip", "dhcp-server", "lease"): [{".id": "*L", "mac-address": "AA:BB:CC:DD:EE:01", "dynamic": True},
                                                {".id": "*S", "mac-address": "AA:BB:CC:DD:EE:01", "dynamic": False}],
               ("ip", "firewall", "connection"): conns})
    res = manager(api).reconnect_client("192.168.50.10", "AA:BB:CC:DD:EE:01")
    assert res["ok"] and res["method"] == "wired"
    assert api.removed[0] == (("ip", "dhcp-server", "lease"), ("*L",))                   # статичну оренду не видаляли
    sizes = [len(ids) for parts, ids in api.removed if parts == ("ip", "firewall", "connection")]
    assert sizes == [100, 50]                                                           # порціями по 100


def test_reconnect_nothing_found_is_not_ok():
    api = Api({})
    res = manager(api).reconnect_client("192.168.50.10", "AA:BB:CC:DD:EE:01")
    assert not res["ok"] and api.removed == []


def test_reconnect_router_error_is_reported_not_raised():
    class Boom(Api):
        def path(self, *parts):
            p = super().path(*parts)
            p.remove = lambda *ids: (_ for _ in ()).throw(RuntimeError("немає доступу"))
            return p
    api = Boom({("ip", "dhcp-server", "lease"): [{".id": "*L", "mac-address": "AA:BB:CC:DD:EE:01", "dynamic": True}]})
    res = manager(api).reconnect_client("192.168.50.10", "AA:BB:CC:DD:EE:01")
    assert not res["ok"] and "немає доступу" in res["message"]


def test_wake_client_sends_magic_packet():
    api = Api({("interface", "bridge"): [{"name": "bridge"}]})
    res = manager(api).wake_client("aabbccddeeff", "-")
    assert res["ok"] and res["method"] == "wol"
    assert api.calls == [("/tool/wol", {"mac": "AA:BB:CC:DD:EE:FF", "interface": "bridge"})]


def test_wake_client_validation_and_errors():
    m = manager(Api({}))
    assert not m.wake_client("не mac")["ok"]
    assert not m.wake_client("aabbccddeeff", "-")["ok"]                                  # немає мосту й інтерфейсу
    res = manager(Api({}, wol_error=RuntimeError("wol boom"))).wake_client("aabbccddeeff", "bridge")
    assert not res["ok"] and "wol boom" in res["message"]


def test_device_title():
    assert ca.device_title({"hostname": "pc1", "ip": "10.0.0.5"}) == "pc1 (10.0.0.5)"
    assert ca.device_title({"hostname": "", "ip": "10.0.0.5"}) == "10.0.0.5"


# ---------- перезавантаження іншого роутера ----------

class FakeApi:
    def __init__(self, exc=None):
        self.exc, self.calls, self.closed = exc, [], False

    def __call__(self, cmd, **kw):
        self.calls.append(cmd)
        if self.exc:
            raise self.exc
        return iter([])

    def close(self):
        self.closed = True


def _reboot(api=None, connect_exc=None, host="192.168.50.2", user="admin", pw="x"):
    from core_mikrotik import reboot_router

    def fake_connect(**kw):
        if connect_exc:
            raise connect_exc
        return api
    return reboot_router(host, user, pw, connect_fn=fake_connect)


def test_reboot_ok():
    api = FakeApi()
    res = _reboot(api)
    assert res["ok"] and api.calls == ["/system/reboot"] and api.closed


def test_reboot_connection_drop_is_success():
    assert _reboot(FakeApi(ConnectionError("closed")))["ok"]
    assert _reboot(FakeApi(EOFError()))["ok"]


def test_reboot_refused_or_connect_failed():
    assert not _reboot(FakeApi(RuntimeError("not enough permissions")))["ok"]
    res = _reboot(connect_exc=OSError("timeout"))
    assert not res["ok"] and "192.168.50.2" in res["message"]


def test_reboot_bad_input():
    assert not _reboot(FakeApi(), host="не ip")["ok"]
    assert not _reboot(FakeApi(), pw="пароль")["ok"]


def test_saved_login_prefers_password_profile():
    profiles = [{"host": "10.0.0.1", "username": "a", "has_password": False},
                {"host": "10.0.0.1", "username": "b", "has_password": True},
                {"host": "10.0.0.2", "username": "c", "has_password": True}]
    assert ca.saved_login(profiles, "10.0.0.1") == "b"
    assert ca.saved_login(profiles, "10.0.0.9") is None
