import json
import subprocess
import threading
import urllib.error
import urllib.request
from unittest.mock import patch

from phone_osint.core.engine_manager import EngineManager
from phone_osint.engines.base import EngineResult
from phone_osint.engines.phone.abstractapi import AbstractAPIEngine
from phone_osint.engines.phone.ghostintel_cli import GhostIntelCLIEngine
from phone_osint.engines.phone.hlr_lookup import HLRLookupEngine
from phone_osint.engines.phone.india_dnd import IndiaDNDEngine
from phone_osint.engines.phone.ipqs import IPQualityScoreEngine
from phone_osint.engines.phone.numverify import NumVerifyEngine
from phone_osint.engines.phone.opencnam import OpenCNAMEngine
from phone_osint.engines.phone.phoneinfoga_cli import PhoneInfogaCLIEngine
from phone_osint.engines.phone.spiderfoot_hx import SpiderFootHXEngine
from phone_osint.engines.phone.truecaller import TruecallerEngine
from phone_osint.engines.phone.twilio_lookup import TwilioLookupEngine
from phone_osint.interfaces.cli.main import main as cli_main
from phone_osint.interfaces.web_ui.server import create_server
from phone_osint.plugins.ai.local_analyzer import analyze_report
from phone_osint.security.input_validation import normalize_phone


def test_numverify_parses_real_payload(monkeypatch):
    monkeypatch.setenv("NUMVERIFY_API_KEY", "test-key")
    payload = {
        "valid": True,
        "number": "6281234567890",
        "country_code": "ID",
        "country_name": "Indonesia",
        "location": "Jakarta",
        "carrier": "Telkomsel",
        "line_type": "mobile",
    }
    with patch("phone_osint.engines.phone.numverify.http_get_json", return_value=payload):
        res = NumVerifyEngine().lookup(normalize_phone("+6281234567890"))
    assert isinstance(res, EngineResult)
    assert res.valid is True
    assert res.carrier == "Telkomsel"
    assert res.location == "Jakarta"
    assert res.is_voip is False


def test_twilio_parses_real_payload(monkeypatch):
    monkeypatch.setenv("TWILIO_ACCOUNT_SID", "AC123")
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "tok")
    payload = {
        "valid": True,
        "country_code": "IN",
        "line_type_intelligence": {
            "type": "nonFixedVoip",
            "carrier_name": "Bandwidth",
            "mobile_country_code": "404",
            "mobile_network_code": "10",
        },
    }
    with patch("phone_osint.engines.phone.twilio_lookup.http_get_json", return_value=payload):
        res = TwilioLookupEngine().lookup(normalize_phone("+919810123456"))
    assert isinstance(res, EngineResult)
    assert res.carrier == "Bandwidth"
    assert res.mcc == "404"
    assert res.mnc == "10"
    assert res.is_voip is True


def test_abstractapi_parses_real_payload(monkeypatch):
    monkeypatch.setenv("ABSTRACTAPI_API_KEY", "abs-key")
    payload = {
        "valid": True,
        "country": {"code": "ID", "name": "Indonesia"},
        "location": "Indonesia",
        "type": "mobile",
        "carrier": "Indosat",
    }
    with patch("phone_osint.engines.phone.abstractapi.http_get_json", return_value=payload):
        res = AbstractAPIEngine().lookup(normalize_phone("+6285612345678"))
    assert isinstance(res, EngineResult)
    assert res.carrier == "Indosat"
    assert res.line_type == "mobile"


def test_ipqs_parses_real_payload(monkeypatch):
    monkeypatch.setenv("IPQS_API_KEY", "ipqs-key")
    payload = {
        "success": True,
        "valid": True,
        "fraud_score": 88,
        "VOIP": True,
        "spammer": True,
        "recent_abuse": False,
        "prepaid": True,
        "do_not_call": False,
        "active": True,
        "carrier": "TextNow",
        "line_type": "VOIP",
        "country": "US",
        "city": "New York",
        "name": "Example Caller",
    }
    with patch("phone_osint.engines.phone.ipqs.http_get_json", return_value=payload):
        res = IPQualityScoreEngine().lookup(normalize_phone("+12125550100"))
    assert isinstance(res, EngineResult)
    assert res.risk_score == 88
    assert res.is_voip is True
    assert res.is_spam is True
    assert res.caller_name == "Example Caller"


def test_opencnam_parses_real_payload(monkeypatch):
    monkeypatch.setenv("OPENCNAM_ACCOUNT_SID", "sid")
    monkeypatch.setenv("OPENCNAM_AUTH_TOKEN", "tok")
    with patch("phone_osint.engines.phone.opencnam.http_get_json", return_value={"name": "ACME CORP"}):
        res = OpenCNAMEngine().lookup(normalize_phone("+12125550100"))
    assert isinstance(res, EngineResult)
    assert res.caller_name == "ACME CORP"


def test_hlr_lookup_parses_real_payload(monkeypatch):
    monkeypatch.setenv("HLR_API_KEY", "k")
    monkeypatch.setenv("HLR_API_SECRET", "s")
    payload = {
        "is_valid_msisdn": True,
        "connectivity_status": "CONNECTED",
        "original_country_code": "ID",
        "original_country_name": "Indonesia",
        "current_network_name": "Telkomsel",
        "mcc": "510",
        "mnc": "10",
    }
    with patch("phone_osint.engines.phone.hlr_lookup.http_post_json", return_value=payload):
        res = HLRLookupEngine().lookup(normalize_phone("+6281234567890"))
    assert isinstance(res, EngineResult)
    assert res.active is True
    assert res.carrier == "Telkomsel"
    assert res.mcc == "510"


