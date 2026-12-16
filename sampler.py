from datetime import datetime, timezone
from pathlib import Path
import subprocess
import sys
import time


def sample(db, args):
    reader = [str(Path(__file__).resolve().with_name("sht31")), args.address]
    while True:
        start = time.monotonic()
        try:
            result = subprocess.check_output(reader, text=True, timeout=3)
            temp, rh = map(float, result.split())
            stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
            with db:
                row = db.execute(
                    "INSERT INTO samples(ts,temp_c,rh_pct) VALUES(?,?,?)",
                    (stamp, temp, rh),
                )
            print(f"sample {row.lastrowid}: {temp:.2f} C, {rh:.2f} %RH", flush=True)
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            print(f"sensor: {exc}", file=sys.stderr, flush=True)
        time.sleep(max(0, args.period - (time.monotonic() - start)))
