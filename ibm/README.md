# Measurement records from an IBM quantum computer

This folder is about records of runs on IBM's hardware. An IBM quantum computer ran three small circuits and gave a list of results. A classical program reads each different result in its own copy of a Virtax machine, and judges it. Each copy counts as often as its result was seen.

**The quantum computer is never copied or virtualised.** Only the classical computer that reads its results is. Every quantum device inside our machines is simulated: `/dev/qpu0` only chooses which recorded result a copy gets.

> **There are two data sets, and each says what it is.** [ibm-physical](../results/ibm-physical) is one job on IBM's real quantum computer `ibm_fez`, on 1 January 2027. [ibm-simulated](../results/ibm-simulated) comes from a simulator on a laptop, with the noise of a saved description of the same computer.

## The circuits
| Circuit | Qubits | A result is right when |
|---|---|---|
| `bell` | 2 | Both bits are the same |
| `ghz` | 3 | All three bits are the same |
| `repetition` | 5 | The majority of three copies of a 1 is still 1. Two more bits are alarms. They are recorded, and the decoder does not use them |

Each runs 4,096 times. Each qubit is read in one basis only. Bits that agree show a correlation, which is **no proof of entanglement**: that needs a second basis at least.

## For the person with the account
Claude cannot do these steps: they make an account and accept terms.

