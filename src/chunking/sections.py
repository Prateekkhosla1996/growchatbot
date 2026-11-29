"""Section map for Phase 2: which facts belong together in one chunk.

`sid_url` and any other outbound link are intentionally absent so the LLM never
sees a URL other than the one the app attaches as the citation.
"""

# section -> (heading, [(fact_key, label), ...])
SCHEME_SECTIONS = {
    "expense_exit_load": (
        "Expense ratio and exit load",
        [("expense_ratio", "Expense ratio (TER)"), ("exit_load", "Exit load"),
         ("stamp_duty", "Stamp duty")],
    ),
    "min_investment": (
        "Minimum investment",
        [("min_sip", "Minimum SIP amount"), ("min_lumpsum", "Minimum lumpsum investment")],
    ),
    "riskometer_benchmark": (
        "Riskometer and benchmark",
        [("riskometer", "Riskometer (risk level)"), ("benchmark", "Benchmark index"),
         ("category", "Category")],
    ),
    "fund_details": (
        "Fund details",
        [("fund_manager", "Fund manager"), ("launch_date", "Launch date"),
         ("aum", "Fund size (AUM)"), ("plan", "Plan")],
    ),
    "tax_lock_in": (
        "Lock-in and tax",
        [("lock_in", "Lock-in period"), ("tax_impact", "Tax on redemption (category rule)")],
    ),
}

AMC_SECTIONS = {
    "amc_overview": (
        "AMC overview",
        [("fund_house", "Fund house"), ("incorporation_date", "AMC incorporation date"),
         ("sponsor", "Sponsors"), ("trustee", "Trustee company"), ("md", "Managing director"),
         ("ceo", "CEO"), ("cio", "CIO"), ("compliance_officer", "Compliance officer"),
         ("total_aum", "Total AUM of the AMC"), ("address", "Registered address")],
    ),
}

# Narrative text lines (from doc["text"]) start with one of these markers for scheme
# pages; for the AMC page every line not starting with the AMC fact prefix is narrative.
SCHEME_NARRATIVE_PREFIXES = ("About the scheme:", "About the category:")
AMC_FACT_PREFIX = "HDFC Mutual Fund - "

MAX_TOKENS = 500
OVERLAP_TOKENS = 50
