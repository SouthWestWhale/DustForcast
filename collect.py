"""One finite scheduled run. Failure of one feed leaves the other feeds usable."""
from datetime import datetime, timedelta
import sys
import time
import traceback

import backup
import ground
import monitor
import satellite
from observations import ROOT, ICT, atomic, daily, encode, now


def collect(upload=True):
    start = time.monotonic()
    t = datetime.now(ICT)
    state = {"errors": {}, "checked": now()}
    print("Polling at", state["checked"], flush=True)

    def run(name, task):
        try:
            task()
        except Exception as exc:
            state["errors"][name] = f"{type(exc).__name__}: {str(exc)[:180]}"
            traceback.print_exc()

    run("Himawari", satellite.himawari)
    run("KMITL", satellite.meteor)
    run("Air4Thai", lambda: ground.overview(t))
    run("Hourly PM2.5", lambda: ground.hourly(t.date()-timedelta(days=1), t.date(), t.hour, True))
    run("Open-Meteo", lambda: ground.weather(t))
    for layer in ("color", "aod"):
        # Allow time for the preceding local day's overpasses to be published.
        day = t.date() - timedelta(days=1)
        def update():
            if daily(day, layer) == "empty":
                state["errors"][layer] = f"No rendered pixels for {day}"
        run(layer, update)
    if upload:
        run("Google Drive", backup.backup)
    atomic(ROOT / "local" / "poll.json", encode(state))
    monitor.build(**state)
    print(f"Elapsed {time.monotonic()-start:.1f}s", flush=True)
    return 1 if state["errors"] else 0


if __name__ == "__main__":
    import msvcrt
    (ROOT / "local").mkdir(exist_ok=True)
    with (ROOT / "local" / "poll.lock").open("ab") as lock:
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            sys.exit("Collector is already running")
        sys.exit(collect("--local-only" not in sys.argv))
