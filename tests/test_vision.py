"""Tests for vision-based UI quality assurance."""

import json
import pytest
from mentat.vision import ask_marks

def test_ask_marks_yes(tmp_path):
    # Create a valid small PNG
    # 1x1 white pixel
    image_data = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90\xe9\x09\x09\x00\x00\x00\x00IEND\xae\x42\x60\x82"
    img_path = tmp_path / "test_image.png"
    img_path.write_bytes(image_data)

    marks = [
        {"number": 1, "selector": "#btn", "box": {"x": 0, "y": 0, "w": 1, "h": 1}},
        {"number": 2, "selector": "#input", "box": {"x": 1, "y": 1, "w": 1, "h": 1}}
    ]

    # Fake chat that returns "yes"
    def fake_chat(payload):
        assert "Is element 1 visible?" in payload["prompt"]
        assert len(payload["images"]) == 1
        return {"response": "yes"}

    assert ask_marks(str(img_path), marks, "Is element 1 visible?", chat=fake_chat) is True

def test_ask_marks_no(tmp_path):
    # Create a valid small PNG
    image_data = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90\xe9\x09\x09\x00\x00\x00\x00IEND\xae\x42\x60\x82"
    img_path = tmp_path / "test_image.png"
    img_path.write_bytes(image_data)

    marks = [
        {"number": 1, "selector": "#btn", "box": {"x": 0, "y": 0, "w": 1, "h": 1}}
    ]

    # Fake chat that returns "no"
    def fake_chat(payload):
        assert "Is element 1 visible?" in payload["prompt"]
        assert len(payload["images"]) == 1
        return {"response": "no"}

    assert ask_marks(str(img_path), marks, "Is element 1 visible?", chat=fake_chat) is False
