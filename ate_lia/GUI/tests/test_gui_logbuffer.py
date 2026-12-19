"""logbuffer: level of each line and filtering."""

from ate_lia.GUI.logbuffer import LogBuffer


def test_levels_and_inheritance():
    b = LogBuffer()
    b.add("10:00:00 [DEBUG] ATE.ate_base: write FREQ 1")
    b.add("10:00:01 [INFO] main: start")
    b.add("10:00:02 [ERROR] setups: boom")
    b.add("Traceback (most recent call last):")
    b.add("ValueError: x")
    assert [ln.level for ln in b.lines] == ["DEBUG", "INFO", "ERROR", "ERROR", "ERROR"]
    assert len(b.filtered("DEBUG")) == 5
    assert len(b.filtered("INFO")) == 4
    assert [ln.text for ln in b.filtered("ERROR")][
        1
    ] == "Traceback (most recent call last):"
    assert b.text().endswith("ValueError: x\n")


def test_unleveled_first_line_is_info_and_limit():
    b = LogBuffer(max_lines=3)
    assert b.add("plain").level == "INFO"
    for i in range(5):
        b.add(f"10:00:0{i} [WARNING] x: {i}")
    assert len(b.lines) == 3
    assert b.lines[0].text.endswith(": 2")
    b.clear()
    assert b.text() == ""
