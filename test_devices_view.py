from devices_view import (DOT, PREFIX, build_header, build_rows, build_summary,
                          device_text, status_tag)


def dev(state="ONLINE", ip="192.168.1.10", host="phone"):
    return {"state": state, "ip": ip, "mac": "AA:BB:CC:DD:EE:FF",
            "hostname": host, "interface": "bridge", "expires": "9m"}


# --- статус ---

def test_online_gets_green_tag():
    assert status_tag("ONLINE") == "online"


def test_offline_gets_red_tag():
    assert status_tag("OFFLINE") == "offline"


def test_arp_and_unknown_states_count_as_offline():
    assert status_tag("ARP") == "offline"
    assert status_tag("") == "offline"
    assert status_tag(None) == "offline"


def test_status_is_case_sensitive_so_unexpected_text_is_not_green():
    assert status_tag("online") == "offline"


# --- рядки ---

def test_device_text_contains_all_fields():
    text = device_text(dev())
    for part in ("ONLINE", "192.168.1.10", "AA:BB:CC:DD:EE:FF", "phone", "bridge", "9m"):
        assert part in text


def test_long_hostname_is_truncated_to_25_chars():
    text = device_text(dev(host="x" * 40))
    assert "x" * 25 in text
    assert "x" * 26 not in text


def test_rows_keep_order_and_tags():
    rows = build_rows([dev("ONLINE", "10.0.0.1"), dev("OFFLINE", "10.0.0.2")])
    assert [tag for tag, _ in rows] == ["online", "offline"]
    assert "10.0.0.1" in rows[0][1] and "10.0.0.2" in rows[1][1]


def test_empty_device_list_gives_no_rows():
    assert build_rows([]) == []


# --- вирівнювання колонок ---

def test_header_columns_align_with_rows_after_dot():
    header_line = build_header().splitlines()[0]
    row_line = PREFIX + device_text(dev())
    for i in range(1, 6):   # перші п'ять роздільників колонок
        pos = lambda s: [k for k, ch in enumerate(s) if ch == "|"][i - 1]
        assert pos(header_line) == pos(row_line)


# --- підсумок ---

def test_summary_counts_online_and_offline():
    text = build_summary([dev("ONLINE"), dev("ONLINE"), dev("OFFLINE"), dev("ARP")])
    assert "Всього записів: 4" in text
    assert "Онлайн: 2" in text
    assert "Офлайн: 2" in text


def test_summary_of_empty_list():
    assert "Всього записів: 0" in build_summary([])


def test_dot_is_a_single_character():
    assert len(DOT) == 1
