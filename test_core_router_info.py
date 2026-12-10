"""Перевіряє MikroTikManager.get_router_info на підробному (fake) роутері."""
from core_mikrotik import MikroTikManager


class FakeApi:
    def __init__(self, tables):
        self.tables = tables

    def path(self, *parts):
        data = self.tables[parts]
        if isinstance(data, Exception):
            raise data
        return iter(data)


def make_manager(tables):
    mt = MikroTikManager()
    mt.api = FakeApi(tables)
    return mt


def test_get_router_info_collects_three_tables():
    mt = make_manager({
        ("system", "resource"): [{"board-name": "hAP", "version": "7.1", "total-memory": "268435456"}],
        ("system", "identity"): [{"name": "GW"}],
        ("system", "routerboard"): [{"model": "hAP ac2", "serial-number": "XYZ"}],
    })
    info = mt.get_router_info()
    assert info["name"] == "GW"
    assert info["model"] == "hAP ac2"
    assert info["serial"] == "XYZ"
    assert info["ram_total"] == "256 MB"


def test_get_router_info_survives_missing_routerboard():
    mt = make_manager({
        ("system", "resource"): [{"board-name": "CHR"}],
        ("system", "identity"): [{"name": "VM"}],
        ("system", "routerboard"): RuntimeError("no such command"),
    })
    info = mt.get_router_info()
    assert info["model"] == "CHR"
    assert info["serial"] == "-"


def test_get_router_info_survives_empty_answers():
    mt = make_manager({
        ("system", "resource"): [],
        ("system", "identity"): [],
        ("system", "routerboard"): [],
    })
    assert mt.get_router_info()["name"] == "-"
