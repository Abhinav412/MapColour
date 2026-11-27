"""Stable identifiers and aliases for the countries represented on the map."""

import json
import re
from functools import lru_cache
from pathlib import Path

from unidecode import unidecode


# Names in existing CSV files, database rows, and the region list.
ALIASES = {
    "Bahamas": "BHS",
    "Czech Republic": "CZE",
    "Macedonia": "MKD",
    "Eswatini": "SWZ",
    "Swaziland": "SWZ",
    "Guinea Bissau": "GNB",
    "Timor-Leste": "TLS",
    "Tanzania": "TZA",
    "Republic of Tanzania": "TZA",
    "Micronesia": "FSM",
    "Trinidad & Tobago": "TTO",
    "Domanican Republic": "DOM",
    "San Mariono": "SMR",
    "Hong Kong S.A.R": "HKG",
    "Sao Tome and Principe": "STP",
}

DISPLAY_NAMES = {"STP": "São Tomé and Príncipe"}

# These features have -99 instead of an ISO code in the source file.
CODE_OVERRIDES = {
    "France": "FRA", "Norway": "NOR", "Kosovo": "XKX",
    "Dhekelia Sovereign Base Area": "X-DHEKELIA",
    "Somaliland": "X-SOMALILAND",
    "US Naval Base Guantanamo Bay": "X-GUANTANAMO-BAY",
    "Brazilian Island": "X-BRAZILIAN-ISLAND",
    "Northern Cyprus": "X-NORTHERN-CYPRUS",
    "Cyprus No Mans Area": "X-CYPRUS-BUFFER-ZONE",
    "Siachen Glacier": "X-SIACHEN-GLACIER",
    "Baykonur Cosmodrome": "X-BAYKONUR",
    "Akrotiri Sovereign Base Area": "X-AKROTIRI",
    "Southern Patagonian Ice Field": "X-SOUTHERN-PATAGONIAN-ICE-FIELD",
    "Bir Tawil": "X-BIR-TAWIL",
    "Indian Ocean Territories": "X-INDIAN-OCEAN-TERRITORIES",
    "Coral Sea Islands": "X-CORAL-SEA-ISLANDS",
    "Spratly Islands": "X-SPRATLY-ISLANDS",
    "Clipperton Island": "X-CLIPPERTON-ISLAND",
    "Ashmore and Cartier Islands": "X-ASHMORE-AND-CARTIER-ISLANDS",
    "Bajo Nuevo Bank (Petrel Is.)": "X-BAJO-NUEVO-BANK",
    "Serranilla Bank": "X-SERRANILLA-BANK",
    "Scarborough Reef": "X-SCARBOROUGH-REEF",
}


def normalize_name(name):
    """Normalize spelling for matching, without changing displayed names."""
    return re.sub(r"[^a-z0-9]+", " ", unidecode(str(name)).casefold()).strip()


@lru_cache(maxsize=1)
def get_catalog():
    path = Path(__file__).with_name("world_countries_simplified.json")
    if not path.exists():
        path = Path(__file__).with_name("world_countries.json")
    with path.open(encoding="utf-8") as source:
        features = json.load(source)["features"]
    by_id, by_name = {}, {}
    for feature in features:
        props = feature["properties"]
        name = props["name"]
        code = CODE_OVERRIDES.get(name, props.get("ISO3166-1-Alpha-3"))
        if not code or code == "-99":
            raise ValueError(f"Country has no stable identifier: {name}")
        if code in by_id:
            raise ValueError(f"Duplicate country identifier: {code}")
        key = normalize_name(name)
        if key in by_name:
            raise ValueError(f"Ambiguous map country name: {name}")
        by_id[code] = {"name": name}
        by_name[key] = code
    for name, code in ALIASES.items():
        key = normalize_name(name)
        if code not in by_id or (key in by_name and by_name[key] != code):
            raise ValueError(f"Invalid or ambiguous country alias: {name}")
        by_name[key] = code
    return by_id, by_name


def resolve_country(name):
    by_id, by_name = get_catalog()
    if name in by_id:
        return name
    return by_name.get(normalize_name(name))


def country_name(country_id):
    return DISPLAY_NAMES.get(country_id, get_catalog()[0].get(country_id, {}).get("name", country_id))