1. Go to [quantum.cloud.ibm.com](https://quantum.cloud.ibm.com) and log in with an IBMid or a Google account. Make an IBM Cloud account when asked, and read and accept its terms. IBM asks for a [credit card to verify who you are](https://cloud.ibm.com/docs/account?topic=account-account-getting-started). A [trial account](https://quantum.cloud.ibm.com/docs/en/guides/support) has an Open Plan for 30 days without billing details.
2. Choose the region **us-east** at the top. On the page Instances, choose Create instance, and the plan **Open**. Do not make a Pay-As-You-Go instance: its jobs cost money.
3. On the dashboard, make an API key and copy it. Give it to nobody, and not to an AI in a chat.
4. In a terminal, in this repository, install IBM's software outside the repository, and save the key. The key is typed where asked and does not show:

```bash
python3.12 -m venv ~/.cache/team-spirit/ibm-venv
~/.cache/team-spirit/ibm-venv/bin/pip install -r ibm/requirements.txt
~/.cache/team-spirit/ibm-venv/bin/python -c 'from getpass import getpass; from qiskit_ibm_runtime import QiskitRuntimeService as S; S.save_account(token=getpass("API key: "), region="us-east", plans_preference=["open"], set_as_default=True, overwrite=True)'
```
IBM's software saves it in `~/.qiskit/qiskit-ibm.json`, as plain text. Do not do this on a shared computer.

## Collect the data
```bash
PY=~/.cache/team-spirit/ibm-venv/bin/python
$PY -m ibm.collect --dry-run     # shows what would be sent. Contacts nobody
$PY -m ibm.collect --send        # one job. Waits up to 30 minutes
$PY -m ibm.collect --fetch       # only if it was still in the queue
$PY -m ibm.collect --simulate    # the simulator, without an account
```
`--send` writes `results/ibm-physical`. Commit it, push it, and start the workflow `ibm` on that branch (`gh workflow run ibm.yml --ref BRANCH`, once this folder is on `main`). It runs each data set in Virtax machines. On a Linux host with a cluster: `scripts/test-ibm.sh PATH_TO_QPU_KO results/ibm-physical OUT 4`.

It refuses to send when the plan is not the free one, when less than the limit is left of it, when the estimate is above the limit (60 seconds, `--limit`), or when a job that was sent before is not fetched yet. IBM stops the job at the same limit. The estimate is 10.3 seconds of the free 600.

The key is read by IBM's software from the saved account. `QISKIT_IBM_TOKEN` and `QISKIT_IBM_INSTANCE` in the environment go first: `collect.py` gives them to IBM's software. We do not print, log or store the key.

## What IBM's documentation says
Read on 1 January 2027, with `qiskit` 2.6.3, `qiskit-ibm-runtime` 0.53.0 and `qiskit-aer` 0.18.4. The pages have no version of their own.

| Fact | Page |
|---|---|
| Open Plan: free, up to 10 minutes in any 28 days, counted in resource units, region us-east only | [Plans](https://quantum.cloud.ibm.com/docs/en/guides/plans-overview) |
| On it, jobs run alone or in a batch. Sessions are refused. For one job, IBM says to use job mode | [Sessions](https://quantum.cloud.ibm.com/docs/en/guides/run-jobs-session) |
| IBM's own dry run is not on the Open Plan, and gives random results | [Dry run](https://quantum.cloud.ibm.com/docs/en/guides/dry-run-jobs) |
| Time used: about 2 s for each part of a job, and 0.00035 s for each shot | [Estimate](https://quantum.cloud.ibm.com/docs/en/guides/estimate-job-run-time) |
| `max_execution_time` counts quantum time, not waiting | [Limit](https://quantum.cloud.ibm.com/docs/en/guides/max-execution-time) |
| The Sampler to use is the one that prepares the job on this computer, the default since 0.52 | [Release notes](https://quantum.cloud.ibm.com/docs/en/api/qiskit-ibm-runtime/release-notes) |
| In a text of bits, bit 0 is the last | [Order of bits](https://quantum.cloud.ibm.com/docs/en/guides/bit-ordering) |
| How a key is saved, and where | [Save](https://quantum.cloud.ibm.com/docs/en/guides/save-credentials) |

## The data set
| File | Holds |
|---|---|
| `original.json` | What IBM's software returned: the counts, and every shot in order. What was sent, the backend, times, versions, and the source |
| `normalised.json` | Calculated from the original alone, and names it by SHA-256. Bits are `c[0]` first. Each outcome names the count that it comes from |

Google's records ([chip/](../chip/README.md)) have another format, on purpose. They hold detectors and the known right answer. These hold plain bits.

**`physical` or `simulated`:** no option sets this word. The collector takes it from the objects of IBM's software: a finished job of IBM's service, on a backend that is not a simulator or a mock. Each reader checks that the rest of the data fits the word, and refuses it if not. Somebody who writes a whole false file by hand is not stopped by this. The SHA-256 of the job's id is in the file, so the owner of the account can show which job it was.

Refused when read: counts that do not add to the shots, counts that differ from the shots in order, a lost outcome, a wrong number of bits, bits that seem to be in the reverse order, and what looks like an account or an address.

## Result
One job of three circuits used 6 seconds of quantum time. [One run](https://github.com/shritej6/team-spirit/actions/runs/53118919830) then judged each different outcome in a Virtax machine of its own, on a GitHub runner, four at a time (nested). Raw: [physical](../results/ibm-physical-virtax) and [simulated](../results/ibm-simulated-virtax) worlds, [comparison](../results/ibm-comparison.json).

| Circuit | Ideal | Simulated: wrong of 4,096, with its 95% interval | **Recorded on `ibm_fez`**: the same | The real records, replayed in Virtax | Different real outcomes, each in its own machine |
|---|---|---|---|---|---|
| `bell` | 0 | 33: 0.56% to 1.13% | 112: 2.26% to 3.28% | 7/256, equal | 4 |
| `ghz` | 0 | 78: 1.51% to 2.37% | 107: 2.15% to 3.15% | 107/4096, equal | 8 |
| `repetition` | 0 | 1: 0.001% to 0.136% | 1: 0.001% to 0.136% | 1/4096, equal | 14 |

On the real chip, one copy of the bit alone was wrong 48, 48 and 34 times, and the majority once. In the simulation it was 24, 32 and 34 times, and the majority once. In both data sets nothing stayed unknown, the second program agreed on every world, and the checker repeated every world without Virtax: 26 physical, 23 simulated.

The real chip was wrong more often than the simulation in `bell`, and the intervals do not touch. In `ghz` they overlap.

## Checks of a run
| Check | By |
|---|---|
| Each world's verdict and share | `reference.py`, written apart from the program in the machines |
| The table of chances, counted again from all shots, and every world repeated without Virtax | `checker/`, of the other half of the team |
| Ideal, simulated, recorded and replayed, with the exact 95% interval | `compare.py` |

A replay adds no new measurement. It must give exactly the rate of the records, and does not make that rate more certain.

## Limits
- This shows that the copies are exact, not that they are needed: a laptop reads these records at once.
- The interval takes the shots as independent. A real chip can drift during a run.
- The noise of the simulator is a simple model.
- Three small circuits say nothing about quantum speed.

## Files
| File | Does |
|---|---|
| `circuits.py` | The three circuits that are sent |
| `collect.py` | Collects the records. The only file that uses Qiskit |
| `record.py` | The format of a data set, and its checks |
| `prepare.py` | Writes the table for the engine, and the shots for the checker |
| `world.py`, `decode.py` | The program in the machine |
| `reference.py` | The second program, which judges the same records in another way |
| `compare.py` | Ideal, simulated, recorded and replayed, side by side |

```bash
python3 -m unittest discover -t . -s ibm/tests                       # without Qiskit, 8 tests are skipped
$PY -W ignore -m unittest discover -t . -s ibm/tests                  # all
python3 -m ibm.compare results/ibm-simulated --replayed results/ibm-simulated-virtax/summary.json
python3 -m ibm.reference results/ibm-simulated/original.json ghz results/ibm-simulated-virtax/ghz.jsonl
```
