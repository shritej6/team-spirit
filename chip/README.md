# Google's chip data through NVIDIA's decoding server

A quantum chip makes errors all the time. A **decoder** looks at the chip's alarms ("detectors") and says whether the stored value was flipped. Google published [recordings of a real chip](https://doi.org/10.5281/zenodo.6804040) with the right answers and with those of its own decoders. NVIDIA published a [decoding server](https://github.com/NVIDIA/cudaq-qec) that does this job for a running chip. Here the recordings go through that server, unchanged.

The data are Google's public recordings. The chip was real, in 2022. The recordings are played back: no quantum computer runs here, and our own device `/dev/qpu0` is simulated. It only chooses which recorded shot a machine gets.

A **shot** is one run of the chip. The **distance** says how large the code is, and a **round** is one reading of the alarms.

## Run it
Linux x86-64, 8 GB of disk, no graphics card:

```bash
scripts/build-decoder.sh        # NVIDIA's server 0.9.1 from source, about 3 minutes on 4 CPUs
scripts/fetch-chip-data.sh      # 315 MB from Zenodo
python3 -m unittest discover -t . -s chip/tests
python3 -m chip.compare chip/data/surface_code_b?_d3_r0[13]_*
```
Exit code 0: every answer is the published one. 1: some differ. 2: could not run, or the server needs more than 1 GB.

## Result
50,000 shots in each recording, all with NVIDIA's `pymatching` decoder and the error model that Google used for its own PyMatching answers. This table is without Virtax. Raw: [chip-recordings.json](../results/chip-recordings.json).

| Recordings | Shots | Wrong, NVIDIA's server | Wrong, as published | Answers that differ | Ready after, at most | Memory, at most |
|---|---|---|---|---|---|---|
| 8 of distance 3, 1 round | 400,000 | 6,854 | 6,854 | 0 | 0.007 s | 11 MB |
| 8 of distance 3, 3 rounds | 400,000 | 35,788 | 35,788 | 0 | 0.007 s | 12 MB |
| 8 of distance 3, 25 rounds | 400,000 | 173,117 | 173,127 | 328 | 0.025 s | 15 MB |
| 2 of distance 5, 25 rounds | 100,000 | 44,389 | 44,480 | 3,023 | 0.077 s | 34 MB |

"Wrong" is a wrong decode after the whole recording, not the error rate of one round.

## In Virtax machines
One recording (distance 3, 1 round) has 284 different shots. Each ran in a machine of its own, split from one in which NVIDIA's server was already running. All of them took 23.5 seconds on a GitHub runner (nested), four at a time. Added up by how often each shot was recorded, the failure rate is exactly 397/25000, which is that of Google's published answers ([chip-virtax.json](../results/chip-virtax.json), one run of `scripts/test-chip.sh`).

This shows that the copies are exact, not that they are needed. To decode the same shots without Virtax takes a few seconds at most.

## Where the answers differ
The plan was that answers may differ only in ties, when both are equally likely. **That is not what we found.** On the long recordings 3,351 of 500,000 answers differ, and none is a tie: [NVIDIA's answer has the likelier explanation in all 3,351](../results/chip-weights.jsonl).

The reason we found: PyMatching in 2022 looked only at the 30 nearest detectors by default. [PyMatching 0.7.0](../results/chip-old-pymatching.jsonl) with that shortcut differs from the published answers on 7 of 8,000 shots, and without it on 130. We did not explain those 7. The likelier answer is not always the right one: in 2 of the 10 long recordings NVIDIA's server was wrong slightly more often.

```bash
pip install pymatching==2.4.0   # Python 3.12
python3 -m chip.explain weights chip/data/surface_code_bZ_d5_r25_center_5_5
pip install pymatching==0.7.0 "numpy<2"   # another environment, Python 3.9
python3 -m chip.explain old 2000 chip/data/surface_code_bZ_d5_r25_center_5_5
```

## Files
| File | Does |
|---|---|
| `dataset.py` | Reads a recording. Writes the server's configuration, the table for `DRAW` and the recorded shots for the checker |
| `server.py` | Starts the server and speaks its UDP messages. No answer is never taken for an answer |
| `compare.py` | Decodes whole recordings and compares with Google |
| `prepare.py`, `world.py` | One recorded shot, chosen by `DRAW`, as a program for a machine or the checker |
| `explain.py` | Why some answers differ |

## Limits
- Detectors go to the server as one message for each shot, not round by round as on a live chip.
- Start time and memory are for this small CPU decoder, not for NVIDIA's decoders on graphics cards.
- The server is our build from NVIDIA's source. NVIDIA ships it in a container, which we did not run.
