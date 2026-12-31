# Phone-Infoga & Unified Phone OSINT Platform

MIT-licensed installer for [PhoneInfoga](https://github.com/sundowndev/phoneinfoga) **plus** a lightweight, zero-dependency Python automation platform (`phone_osint`) that merges Indonesia, India, and global phone OSINT tools into a single CLI, local AI analyst, and dark-theme Web UI.

> **Real Data Only — Zero Mock Data:** Every configured engine executes real lookups (local binary, REST API, offline prefix database, or direct pivot link). Unconfigured engines cleanly report `EngineUnavailable` with setup hints.

---

## Quick Start (Linux / macOS)

### 1. Install the upstream `phoneinfoga` binary (optional, recommended)
```bash
bash phoneinfoga.sh
```

### 2. Run the unified Phone OSINT CLI (Python 3.10+ stdlib, zero pip install needed)
```bash
# Check which of the 13 engines are ready
python3 -m phone_osint.interfaces.cli.main engines

# Scan an Indonesian or Indian number with AI briefing
python3 -m phone_osint.interfaces.cli.main scan 081234567890 --region ID --ai
python3 -m phone_osint.interfaces.cli.main scan +919810123456 --format json --ai

# Batch scan a file of numbers into CSV
python3 -m phone_osint.interfaces.cli.main batch numbers.txt --region ID --format csv

# Launch the dark-theme local Web UI on http://127.0.0.1:8770
python3 -m phone_osint.interfaces.cli.main web
```

Or install editable (`pip install -e .`) to get the `phone-osint` command directly:
```bash
phone-osint engines
phone-osint scan +6281234567890 --ai
phone-osint web
```

---

## Integrated Tools & Normal Outputs

| Engine | Region | Mode | Normal Output Fields |
|---|---|---|---|
| `phoneinfoga` | Global | Local CLI | Valid, country code, local/international format, carrier, footprint scanners |
| `mcc_mnc` | `ID`, `IN` | Offline DB | Country, original carrier allocation, `MCC`, `MNC`, mobile line type |
| `hyanc_osint` | `ID`, Global | Offline Pivots | Direct WhatsApp (`wa.me`), SMS URI, Truecaller web search, Google dork links |
| `ghostintel` | `ID`, Global | Local CLI | Raw stdout from local `GhostIntel` Python recon |
| `truecaller` | `IN`, `ID`, Global | Token API / Pivot | Caller name, carrier, spam score / spam type (or direct web search link) |
| `india_dnd` | `IN` | Optional API / Pivot | TRAI DND/NCPR registration boolean (`is_dnd`) or official TRAI NCPR link |
| `numverify` | Global | REST API (250/mo free) | `valid`, `country_code`, `country_name`, `location`, `carrier`, `line_type` |
| `twilio_lookup` | Global | REST API (free trial) | `valid`, `country_code`, `carrier_name`, `line_type`, `mcc`, `mnc`, VoIP detection |
| `abstractapi` | Global | REST API | `valid`, `country`, `location`, `carrier`, `type` |
| `ipqs` | Global | REST API (free tier) | `valid`, `fraud_score` (0–100), `VOIP`, `spammer`, `recent_abuse`, `prepaid`, `do_not_call`, `active`, `name` |
| `opencnam` | `US`, `CA`, Global | REST API (free tier) | Registered Caller ID (`name`) |
| `hlr_lookup` | Global | REST API (SS7/HLR) | `is_valid_msisdn`, live `connectivity_status` (`CONNECTED`/`ABSENT_SUBSCRIBER`), `current_network_name` (MNP-aware), `mcc`, `mnc` |
| `spiderfoot_hx` | Global | REST API | Queued SpiderFoot HX scan ID + scan link |

---

## Configuration

Copy `.env.example` to `.env` and fill in only the keys you have registered for:

```bash
cp .env.example .env
```

All sensitive lookups stay local:
- **SQLite TTL Cache:** `.phone_osint_cache.sqlite3` prevents burning free-tier API quotas on repeat scans.
- **Provenance Audit Log:** `.phone_osint_audit.jsonl` records which engine produced which field, with target phone numbers SHA-256 hashed by default.
- **Local AI Analyst:** Uses local [Ollama](https://ollama.com) (`PHONE_OSINT_AI_MODEL=hermes3`) when running, and cleanly falls back to deterministic rule-based synthesis if offline.

---

## Testing

```bash
pytest -v tests/unit
```

---

## Installer Script (`phoneinfoga.sh`)

Original installer features remain intact:
- Cross-platform release downloader (Linux/macOS/Termux)
- Terminal color UX (`PHONEINFOGA_COLOR`)
- Local Ollama AI troubleshooting assistant (`bash phoneinfoga.sh ai` / `ai gui`)

---

## License & Ethical Use

Licensed under the [MIT License](LICENSE). Intended strictly for authorized OSINT, fraud prevention, defensive security research, and educational use.
