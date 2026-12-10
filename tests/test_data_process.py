import importlib.util
from pathlib import Path


SPEC = importlib.util.spec_from_file_location(
    "data_process_server",
    Path(__file__).parents[1] / "data-process" / "server.py",
)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


def test_qr_acceptance_and_limit():
    assert MODULE.normalize_qr("héllo | こんにちは") == "héllo | こんにちは"
    assert MODULE.normalize_qr("") is None
    assert MODULE.normalize_qr("x" * 2001) is None


def test_ean13_checksum():
    assert MODULE.is_valid_ean13("4006381333931")
    assert not MODULE.is_valid_ean13("4006381333932")
    assert not MODULE.is_valid_ean13("123")
