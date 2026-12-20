"""Turn a map point into a place name a buyer can read ("Village, Taluka, District").

Uses OpenStreetMap Nominatim: free, no account, no key. Public-server policy: at most one request
a second and an identifying User-Agent, so callers that loop must sleep (`name_listing_locations`
does). The point is sent to nominatim.openstreetmap.org. Any failure returns "" and the listing
simply shows no name; a naming problem must never block a listing.
"""

import json
import logging
import urllib.parse
import urllib.request

log = logging.getLogger(__name__)
ENDPOINT = "https://nominatim.openstreetmap.org/reverse"
_VILLAGE = ("village", "hamlet", "town", "city", "suburb", "neighbourhood", "locality")
_TALUKA = ("county", "municipality", "subdistrict")
_DISTRICT = ("state_district", "district")


def short_name(address: dict) -> str:
    """Pick the village, taluka and district out of a Nominatim address, skipping repeats."""
    parts: list[str] = []
    for keys in (_VILLAGE, _TALUKA, _DISTRICT):
        value = next((address[k] for k in keys if address.get(k)), "")
        if value and value not in parts:
            parts.append(value)
    return ", ".join(parts)[:160]


def reverse_name(lat: float, lng: float, timeout: float = 8.0) -> str:
    params = urllib.parse.urlencode(
        {"lat": f"{lat:.6f}", "lon": f"{lng:.6f}", "format": "jsonv2", "zoom": 14,
         "addressdetails": 1, "accept-language": "en"}
    )  # fmt: skip
    req = urllib.request.Request(  # noqa: S310 - fixed https endpoint
        f"{ENDPOINT}?{params}", headers={"User-Agent": "agroverse-placename/1.0"}
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:  # noqa: S310
            data = json.load(res)
    except Exception:  # noqa: BLE001 - network, JSON, anything: no name is acceptable
        log.warning("reverse geocode failed", exc_info=True)
        return ""
    address = data.get("address") if isinstance(data, dict) else None
    return short_name(address) if isinstance(address, dict) else ""
