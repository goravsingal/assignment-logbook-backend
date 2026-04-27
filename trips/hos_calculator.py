def calculate_hos(leg1_miles, leg1_hours, leg2_miles, leg2_hours,
                  current_cycle_used, pickup_location, dropoff_location,
                  current_location):
    """
    Simulate the trip timeline following FMCSA HOS rules.

    Rules:
    - Property-carrying driver, 70hr/8-day cycle
    - 11-hour driving limit per shift
    - 14-hour on-duty window from first on-duty moment
    - 10 consecutive hours off-duty required between shifts
    - 30-minute break after 8 cumulative driving hours
    - 1 hour on-duty (not driving) for pickup
    - 1 hour on-duty (not driving) for dropoff
    - Fueling stop every 1,000 miles: 30 min on-duty (not driving)
    - current_cycle_used reduces available 70hr pool
    - 34-hour restart resets the 70hr cycle when exhausted
    """
    timeline = []

    total_miles = leg1_miles + leg2_miles
    total_drive_hours = leg1_hours + leg2_hours
    avg_speed = total_miles / total_drive_hours if total_drive_hours > 0 else 60

    cumulative_miles = 0.0
    miles_since_fuel = 0.0
    shift_drive_hours = 0.0
    shift_window_hours = 0.0
    drive_since_break = 0.0
    cycle_used = current_cycle_used

    DRIVE_LIMIT = 11.0
    WINDOW_LIMIT = 14.0
    CYCLE_LIMIT = 70.0
    BREAK_THRESHOLD = 8.0
    FUEL_INTERVAL = 1000.0

    legs = [
        {"miles": leg1_miles, "hours": leg1_hours, "end_event": "pickup", "end_location": pickup_location},
        {"miles": leg2_miles, "hours": leg2_hours, "end_event": "dropoff", "end_location": dropoff_location},
    ]

    def add_event(etype, label, duration, location=None):
        nonlocal cumulative_miles
        timeline.append({
            "type": etype,
            "label": label,
            "duration_hours": round(duration, 2),
            "location": location,
            "miles_covered": round(cumulative_miles, 1),
        })

    def take_rest():
        nonlocal shift_drive_hours, shift_window_hours, drive_since_break, cycle_used
        if cycle_used >= CYCLE_LIMIT:
            # 34-hour restart required to reset the 70hr cycle
            add_event("sleeper", "34hr Restart", 34.0)
            cycle_used = 0.0
        else:
            add_event("sleeper", "Rest (10hr)", 10.0)
        shift_drive_hours = 0.0
        shift_window_hours = 0.0
        drive_since_break = 0.0

    def needs_rest():
        return (shift_drive_hours >= DRIVE_LIMIT or
                shift_window_hours >= WINDOW_LIMIT or
                cycle_used >= CYCLE_LIMIT)

    def take_30min_break():
        nonlocal drive_since_break, shift_window_hours, cycle_used
        add_event("on_duty", "30min Break", 0.5)
        shift_window_hours += 0.5
        cycle_used += 0.5
        drive_since_break = 0.0

    add_event("off_duty", "Start", 0.0, current_location)

    for leg in legs:
        remaining_miles = leg["miles"]
        leg_speed = leg["miles"] / leg["hours"] if leg["hours"] > 0 else avg_speed

        while remaining_miles > 0.01:
            if needs_rest():
                take_rest()
                continue

            if drive_since_break >= BREAK_THRESHOLD:
                take_30min_break()
                continue

            drive_left_shift = DRIVE_LIMIT - shift_drive_hours
            window_left = WINDOW_LIMIT - shift_window_hours
            cycle_left = CYCLE_LIMIT - cycle_used
            break_left = BREAK_THRESHOLD - drive_since_break
            fuel_left = FUEL_INTERVAL - miles_since_fuel

            max_drive_hours = min(drive_left_shift, window_left, cycle_left, break_left)
            if max_drive_hours <= 0:
                take_rest()
                continue

            max_drive_miles = max_drive_hours * leg_speed
            drive_miles = min(remaining_miles, max_drive_miles, fuel_left)
            drive_hours = drive_miles / leg_speed if leg_speed > 0 else 0

            if drive_miles <= 0 or drive_hours <= 0:
                take_rest()
                continue

            cumulative_miles += drive_miles
            miles_since_fuel += drive_miles
            shift_drive_hours += drive_hours
            shift_window_hours += drive_hours
            drive_since_break += drive_hours
            cycle_used += drive_hours
            remaining_miles -= drive_miles

            add_event("driving", "Driving", drive_hours)

            if miles_since_fuel >= FUEL_INTERVAL and remaining_miles > 0.01:
                add_event("on_duty", "Fuel Stop", 0.5)
                shift_window_hours += 0.5
                cycle_used += 0.5
                miles_since_fuel = 0.0

        # End of leg event
        if leg["end_event"] == "pickup":
            if shift_window_hours + 1.0 > WINDOW_LIMIT or cycle_used + 1.0 > CYCLE_LIMIT:
                take_rest()
            add_event("on_duty", "Pickup", 1.0, leg["end_location"])
            shift_window_hours += 1.0
            cycle_used += 1.0
        elif leg["end_event"] == "dropoff":
            if shift_window_hours + 1.0 > WINDOW_LIMIT or cycle_used + 1.0 > CYCLE_LIMIT:
                take_rest()
            add_event("on_duty", "Dropoff", 1.0, leg["end_location"])
            shift_window_hours += 1.0
            cycle_used += 1.0

    return timeline
