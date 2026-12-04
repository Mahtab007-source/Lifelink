from geopy.geocoders import Nominatim
from math import radians, cos, sin, asin, sqrt
import os

geolocator = Nominatim(user_agent="blood_donation_app")


def geocode_address(address: str):
    """Return (lat, lon) for an address using Nominatim. Returns (None, None) on failure."""
    if not address:
        return None, None
    try:
        # Allow overriding to avoid rate limits in tests
        provider = os.getenv("GEO_PROVIDER", "nominatim")
        if provider == "nominatim":
            loc = geolocator.geocode(address, timeout=10)
            if loc:
                return float(loc.latitude), float(loc.longitude)
    except Exception:
        pass
    return None, None


def haversine(lat1, lon1, lat2, lon2):
    """Return distance in kilometers between two lat/lon pairs."""
    # convert decimal degrees to radians
    if None in (lat1, lon1, lat2, lon2):
        return None
    lon1, lat1, lon2, lat2 = map(radians, [lon1, lat1, lon2, lat2])
    # haversine formula
    dlon = lon2 - lon1
    dlat = lat2 - lat1
    a = sin(dlat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
    c = 2 * asin(sqrt(a))
    r = 6371  # Radius of earth in kilometers
    return c * r
