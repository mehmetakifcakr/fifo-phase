"""Peak FIFO occupancy for a finite capture and an unknown periodic read phase.

Each arrival enqueues one byte before any read at the same timestamp.
The queue starts empty. Each read removes up to batch bytes.
"""

import argparse
import csv
from pathlib import Path


def _peak(arrivals, period, batch, phase):
    queued = high = 0
    witness = None
    next_read = phase
    for time in arrivals:
        # Only consume reads strictly before the current arrival.
        if next_read < time:
            ticks = (time - next_read + period - 1) // period
            queued = max(0, queued - ticks * batch)
            next_read += ticks * period
        queued += 1
        if queued > high:
            high, witness = queued, time
    return high, witness


def worst(arrivals, period, batch):
    """Return minimum slots for all phases, earliest worst phase and peak time."""
    if any(type(x) is not int or x <= 0 for x in (period, batch)):
        raise ValueError("period and batch must be positive integers")
    arrivals = tuple(arrivals)
    if not arrivals or any(type(t) is not int or t < 0 for t in arrivals):
        raise ValueError("expected nonnegative integer arrival times")
    if any(a > b for a, b in zip(arrivals, arrivals[1:])):
        raise ValueError("arrival times must be nondecreasing")

    # At arrival t, the number of earlier reads changes at phase t % period.
    # Between adjacent cuts all arrival/read orderings agree.
    cuts = sorted({0, *(t % period for t in arrivals)})
    best = (0, 0, None)
    for phase in cuts:
        slots, time = _peak(arrivals, period, batch, phase)
        if slots > best[0]:
            best = slots, phase, time
    return best


def read_trace(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.reader(stream, strict=True)
        if next(rows, None) != ["time_us"]:
            raise ValueError("expected header time_us")
        for row in rows:
            if len(row) != 1 or not row[0].strip().isdecimal():
                raise ValueError(f"line {rows.line_num}: expected one unsigned timestamp")
            yield int(row[0])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path, help="one time_us row per received byte")
    parser.add_argument("--period-us", type=int, required=True, help="reader period")
    parser.add_argument("--batch", type=int, required=True, help="maximum bytes per read")
    parser.add_argument("--capacity", type=int, help="available FIFO slots")
    args = parser.parse_args(argv)
    if args.capacity is not None and args.capacity < 1:
        parser.error("capacity must be positive")
    try:
        arrivals = tuple(read_trace(args.capture))
        slots, phase, time = worst(arrivals, args.period_us, args.batch)
    except (ValueError, OSError, csv.Error) as exc:
        parser.error(str(exc))
    initial, _ = _peak(arrivals, args.period_us, args.batch, 0)
    print(f"phase_zero_slots={initial}")
    print(f"required_slots={slots} phase_us={phase} peak_at_us={time}")
    if args.capacity is not None:
        print(f"spare_slots={args.capacity - slots}")
        return int(args.capacity < slots)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
