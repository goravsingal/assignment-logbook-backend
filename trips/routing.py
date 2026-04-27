import requests
from django.conf import settings

ORS_BASE = "https://api.openrouteservice.org"


def geocode(place_name):
    """Convert a city/address string to (lat, lon) using ORS geocoding."""
    url = f"{ORS_BASE}/geocode/search"
    params = {
        "api_key": settings.ORS_API_KEY,
        "text": place_name,
        "size": 1,
    }
    resp = requests.get(url, params=params)
    resp.raise_for_status()
    data = resp.json()
    coords = data["features"][0]["geometry"]["coordinates"]  # [lon, lat]
    return coords[1], coords[0]  # return (lat, lon)


def autocomplete(query):
    """Return location suggestions for a partial query string."""
    url = f"{ORS_BASE}/geocode/autocomplete"
    params = {
        "api_key": settings.ORS_API_KEY,
        "text": query,
        "size": 5,
        "layers": "locality,county,region",
        "boundary.country": "US",
    }
    resp = requests.get(url, params=params)
    resp.raise_for_status()
    data = resp.json()
    results = []
    for feature in data.get("features", []):
        props = feature.get("properties", {})
        results.append({
            "label": props.get("label", ""),
            "lat": feature["geometry"]["coordinates"][1],
            "lon": feature["geometry"]["coordinates"][0],
        })
    return results


def get_route(origin, destination):
    """
    Get driving route between two (lat, lon) tuples.
    Returns dict with distance_miles, duration_hours, and polyline (list of [lat, lon]).
    """
    url = f"{ORS_BASE}/v2/directions/driving-hgv"
    headers = {
        "Authorization": settings.ORS_API_KEY,
        "Content-Type": "application/json",
    }
    body = {
        "coordinates": [
            [origin[1], origin[0]],      # ORS wants [lon, lat]
            [destination[1], destination[0]],
        ],
    }
    resp = requests.post(url, json=body, headers=headers)
    resp.raise_for_status()
    data = resp.json()

    route = data["routes"][0]
    distance_miles = route["summary"]["distance"] / 1609.34
    duration_hours = route["summary"]["duration"] / 3600

    # Decode geometry - ORS returns encoded polyline by default
    # We need to decode it
    geometry = route["geometry"]
    polyline = decode_polyline(geometry)  # returns list of [lat, lon]

    return {
        "distance_miles": round(distance_miles, 1),
        "duration_hours": round(duration_hours, 2),
        "polyline": polyline,
    }


def decode_polyline(encoded):
    """Decode a polyline encoded string into a list of [lat, lon] pairs."""
    decoded = []
    index = 0
    lat = 0
    lon = 0
    while index < len(encoded):
        # Decode latitude
        shift = 0
        result = 0
        while True:
            b = ord(encoded[index]) - 63
            index += 1
            result |= (b & 0x1F) << shift
            shift += 5
            if b < 0x20:
                break
        dlat = ~(result >> 1) if result & 1 else result >> 1
        lat += dlat

        # Decode longitude
        shift = 0
        result = 0
        while True:
            b = ord(encoded[index]) - 63
            index += 1
            result |= (b & 0x1F) << shift
            shift += 5
            if b < 0x20:
                break
        dlon = ~(result >> 1) if result & 1 else result >> 1
        lon += dlon

        decoded.append([lat / 1e5, lon / 1e5])
    return decoded
