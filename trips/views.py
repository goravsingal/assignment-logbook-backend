from concurrent.futures import ThreadPoolExecutor
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status
from .routing import geocode, get_route, autocomplete
from .hos_calculator import calculate_hos
from .log_builder import build_daily_logs


@api_view(["GET"])
def location_autocomplete(request):
    """Return location suggestions for typeahead."""
    query = request.query_params.get("q", "").strip()
    if len(query) < 2:
        return Response([])
    try:
        results = autocomplete(query)
        return Response(results)
    except Exception:
        return Response([])


@api_view(["POST"])
def plan_trip(request):
    """Plan a trip and return route, stops, and daily log sheets."""
    data = request.data

    required_fields = ["current_location", "pickup_location", "dropoff_location", "current_cycle_used"]
    for field in required_fields:
        if field not in data:
            return Response(
                {"error": f"Missing required field: {field}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

    current_location = data["current_location"]
    pickup_location = data["pickup_location"]
    dropoff_location = data["dropoff_location"]

    try:
        current_cycle_used = float(data["current_cycle_used"])
    except (ValueError, TypeError):
        return Response(
            {"error": "current_cycle_used must be a number"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if not (0 <= current_cycle_used <= 70):
        return Response(
            {"error": "current_cycle_used must be between 0 and 70"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        # Geocode all 3 locations in parallel
        with ThreadPoolExecutor(max_workers=3) as pool:
            f_current = pool.submit(geocode, current_location)
            f_pickup = pool.submit(geocode, pickup_location)
            f_dropoff = pool.submit(geocode, dropoff_location)

        current_coords = f_current.result()
        pickup_coords = f_pickup.result()
        dropoff_coords = f_dropoff.result()

        # Get both route legs in parallel
        with ThreadPoolExecutor(max_workers=2) as pool:
            f_leg1 = pool.submit(get_route, current_coords, pickup_coords)
            f_leg2 = pool.submit(get_route, pickup_coords, dropoff_coords)

        leg1 = f_leg1.result()
        leg2 = f_leg2.result()

        combined_polyline = leg1["polyline"] + leg2["polyline"]

        timeline = calculate_hos(
            leg1_miles=leg1["distance_miles"],
            leg1_hours=leg1["duration_hours"],
            leg2_miles=leg2["distance_miles"],
            leg2_hours=leg2["duration_hours"],
            current_cycle_used=current_cycle_used,
            pickup_location=pickup_location,
            dropoff_location=dropoff_location,
            current_location=current_location,
        )

        logs = build_daily_logs(timeline)

        stops = [
            {"type": "current", "label": current_location, "lat": current_coords[0], "lon": current_coords[1]},
            {"type": "pickup", "label": pickup_location, "lat": pickup_coords[0], "lon": pickup_coords[1]},
            {"type": "dropoff", "label": dropoff_location, "lat": dropoff_coords[0], "lon": dropoff_coords[1]},
        ]

        total_miles = leg1["distance_miles"] + leg2["distance_miles"]
        for event in timeline:
            if event["label"] in ("Fuel Stop", "Rest (10hr)", "34hr Restart") and event["miles_covered"] > 0:
                fraction = event["miles_covered"] / total_miles if total_miles > 0 else 0
                idx = min(int(fraction * len(combined_polyline)), len(combined_polyline) - 1)
                stop_type = "fuel" if event["label"] == "Fuel Stop" else "rest"
                stops.append({
                    "type": stop_type,
                    "label": event["label"],
                    "lat": combined_polyline[idx][0],
                    "lon": combined_polyline[idx][1],
                })

        response_data = {
            "route": {
                "polyline": combined_polyline,
                "stops": stops,
                "total_miles": round(total_miles, 1),
                "total_hours": round(leg1["duration_hours"] + leg2["duration_hours"], 2),
            },
            "logs": logs,
        }

        return Response(response_data)

    except Exception as e:
        return Response(
            {"error": f"Failed to plan trip: {str(e)}"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
