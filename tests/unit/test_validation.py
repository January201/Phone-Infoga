import pytest

from phone_osint.security.input_validation import normalize_phone, validate_domain


def test_normalize_indonesia_local_format():
    p = normalize_phone("0812-3456-7890", default_region="ID")
    assert p.e164 == "+6281234567890"
    assert p.country_iso == "ID"
    assert p.country_name == "Indonesia"
    assert p.national_number == "81234567890"


def test_normalize_india_local_format():
    p = normalize_phone("9810123456", default_region="IN")
    assert p.e164 == "+919810123456"
    assert p.country_iso == "IN"
    assert p.national_number == "9810123456"


def test_normalize_rejects_shell_injection():
    with pytest.raises(ValueError):
        normalize_phone("+628123456789;rm -rf /")
    with pytest.raises(ValueError):
        normalize_phone("$(whoami)")
    with pytest.raises(ValueError):
        normalize_phone("--help")


def test_normalize_rejects_invalid_length():
    with pytest.raises(ValueError):
        normalize_phone("+12345")
    with pytest.raises(ValueError):
        normalize_phone("+1234567890123456")


def test_validate_domain():
    assert validate_domain("Example.COM.") == "example.com"
    with pytest.raises(ValueError):
        validate_domain("not a domain; ls")
