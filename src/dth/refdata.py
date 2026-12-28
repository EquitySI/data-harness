"""Small reference mappings shared by migration and the Yahoo source."""

from __future__ import annotations

# Yahoo ticker suffix -> listing market (lowercase ISO-3166 alpha-2). No suffix = US listing (incl. ADRs).
SUFFIX_MARKET = {
    "T": "jp", "KS": "kr", "KQ": "kr", "HK": "hk", "SS": "cn", "SZ": "cn", "DE": "de", "F": "de", "PA": "fr",
    "L": "gb", "AS": "nl", "BR": "be", "MI": "it", "MC": "es", "SW": "ch", "ST": "se", "CO": "dk", "HE": "fi",
    "OL": "no", "LS": "pt", "VI": "at", "IR": "ie", "WA": "pl", "TW": "tw", "TWO": "tw", "NS": "in", "BO": "in",
    "AX": "au", "NZ": "nz", "TO": "ca", "V": "ca", "SA": "br", "MX": "mx", "SI": "sg", "BK": "th", "JK": "id",
    "KL": "my", "TA": "il", "JO": "za", "IS": "tr", "SR": "sa", "CA": "eg", "VN": "vn",
    "CN": "ca", "AT": "gr", "BD": "hu", "PR": "cz", "BA": "ar", "SN": "cl", "CL": "co",
}

COUNTRY_ISO = {
    "US": "us", "United States": "us", "USA": "us", "China": "cn", "Hong Kong": "hk", "Japan": "jp", "South Korea": "kr",
    "Korea": "kr", "Taiwan": "tw", "India": "in", "Singapore": "sg", "Australia": "au", "Germany": "de", "France": "fr",
    "United Kingdom": "gb", "UK": "gb", "Netherlands": "nl", "Spain": "es", "Italy": "it", "Switzerland": "ch",
    "Sweden": "se", "Denmark": "dk", "Finland": "fi", "Norway": "no", "Belgium": "be", "Ireland": "ie", "Austria": "at",
    "Portugal": "pt", "Poland": "pl", "Canada": "ca", "Brazil": "br", "Mexico": "mx", "Indonesia": "id",
    "Thailand": "th", "Malaysia": "my", "Vietnam": "vn", "Viet Nam": "vn", "Israel": "il", "South Africa": "za",
    "Turkey": "tr", "Saudi Arabia": "sa", "New Zealand": "nz", "Argentina": "ar", "Chile": "cl", "Colombia": "co",
    "Philippines": "ph", "Egypt": "eg", "EU": "eu", "Euro Area": "eu", "Eurozone": "eu", "Europe": "eu",
    "Luxembourg": "lu", "Czech Republic": "cz", "Hungary": "hu", "Russia": "ru", "United Arab Emirates": "ae",
}

# Yahoo/Morningstar sector names -> GICS-style names (so `sector` means the same thing for every non-vn market).
YAHOO_SECTOR_TO_GICS = {
    "Technology": "Information Technology",
    "Financial Services": "Financials",
    "Healthcare": "Health Care",
    "Consumer Cyclical": "Consumer Discretionary",
    "Consumer Defensive": "Consumer Staples",
    "Basic Materials": "Materials",
    "Communication Services": "Communication Services",
    "Industrials": "Industrials",
    "Energy": "Energy",
    "Utilities": "Utilities",
    "Real Estate": "Real Estate",
}
GICS_SECTORS = set(YAHOO_SECTOR_TO_GICS.values())
GICS_ALIASES = {"Healthcare": "Health Care", "Information technology": "Information Technology"}

EXCHANGE_MARKET = {"HOSE": "vn", "HNX": "vn", "UPCOM": "vn", "TWSE": "tw", "NYSE Arca": "us", "NYSE": "us", "NASDAQ": "us"}


def yahoo_market(symbol: str) -> str:
    """Listing market of a Yahoo ticker from its suffix (AAPL -> us, 7203.T -> jp, SAP.DE -> de)."""
    if symbol.startswith("^"):
        return "us"
    if "=" in symbol:
        return "global"
    if "." in symbol:
        suf = symbol.rsplit(".", 1)[1]
        if suf in SUFFIX_MARKET:
            return SUFFIX_MARKET[suf]
    return "us"


def iso(country: str | None, default: str | None = None) -> str | None:
    if country is None:
        return default
    return COUNTRY_ISO.get(country, COUNTRY_ISO.get(country.strip(), default))


def norm_sector(s: str | None) -> str | None:
    if not s:
        return None
    s = GICS_ALIASES.get(s, s)
    return YAHOO_SECTOR_TO_GICS.get(s, s)
