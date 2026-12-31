from phone_osint.core.engine_manager import EngineManager, default_engines
from phone_osint.engines.base import EngineResult, EngineUnavailable
from phone_osint.engines.phone.hyanc_pivots import HyancPivotsEngine
from phone_osint.engines.phone.india_dnd import IndiaDNDEngine
from phone_osint.engines.phone.mcc_mnc import MCCMNCLookupEngine
from phone_osint.engines.phone.numverify import NumVerifyEngine
from phone_osint.engines.phone.truecaller import TruecallerEngine
from phone_osint.security.input_validation import normalize_phone


def test_all_requested_engines_registered():
    names = {e.name for e in default_engines()}
    expected = {
        "phoneinfoga",
        "mcc_mnc",
        "hyanc_osint",
        "ghostintel",
        "truecaller",
        "india_dnd",
        "numverify",
        "twilio_lookup",
        "abstractapi",
        "ipqs",
        "opencnam",
        "hlr_lookup",
        "spiderfoot_hx",
    }
    assert expected.issubset(names)


def test_mcc_mnc_offline_indonesia_and_india():
    eng = MCCMNCLookupEngine()
    res_id = eng.lookup(normalize_phone("+6281234567890"))
    assert isinstance(res_id, EngineResult)
    assert res_id.mcc == "510"
    assert res_id.mnc == "10"
    assert "Telkomsel" in (res_id.carrier or "")

    res_in = eng.lookup(normalize_phone("+919810123456"))
    assert isinstance(res_in, EngineResult)
    assert res_in.mcc == "404"
    assert "Airtel" in (res_in.carrier or "")


def test_hyanc_pivots_indonesia():
    res = HyancPivotsEngine().lookup(normalize_phone("+6281234567890"))
    assert isinstance(res, EngineResult)
    assert res.pivots["whatsapp"] == "https://wa.me/6281234567890"
    assert "truecaller.com/search/id/" in res.pivots["truecaller_web"]


def test_india_dnd_and_truecaller_pivots_without_keys(monkeypatch):
    monkeypatch.delenv("DND_API_URL", raising=False)
    monkeypatch.delenv("TRUECALLER_INSTALLATION_ID", raising=False)

    dnd = IndiaDNDEngine().lookup(normalize_phone("+919810123456"))
    assert isinstance(dnd, EngineResult)
    assert "trai_ncpr_portal" in dnd.pivots
    assert dnd.is_dnd is None  # zero fake data

    tc = TruecallerEngine().lookup(normalize_phone("+919810123456"))
    assert isinstance(tc, EngineResult)
    assert "truecaller_web" in tc.pivots
    assert tc.caller_name is None  # zero fake data


def test_missing_api_key_returns_unavailable(monkeypatch):
    monkeypatch.delenv("NUMVERIFY_API_KEY", raising=False)
    out = NumVerifyEngine().lookup(normalize_phone("+6281234567890"))
    assert isinstance(out, EngineUnavailable)


def test_engine_manager_offline_scan():
    manager = EngineManager()
    report, _ = manager.scan("081234567890", default_region="ID", offline_only=True)
    assert report.e164 == "+6281234567890"
    assert "mcc_mnc" in report.engines_succeeded
    assert "hyanc_osint" in report.engines_succeeded
    assert "whatsapp" in report.pivots
