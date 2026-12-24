"""Compare exact phase replay and the production solver on the same data."""

from statistics import median
from timeit import repeat

from fifo import _peak, _validated_trace, worst


def replay_all(arrivals, period, batch):
    arrivals = _validated_trace(arrivals, period, batch)
    best = (0, 0, None)
    for phase in sorted({0, *(t % period for t in arrivals)}):
        slots, time = _peak(arrivals, period, batch, phase)
        if slots > best[0]:
            best = slots, phase, time
    return best


def measure(trace, period, batch):
    expected = replay_all(trace, period, batch)
    result = worst(trace, period, batch)
    if result != expected:
        raise AssertionError((result, expected))
    print(f"n={len(trace)} period={period} batch={batch} result={result}")
    for solver in (replay_all, worst):
        elapsed = repeat(lambda: solver(trace, period, batch), number=1, repeat=5)
        print(f"  {solver.__name__} median_ms={median(elapsed) * 1000:.3f}")


if __name__ == "__main__":
    measure(tuple(range(5000)), 5, 5)
    measure(tuple(range(0, 17 * 3000, 17)), 3001, 177)
