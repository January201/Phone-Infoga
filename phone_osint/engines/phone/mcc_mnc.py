"""Offline MCC-MNC & carrier prefix identification for Indonesia (+62) and India (+91).

Uses standard public mobile prefix allocations so carrier & MCC-MNC hints work
locally with zero API keys or network calls. Note: because of Mobile Number
Portability (MNP), prefix data reflects original carrier allocation.
"""

from __future__ import annotations

from phone_osint.engines.base import EngineOutput, EngineResult, EngineUnavailable, PhoneEngine
from phone_osint.security.input_validation import NormalizedPhone

# Standard Indonesia (+62) mobile prefix -> (carrier, MCC, MNC)
# Prefixes match national number after stripping '62' (i.e. starting with '8...').
_ID_PREFIXES: dict[str, tuple[str, str, str]] = {
    # Telkomsel (510-10)
    "811": ("Telkomsel (Halo)", "510", "10"),
    "812": ("Telkomsel (Simpati)", "510", "10"),
    "813": ("Telkomsel (Simpati)", "510", "10"),
    "821": ("Telkomsel (Simpati)", "510", "10"),
    "822": ("Telkomsel (Loop)", "510", "10"),
    "823": ("Telkomsel (AS)", "510", "10"),
    "851": ("Telkomsel (by.U / AS)", "510", "10"),
    "852": ("Telkomsel (AS)", "510", "10"),
    "853": ("Telkomsel (AS)", "510", "10"),
    # Indosat Ooredoo Hutchison (510-01)
    "814": ("Indosat Ooredoo Hutchison", "510", "01"),
    "815": ("Indosat Ooredoo Hutchison", "510", "01"),
    "816": ("Indosat Ooredoo Hutchison", "510", "01"),
    "855": ("Indosat Ooredoo Hutchison", "510", "01"),
    "856": ("Indosat Ooredoo Hutchison (IM3)", "510", "01"),
    "857": ("Indosat Ooredoo Hutchison (IM3)", "510", "01"),
    "858": ("Indosat Ooredoo Hutchison (Mentari)", "510", "01"),
    # Tri / 3 (merged into Indosat Ooredoo Hutchison, legacy 510-89)
    "895": ("Tri / IOH", "510", "89"),
    "896": ("Tri / IOH", "510", "89"),
    "897": ("Tri / IOH", "510", "89"),
    "898": ("Tri / IOH", "510", "89"),
    "899": ("Tri / IOH", "510", "89"),
    # XL Axiata (510-11)
    "817": ("XL Axiata", "510", "11"),
    "818": ("XL Axiata", "510", "11"),
    "819": ("XL Axiata", "510", "11"),
    "859": ("XL Axiata", "510", "11"),
    "877": ("XL Axiata", "510", "11"),
    "878": ("XL Axiata", "510", "11"),
    # AXIS (XL Axiata, 510-08)
    "831": ("AXIS (XL Axiata)", "510", "08"),
    "832": ("AXIS (XL Axiata)", "510", "08"),
    "833": ("AXIS (XL Axiata)", "510", "08"),
    "838": ("AXIS (XL Axiata)", "510", "08"),
    # Smartfren (510-09)
    "881": ("Smartfren", "510", "09"),
    "882": ("Smartfren", "510", "09"),
    "883": ("Smartfren", "510", "09"),
    "884": ("Smartfren", "510", "09"),
    "885": ("Smartfren", "510", "09"),
    "886": ("Smartfren", "510", "09"),
    "887": ("Smartfren", "510", "09"),
    "888": ("Smartfren", "510", "09"),
    "889": ("Smartfren", "510", "09"),
}

# Standard India (+91) MCC reference & common original operator prefixes (MNP caveat applies).
_IN_MCC = "404/405"
_IN_SAMPLE_PREFIXES: dict[str, tuple[str, str, str]] = {
    "9810": ("Bharti Airtel (Delhi)", "404", "10"),
    "9811": ("Vodafone Idea (Delhi)", "404", "11"),
    "9820": ("Vodafone Idea (Mumbai)", "404", "20"),
    "9821": ("Vodafone Idea (Mumbai)", "404", "20"),
    "9845": ("Bharti Airtel (Karnataka)", "404", "45"),
    "9840": ("Bharti Airtel (Tamil Nadu)", "404", "40"),
    "9884": ("Vodafone Idea (Tamil Nadu)", "404", "84"),
    "9910": ("Bharti Airtel (Delhi)", "404", "10"),
    "9958": ("Bharti Airtel (Delhi)", "404", "10"),
    "9999": ("Vodafone Idea (Delhi)", "404", "11"),
    "7000": ("Reliance Jio", "405", "854"),
    "7011": ("Reliance Jio", "405", "872"),
    "7977": ("Reliance Jio (Mumbai)", "405", "874"),
    "8826": ("Bharti Airtel (Delhi)", "404", "10"),
    "9444": ("BSNL (Tamil Nadu)", "404", "64"),
    "9448": ("BSNL (Karnataka)", "404", "71"),
}


class MCCMNCLookupEngine(PhoneEngine):
    name = "mcc_mnc"
    regions = ("ID", "IN")
    requires_network = False
    requests_per_minute = 0  # Offline local lookup

    def is_available(self) -> tuple[bool, str | None]:
        return True, None

    def lookup(self, phone: NormalizedPhone) -> EngineOutput:
        nat = phone.national_number
        if phone.country_iso == "ID":
            prefix3 = nat[:3]
            if prefix3 in _ID_PREFIXES:
                carrier, mcc, mnc = _ID_PREFIXES[prefix3]
                return EngineResult(
                    engine=self.name,
                    category=self.category,
                    e164=phone.e164,
                    country_iso="ID",
                    country_name="Indonesia",
                    carrier=carrier,
                    line_type="mobile",
                    mcc=mcc,
                    mnc=mnc,
                    notes=[f"Offline prefix match ({prefix3}); subject to MNP."],
                )
            return EngineResult(
                engine=self.name,
                category=self.category,
                e164=phone.e164,
                country_iso="ID",
                country_name="Indonesia",
                mcc="510",
                notes=[f"Indonesia MCC 510; prefix {prefix3} not in local mobile table."],
            )

        if phone.country_iso == "IN":
            prefix4 = nat[:4]
            if prefix4 in _IN_SAMPLE_PREFIXES:
                carrier, mcc, mnc = _IN_SAMPLE_PREFIXES[prefix4]
                return EngineResult(
                    engine=self.name,
                    category=self.category,
                    e164=phone.e164,
                    country_iso="IN",
                    country_name="India",
                    carrier=carrier,
                    line_type="mobile",
                    mcc=mcc,
                    mnc=mnc,
                    notes=[
                        f"Offline prefix match ({prefix4}); India uses MNP heavily — confirm via HLR/Twilio."
                    ],
                )
            return EngineResult(
                engine=self.name,
                category=self.category,
                e164=phone.e164,
                country_iso="IN",
                country_name="India",
                mcc=_IN_MCC,
                notes=[
                    f"India MCC {_IN_MCC}; prefix {prefix4} not in local sample table."
                ],
            )

        return EngineUnavailable(
            engine=self.name,
            category=self.category,
            reason=f"Offline MCC-MNC table currently covers ID (+62) and IN (+91), not {phone.country_iso or 'unknown'}.",
        )
