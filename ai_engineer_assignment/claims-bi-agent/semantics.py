"""Semantic registry: the only vocabulary the planner may use. Business rules live here, in code."""

SUBJECTS = {
    "claim": "claims (one row per claim, latest version): counts, amounts, averages, visits, rankings, breakdowns",
    "provider": "the provider master list: how many providers, by type / country / region",
    "doctor": "the doctor master list: how many doctors, by specialty",
    "drug": "the drug master list: how many drugs, by drug type",
    "drug_usage": "drugs prescribed on claims: quantity and cost by drug / drug type / month",
}

METRICS = {
    "claim": {
        "claim_count": "number of claims", "visit_count": "number of visits (one visit per claim)",
        "amount_sgd_sum": "total claim amount in SGD", "amount_sgd_avg": "average claim amount in SGD",
        "amount_sgd_max": "largest claim amount in SGD", "amount_sgd_min": "smallest claim amount in SGD",
        "grand_total_sgd_sum": "total including extra charges (grand total) in SGD",
        "provider_count": "number of distinct providers that have claims",
    },
    "provider": {"provider_count": "number of providers"},
    "doctor": {"doctor_count": "number of doctors"},
    "drug": {"drug_count": "number of drugs"},
    "drug_usage": {"drug_qty_sum": "total quantity prescribed", "drug_cost_sgd_sum": "total drug cost in SGD",
                   "drug_line_count": "number of prescription lines"},
}

DIMENSIONS = {
    "claim": {
        "month": "calendar month of the time axis", "quarter": "calendar quarter of the time axis",
        "year": "calendar year of the time axis", "country": "provider country", "region": "provider region",
        "provider_type": "provider type (GP, Specialist, Dental, Hospital)", "provider": "individual provider",
        "specialty": "doctor specialty", "diagnosis": "diagnosis (ICD code + description)",
        "visit_type": "visit type (Sickness, Injury, Not Applicable)", "currency": "currency of the visit",
        "status": "claim status",
    },
    "provider": {"provider_type": "type", "country": "country", "region": "region"},
    "doctor": {"specialty": "specialty"},
    "drug": {"drug_type": "Generic / Proprietary / Unknown"},
    "drug_usage": {"drug": "individual drug", "drug_type": "drug type", "month": "calendar month of visit",
                   "quarter": "calendar quarter of visit", "year": "calendar year of visit"},
}

FILTER_FIELDS = {
    "claim": {"status": "approved/rejected/voided/pending", "country": "provider country", "region": "provider region",
              "provider_type": "provider type", "provider": "provider name contains", "specialty": "doctor specialty",
              "diagnosis": "diagnosis name or ICD code contains", "visit_type": "visit type", "currency": "SGD/MYR/IDR"},
    "provider": {"provider_type": "type", "country": "country", "region": "region"},
    "doctor": {"specialty": "specialty"},
    "drug": {"drug_type": "drug type"},
    "drug_usage": {"drug_type": "drug type", "drug": "drug name contains"},
}

STATUSES = ["approved", "rejected", "voided", "pending"]
TIME_AXES = ["approved", "rejected", "visit", "auto"]
RANGE_KINDS = ["none", "last_month", "this_month", "last_quarter", "this_quarter", "last_n_months", "last_n_days",
               "this_year", "last_year", "ytd", "month", "quarter", "year", "between"]
INTENTS = ["scalar", "breakdown", "ranking", "trend", "comparison", "detail"]

ISO_COUNTRIES = {
    "singapore": "SG", "malaysia": "MY", "indonesia": "ID", "vietnam": "VN", "viet nam": "VN", "thailand": "TH",
    "philippines": "PH", "china": "CN", "india": "IN", "japan": "JP", "hong kong": "HK", "australia": "AU",
    "united states": "US", "usa": "US", "united kingdom": "GB", "uk": "GB", "cambodia": "KH", "myanmar": "MM",
    "laos": "LA", "brunei": "BN", "taiwan": "TW", "korea": "KR", "south korea": "KR",
}
VALUE_ALIASES = {  # synonyms -> label; only applied when the label exists in the database
    "gp": "GP", "general practitioner": "GP", "general practice": "General Practice", "clinic": "GP",
    "dentist": "Dental", "dental": "Dental", "specialist": "Specialist", "hospital": "Hospital",
    "ortho": "Orthopaedics", "orthopedics": "Orthopaedics", "orthopaedic": "Orthopaedics",
    "derm": "Dermatology", "skin": "Dermatology", "heart": "Cardiology",
    "sickness": "Sickness", "injury": "Injury", "accident": "Injury",
    "generic": "Generic", "proprietary": "Proprietary", "branded": "Proprietary",
}
