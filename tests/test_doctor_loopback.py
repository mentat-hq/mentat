import pytest
from mentat.cli import is_loopback

def test_is_loopback():
    assert is_loopback("127.0.0.1:11434") is True
    assert is_loopback("localhost:11434") is True
    assert is_loopback("::1:11434") is True
    assert is_loopback("") is True
    assert is_loopback("0.0.0.0:11434") is False
    assert is_loopback("192.168.1.1:11434") is False
    assert is_loopback("1.2.3.4") is False
