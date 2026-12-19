"""Compare injected faults with healer alerts and estimate detection delay."""

import os
import sys
import time
import urllib.parse
import urllib.request

PROMETHEUS = os.getenv("PROMETHEUS_URL", "http://localhost:9090")


def query(expr: str) -> list[dict]:
    url = f"{PROMETHEUS}/api/v1/query?{urllib.parse.urlencode({'query': expr})}"
    with urllib.request.urlopen(url, timeout=10) as response:
        return __import__("json").load(response)["data"]["result"]


def main() -> None:
    now = int(time.time())
    start = now - int(os.getenv("SCORECARD_WINDOW_SECONDS", "3600"))

    def events(expr: str) -> list[float]:
        url = f"{PROMETHEUS}/api/v1/query_range?{urllib.parse.urlencode({'query': expr, 'start': start, 'end': now, 'step': 15})}"
        with urllib.request.urlopen(url, timeout=10) as response:
            rows = __import__("json").load(response)["data"]["result"]
        found: list[float] = []
        for row in rows:
            points = row.get("values", [])
            if not points:
                continue
            # The first range sample is a baseline, not an event. Initializing
            # counters at zero re-counts old events on every scorecard run.
            previous = float(points[0][1])
            for timestamp, value in points[1:]:
                current = float(value)
                if current > previous:
                    found.extend([float(timestamp)] * int(current - previous))
                previous = current
        return found

    fault_events = events("llm_faults_injected_total")
    alert_events = events("healer_alerts_received_total")
    unused_alerts = list(alert_events)
    detected_faults = 0
    delays = []
    for fault_time in fault_events:
        match = next((event for event in unused_alerts if -15 <= event - fault_time <= 300), None)
        if match is not None:
            unused_alerts.remove(match)
            detected_faults += 1
            delays.append(max(0.0, match - fault_time))
    fault_count = len(fault_events)
    alert_count = len(alert_events)
    coverage = 100.0 if fault_count == 0 else detected_faults / fault_count * 100
    mttd = sum(delays) / len(delays) if delays else 0.0
    print(f"Injected faults (window): {fault_count}\nHealer alerts (window): {alert_count}\nFaults detected: {detected_faults}\nDetection coverage: {coverage:.1f}%\nMean time to detect: {mttd:.1f}s")
    sys.exit(0 if coverage >= 100.0 else 1)


if __name__ == "__main__":
    main()
