# FIFO Phase

[![Tests](https://github.com/mehmetakifcakr/fifo-phase/actions/workflows/test.yml/badge.svg)](https://github.com/mehmetakifcakr/fifo-phase/actions/workflows/test.yml) · [MIT](LICENSE) · Python 3.10+ · Standard library only

**Would your receive buffer still fit the same burst if the reader started two microseconds later?** FIFO Phase replays a CSV of byte arrivals against a periodic reader. It finds the smallest usable queue depth that covers the recording across all integer-microsecond start phases, and reports a phase and timestamp that require that depth.

## Reproduce a two-slot shortfall

Clone this repository and run the following from its root.

```sh
python3 fifo.py burst.csv --period-us 5 --batch 5 --capacity 3
```

```text
phase_zero_slots=3
required_slots=5 phase_us=2 peak_at_us=7
spare_slots=-2
```

This example intentionally exits with **1**. The synthetic [trace](burst.csv) contains five bytes, one at each microsecond from 3 through 7. Each read can remove up to five bytes. The table shows the queue just after arrivals, before any read at the same timestamp.

| Time (µs) | 3 | 4 | 5 | 6 | 7 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Reads at 0, 5, 10, … | 1 | 2 | **3** | 1 | 2 |
| Reads at 2, 7, 12, … | 1 | 2 | 3 | 4 | **5** |

At phase zero the reader empties the first three bytes at 5 µs. At phase 2 the first read happens before any bytes arrive, and the next happens after the fifth arrival. A three-slot queue falls two slots short. Repeat with `--capacity 5` to get `spare_slots=0` and exit code **0**.

## Check a capture

Export a single receive stream as UTF-8 CSV with header `time_us` and one nonnegative integer timestamp per byte. Keep the original order. Repeated timestamps represent simultaneous arrivals. Use the time the byte becomes available to the reader. The first row is an arrival.

```sh
python3 fifo.py burst.csv --period-us 5 --batch 5
```

- `--period-us` is the positive integer interval between reads.
- `--batch` is the maximum number of bytes drained per read. Unused service expires.
- `--capacity` is optional. Supply the number of usable byte slots after accounting for any reserved ring-buffer entry.

The simulation uses an unbounded queue and compares its peak with the supplied capacity. A negative `spare_slots` measures the capacity shortfall. It does not count lost bytes. The earliest phase wins a tie, then the earliest peak within that phase. Exit codes are **0** for a completed analysis with adequate or unspecified capacity, **1** for insufficient capacity, and **2** for invalid input.

## How the peak is found

For period P and phase φ, reads occur at φ, φ + P, φ + 2P, … with 0 ≤ φ < P. For arrival j at time tⱼ = qⱼP + rⱼ, the number of earlier reads Rⱼ is qⱼ + 1 if φ < rⱼ, and qⱼ otherwise. Tied reads happen after arrivals. Checking phase zero and the distinct residues covers every ordering. The solver uses direct replay for up to eight distinct residues.

For larger captures with many residues, consider a block of arrivals i through j. With B bytes per read, its contribution to the queue at j is

```text
j − i + 1 − B × (Rⱼ − Rᵢ)
```

The queue depth is the maximum over all block starts i ≤ j. Starting a new block accounts for earlier reads whose capacity went unused.

Phase rⱼ minimizes the number of intervening reads for every i. At that phase the count is qⱼ − qᵢ, minus one if rᵢ > rⱼ. Any earlier phase matching that minimum for a block must also precede rᵢ, so phase zero matches it too. This is why the solver checks phase zero separately to preserve the earliest phase on ties.

Define the score at index i as i − B × qᵢ. To find the peak at j, subtract the smallest eligible score from 1 + scoreⱼ. Compare the running minimum with the minimum score for strictly larger residues reduced by B. A Fenwick tree over descending residue ranks answers the latter query without replaying the trace for every phase.

For n arrivals and k distinct residues, this takes O(n log(k + 1)) time and O(n + k) space, including the input. All timestamp arithmetic uses integers.

### Reproduce the performance comparison

Run `python3 benchmark.py` from the repository root. It checks that direct replay and the production solver agree on all three output values before timing five runs of each. The first trace has five residues. The second has 3,000 and should return `(177, 0, 6001)`. Both timings include input validation and exclude CSV parsing. Results depend on your machine.

## Tests and scope

Run `python3 -m unittest -v`. The tests compare against a separate time-step simulation for all 210 ordered four-byte traces on timestamps 0–6 µs, eight periods and three batch sizes. An additional 128 seeded traces exercise the indexed solver against every phase, including repeats and partial drains. Each trace is also checked after a large time shift. Other tests cover simultaneous arrivals, long idle gaps, malformed input and capacity limits.

The queue starts empty. This finite model assumes a fixed reader period, constant batch limit, instantaneous reads and integer timing. It excludes scheduling jitter, missed reads, clock drift, initial backlog and unrecorded traffic. Validate real firmware with representative captures and hardware measurements. The tool reads local files and never communicates with hardware.

The implementation, synthetic example and documentation were developed with AI assistance.
