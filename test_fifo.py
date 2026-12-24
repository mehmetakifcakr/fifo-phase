import io
import unittest
from random import Random
from contextlib import redirect_stderr, redirect_stdout
from tempfile import TemporaryDirectory
from itertools import combinations_with_replacement
from pathlib import Path

from fifo import main, worst


def reference(arrivals, period, batch, phase):
    count = high = 0
    for now in range(arrivals[-1] + 1):
        count += arrivals.count(now)
        if count > high:
            high, witness = count, now
        if now % period == phase:
            count = max(0, count - batch)
    return high, phase, witness


class TestFifo(unittest.TestCase):
    def test_phase_matters(self):
        self.assertEqual(worst([3, 4, 5, 6, 7], 5, 5), (5, 2, 7))

    def test_all_short_traces(self):
        for trace in combinations_with_replacement(range(7), 4):
            for period in range(1, 9):
                for batch in (1, 2, 4):
                    expected = max((reference(trace, period, batch, p) for p in range(period)),
                                   key=lambda case: case[0])
                    self.assertEqual(worst(trace, period, batch), expected)

    def test_smallest_phase_wins_even_if_its_peak_is_later(self):
        trace = [0, 4, 5, 6, 8, 9, 10, 14, 15, 16, 19, 21, 26,
                 31, 35, 37, 44, 50, 58, 60, 62, 63, 72, 77, 78]
        self.assertEqual(reference(trace, 17, 6, 16), (10, 16, 16))
        self.assertEqual(worst(trace, 17, 6), (10, 2, 19))

    def test_many_residues_against_every_phase(self):
        rng = Random(1357)
        for period in (9, 13, 21, 32):
            for batch in (1, 3, 8, 32):
                for _ in range(8):
                    # Include every residue plus repeats, gaps and partial drains.
                    trace = [r + period * rng.randrange(4) for r in range(period)]
                    trace.extend(rng.choices(range(4 * period), k=20))
                    trace.sort()
                    expected = max((reference(trace, period, batch, p) for p in range(period)),
                                   key=lambda case: case[0])
                    self.assertEqual(worst(trace, period, batch), expected)
                    # Shift by whole periods far beyond floating point precision.
                    offset = period * 10**24
                    slots, phase, when = expected
                    self.assertEqual(worst([t + offset for t in trace], period, batch),
                                     (slots, phase, when + offset))

    def test_gaps_and_ties(self):
        self.assertEqual(worst([0, 10**12, 10**12], 10, 1), (2, 0, 10**12))
        self.assertEqual(worst([1, 1, 2], 10**12, 2), (3, 0, 2))

    def test_invalid(self):
        for trace in [[], [0, -1], [1, 0], [0.1], [True]]:
            with self.assertRaises(ValueError):
                worst(trace, 1, 1)
        for period, batch in [(0, 1), (1, -1), (1.5, 1), (1, True)]:
            with self.assertRaises(ValueError):
                worst([0], period, batch)

    def test_cli_capacity(self):
        example = Path(__file__).with_name("burst.csv")
        for slots in [4, 5, 6]:
            with redirect_stdout(io.StringIO()) as out:
                status = main([str(example), "--period-us", "5", "--batch", "5",
                               "--capacity", str(slots)])
            self.assertEqual(status, int(slots < 5))
            self.assertIn(f"spare_slots={slots - 5}", out.getvalue())

    def test_cli_invalid_csv(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "input.csv"
            for data in ("t\n1\n", "time_us\n", "time_us\n1.5\n",
                         "time_us\n3,4\n", "time_us\n5\n4\n"):
                path.write_text(data, encoding="utf-8")
                with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
                    main([str(path), "--period-us", "5", "--batch", "5"])
                self.assertEqual(exc.exception.code, 2)

    def test_documented_shortfall(self):
        example = Path(__file__).with_name("burst.csv")
        with redirect_stdout(io.StringIO()) as out:
            status = main([str(example), "--period-us", "5", "--batch", "5",
                           "--capacity", "3"])
        self.assertEqual(status, 1)
        self.assertEqual(out.getvalue().splitlines(), [
            "phase_zero_slots=3",
            "required_slots=5 phase_us=2 peak_at_us=7",
            "spare_slots=-2",
        ])
