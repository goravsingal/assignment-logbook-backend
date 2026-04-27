from datetime import datetime, timedelta


def build_daily_logs(timeline, start_date=None):
    """
    Convert a flat timeline of events into per-day log entries.

    Each day runs midnight to midnight.
    Time is tracked as hours offset from midnight (0.0 - 24.0).

    start_date: datetime object for trip start. Defaults to today.
    """
    if start_date is None:
        start_date = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)

    # First pass: assign absolute start times to each event
    # Assume trip starts at 6:00 AM on day 1 (reasonable start time)
    current_time = 6.0  # hours from midnight of day 1
    current_day = 0

    absolute_events = []
    for event in timeline:
        duration = event["duration_hours"]
        if duration == 0:
            continue

        abs_start = current_day * 24 + current_time
        abs_end = abs_start + duration

        absolute_events.append({
            "type": event["type"],
            "label": event["label"],
            "location": event.get("location"),
            "miles": event.get("miles_covered", 0),
            "abs_start": abs_start,
            "abs_end": abs_end,
        })

        current_time += duration
        while current_time >= 24.0:
            current_time -= 24.0
            current_day += 1

    if not absolute_events:
        return []

    # Determine total days
    max_abs_time = max(e["abs_end"] for e in absolute_events)
    total_days = int(max_abs_time // 24) + 1

    # Build per-day logs
    logs = []
    for day in range(total_days):
        day_start = day * 24.0
        day_end = day_start + 24.0
        day_date = start_date + timedelta(days=day)

        day_events = []
        day_remarks = []
        day_miles_start = None
        day_miles_end = 0

        for event in absolute_events:
            # Check if event overlaps this day
            ev_start = event["abs_start"]
            ev_end = event["abs_end"]

            if ev_end <= day_start or ev_start >= day_end:
                continue

            # Clip to day boundaries
            clipped_start = max(ev_start, day_start) - day_start
            clipped_end = min(ev_end, day_end) - day_start

            status_map = {
                "driving": "driving",
                "on_duty": "on_duty",
                "off_duty": "off_duty",
                "sleeper": "sleeper",
            }

            day_events.append({
                "status": status_map.get(event["type"], "off_duty"),
                "start": round(clipped_start, 2),
                "end": round(clipped_end, 2),
            })

            if day_miles_start is None:
                day_miles_start = event["miles"]
            day_miles_end = event["miles"]

            if event["location"]:
                day_remarks.append(f"{event['location']} - {event['label']}")

        # Fill gaps with off_duty
        if day_events:
            filled_events = []
            sorted_events = sorted(day_events, key=lambda e: e["start"])

            # Fill from 0 to first event
            if sorted_events[0]["start"] > 0:
                filled_events.append({
                    "status": "off_duty",
                    "start": 0.0,
                    "end": sorted_events[0]["start"],
                })

            for i, ev in enumerate(sorted_events):
                filled_events.append(ev)
                # Fill gap to next event
                if i < len(sorted_events) - 1:
                    gap_start = ev["end"]
                    gap_end = sorted_events[i + 1]["start"]
                    if gap_end - gap_start > 0.01:
                        filled_events.append({
                            "status": "off_duty",
                            "start": round(gap_start, 2),
                            "end": round(gap_end, 2),
                        })

            # Fill from last event to 24
            if sorted_events[-1]["end"] < 24.0:
                filled_events.append({
                    "status": "off_duty",
                    "start": sorted_events[-1]["end"],
                    "end": 24.0,
                })

            day_events = filled_events
        else:
            day_events = [{"status": "off_duty", "start": 0.0, "end": 24.0}]

        total_miles = round(day_miles_end - (day_miles_start or 0), 1) if day_miles_start is not None else 0

        logs.append({
            "date": day_date.strftime("%a %m/%d"),
            "total_miles": total_miles,
            "events": day_events,
            "remarks": day_remarks,
        })

    return logs
