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


def _validated_trace(arrivals, period, batch):
    if any(type(x) is not int or x <= 0 for x in (period, batch)):
        raise ValueError("period and batch must be positive integers")
    arrivals = tuple(arrivals)
    if not arrivals or any(type(t) is not int or t < 0 for t in arrivals):
        raise ValueError("expected nonnegative integer arrival times")
    if any(a > b for a, b in zip(arrivals, arrivals[1:])):
        raise ValueError("arrival times must be nondecreasing")
    return arrivals


def worst(arrivals, period, batch):
    """Return minimum slots for all phases, earliest worst phase and peak time."""
    arrivals = _validated_trace(arrivals, period, batch)
    residues = {t % period for t in arrivals}
    high, time = _peak(arrivals, period, batch, 0)
    best = (high, 0, time)
    if high == len(arrivals):
        return best

    # For just a few phases, direct replay avoids building the index.
    if len(residues) <= 8:
        for phase in sorted(residues - {0}):
            slots, time = _peak(arrivals, period, batch, phase)
            if slots > best[0]:
                best = (slots, phase, time)
        return best

    # At arrival j, phase r_j minimizes reads since every earlier arrival.
    # If an earlier phase ties that peak, phase zero ties it too.
    # Rank in descending order so a prefix query covers r_i > r_j.
    rank = {r: i for i, r in enumerate(sorted(residues, reverse=True), 1)}
    size = len(rank)
    # Every score is below n. Use n as an exact integer sentinel.
    tree = [len(arrivals)] * (size + 1)
    minimum = len(arrivals)
    for j, time in enumerate(arrivals):
        cycles, phase = divmod(time, period)
        score = j - batch * cycles
        minimum = min(minimum, score)

        # The Fenwick tree stores minima of score_i - batch. A strictly
        # larger residue saves one read between arrivals i and j.
        first = minimum
        i = rank[phase] - 1
        while i:
            first = min(first, tree[i])
            i -= i & -i
        slots = 1 + score - first
        if slots > best[0] or (slots == best[0] and phase < best[1]):
            best = (slots, phase, time)

        i = rank[phase]
        while i <= size:
            tree[i] = min(tree[i], score - batch)
            i += i & -i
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
