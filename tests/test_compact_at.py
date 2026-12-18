from mentat.agent import compact_at


def test_compact_at_default_and_bounds(monkeypatch):
    monkeypatch.delenv("MENTAT_COMPACT_AT", raising=False)
    assert compact_at() == 0.85
    monkeypatch.setenv("MENTAT_COMPACT_AT", "0.6")
    assert compact_at() == 0.6
    monkeypatch.setenv("MENTAT_COMPACT_AT", "5")
    assert compact_at() == 0.95
    monkeypatch.setenv("MENTAT_COMPACT_AT", "junk")
    assert compact_at() == 0.85
