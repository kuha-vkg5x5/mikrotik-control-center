from table_text import format_table


def test_columns_align_even_with_long_values():
    lines = format_table(["#", "PROTO", "PACKETS", "COMMENT"],
                         [[0, "any", 4629326, "a"], [7, "tcp:22,8291,8729", 45, "winbox"]], right=(2,))
    assert len({line.index("|") for line in lines if "|" in line}) == 1
    assert len({line.index("|", line.index("|") + 1) for line in lines if line.count("|") >= 2}) == 1
    assert lines[2].split(" | ")[1].strip() == "any" and lines[3].split(" | ")[1].strip() == "tcp:22,8291,8729"


def test_numbers_right_aligned_and_empty_rows_ok():
    lines = format_table(["A", "NUM", "C"], [["x", 5, "c"], ["y", 12345, "d"]], right=(1,))
    assert lines[2].split(" | ")[1] == "    5" and lines[3].split(" | ")[1] == "12345"
    assert format_table(["A", "B"], []) == ["A | B", "-----"]