def test_truecaller_and_india_dnd_with_configured_apis(monkeypatch):
    monkeypatch.setenv("TRUECALLER_INSTALLATION_ID", "tc-token")
    tc_payload = {"data": [{"name": "Verified User", "phones": [{"carrier": "Airtel"}], "spamScore": 0}]}
    with patch("phone_osint.engines.phone.truecaller.http_get_json", return_value=tc_payload):
        tc_res = TruecallerEngine().lookup(normalize_phone("+919810123456"))
    assert isinstance(tc_res, EngineResult)
    assert tc_res.caller_name == "Verified User"
    assert tc_res.carrier == "Airtel"

    monkeypatch.setenv("DND_API_URL", "https://example.invalid/dnd")
    with patch("phone_osint.engines.phone.india_dnd.http_get_json", return_value={"is_dnd": True}):
        dnd_res = IndiaDNDEngine().lookup(normalize_phone("+919810123456"))
    assert isinstance(dnd_res, EngineResult)
    assert dnd_res.is_dnd is True


def test_spiderfoot_hx_and_cli_wrappers(monkeypatch, tmp_path):
    monkeypatch.setenv("SPIDERFOOT_URL", "https://sf.example.com")
    monkeypatch.setenv("SPIDERFOOT_API_KEY", "sf-key")
    with patch("phone_osint.engines.phone.spiderfoot_hx.http_post_json", return_value={"id": "scan-42"}):
        sf_res = SpiderFootHXEngine().lookup(normalize_phone("+919810123456"))
    assert isinstance(sf_res, EngineResult)
    assert "scan-42" in sf_res.pivots["spiderfoot_scan"]

    fake_bin = tmp_path / "phoneinfoga"
    fake_bin.write_text("#!/bin/sh\n", encoding="utf-8")
    fake_bin.chmod(0o755)
    monkeypatch.setenv("PHONEINFOGA_BIN", str(fake_bin))
    completed = subprocess.CompletedProcess(
        args=[str(fake_bin)],
        returncode=0,
        stdout="Valid: true\nCountry: ID\nCarrier: Telkomsel\nLocation: Indonesia\n",
        stderr="",
    )
    with patch("phone_osint.engines.phone.phoneinfoga_cli.subprocess.run", return_value=completed):
        pi_res = PhoneInfogaCLIEngine().lookup(normalize_phone("+6281234567890"))
    assert isinstance(pi_res, EngineResult)
    assert pi_res.valid is True
    assert pi_res.carrier == "Telkomsel"

    fake_gi = tmp_path / "ghostintel.py"
    fake_gi.write_text("print('ok')\n", encoding="utf-8")
    monkeypatch.setenv("GHOSTINTEL_PATH", str(fake_gi))
    gi_done = subprocess.CompletedProcess(args=["python3"], returncode=0, stdout="ID carrier ok\n", stderr="")
    with patch("phone_osint.engines.phone.ghostintel_cli.subprocess.run", return_value=gi_done):
        gi_res = GhostIntelCLIEngine().lookup(normalize_phone("+6281234567890"))
    assert isinstance(gi_res, EngineResult)
    assert "ID carrier ok" in gi_res.raw["stdout"]


def test_ai_analyzer_ollama_and_fallback():
    manager = EngineManager()
    report, _ = manager.scan("+6281234567890", offline_only=True)

    # Fallback mode (deterministic)
    det = analyze_report(report, use_ollama=False)
    assert det.mode == "deterministic"
    assert "+6281234567890" in det.summary
    assert det.next_steps

    # Ollama mode
    ollama_resp = {
        "response": json.dumps(
            {
                "summary": "Telkomsel Indonesian mobile number with low initial risk.",
                "next_steps": ["Check Truecaller web pivot."],
                "caveats": ["Prefix allocation only."],
            }
        )
    }
    with patch("phone_osint.plugins.ai.local_analyzer.http_post_json", return_value=ollama_resp):
        ai = analyze_report(report, use_ollama=True)
    assert ai.mode == "ollama"
    assert "Telkomsel" in ai.summary


def test_web_ui_endpoints():
    server = create_server(host="127.0.0.1", port=0, manager=EngineManager())
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=5) as resp:
            assert resp.status == 200
            assert json.loads(resp.read().decode("utf-8")) == {"status": "ok"}

        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5) as resp:
            html = resp.read().decode("utf-8")
            assert "Phone OSINT Workbench" in html

        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/scan",
            data=json.dumps({"number": "081234567890", "region": "ID", "offline": True, "ai": True}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        assert payload["report"]["e164"] == "+6281234567890"
        assert payload["ai"]["mode"] == "deterministic"
        assert "Phone OSINT Report" in payload["markdown"]

        bad_req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/scan",
            data=json.dumps({"number": ";rm -rf /"}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            urllib.request.urlopen(bad_req, timeout=5)
            assert False, "Expected HTTP 400"
        except urllib.error.HTTPError as exc:
            assert exc.code == 400
    finally:
        server.shutdown()
        server.server_close()


def test_cli_scan_with_ai_and_invalid_input(capsys):
    rc = cli_main(["scan", "+6281234567890", "--offline", "--no-cache", "--ai", "--format", "json"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["e164"] == "+6281234567890"
    assert "ai_analysis" in out

    rc_bad = cli_main(["scan", "invalid!!", "--offline", "--no-cache"])
    assert rc_bad == 2
