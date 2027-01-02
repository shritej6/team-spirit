# Futures engine

Software that uses a quantum computer gets random answers, so one test run shows one possible future. This engine also runs the others. The quantum device is simulated. When a program in a Virtax machine asks for a random answer, the engine saves the whole machine with the question still open. Then it starts copies, and each gets another answer. The exact chances of the copies add up to one sentence:

> This software fails between **F** and **F + U** of the time.

F is the chance of what failed. U is the chance of what is not known: not run, no verdict, or different verdicts. A world without a verdict is never counted as passed.

| Word | Means |
|---|---|
| World | One possible future: a machine, or a group of machines, and the random answers it had |
| Point | The saved state of one machine. Copies start from it |
| Split | The end of a world at a random question. A new world begins for each answer |
| Ledger | The SQLite file that holds every world |

## Try it
On an x86-64 Linux server with KVM, not on a Mac ([why](https://github.com/boxd-sh/virtax/issues/2030)):

```bash
PATH="$(scripts/install-build-tools.sh ~/zig):$PATH"      # Rust 1.100 comes from rustup
scripts/fetch-virtax.sh ~/virtax
scripts/build-vmm.sh ~/virtax
scripts/build-driver.sh "$(scripts/prepare-kernel.sh ~/virtax ~/kernel)" ~/driver
scripts/install-single-node.sh
sudo scripts/install-vmm.sh ~/virtax/target/release/virtax-vmm
export VIRTAX_API=$(cat ~/virtax-one/address) VIRTAX_API_KEY=$(cat ~/virtax-one/.virtax-state/api-key)
scripts/test-split.sh ~/driver/qpu.ko
```
To start runs from the page instead: `./run live ~/driver/qpu.ko`.

The [split workflow](../.github/workflows/split.yml) does the same on a GitHub runner for each pull request.

## How it works
**A split.** The order is: save, write, answer.
1. A program asks a random question, and its device sends it to the engine.
2. The engine saves the machine. The question is saved with it, still open.
3. One transaction writes the split, its answers as new worlds, and the answer for the machine.
4. The machine gets the likeliest answer and goes on. It is the first of the new worlds.
5. As room allows, the engine starts a copy of the point for another answer. The device of the copy asks the question again under the id of the copy, and gets the answer of its world.

**Chances.** Each chance is an exact fraction, kept as text. The chance of a world is the product of the chances of its answers. F and P (what passed) are exact sums, and U is 1 - F - P.

**Which world is next.** The likeliest, because it makes U smaller soonest. Once an eighth of the room in the storage pool is used, the newest goes first, because that needs far fewer points at once. [Many saved points](../docs/POINTS.md) has the numbers.

**After a crash.** The ledger is on disk before the engine acts on it, and the devices ask again until they get an answer. Machines and points have names that come from their world. So the next engine finds what was made before the ledger knew it. A world whose machine is gone starts again from its point.

**Removal.** A machine is removed after its verdict. A point is removed when all answers of its split are listed and no world will start from it again. What cannot be removed is named at the end. When more things stay than worlds run at once, the run stops.

**Groups.** A world can have several machines that send each other messages and share one simulated quantum register. When one asks a random question, none is answered until all are saved. The messages under way are saved in the ledger with them. [What a copy of several machines guarantees](../docs/GROUPS.md) has the details.

**Locks.** A lock of the system lets one engine at a time work on a ledger. In the engine, one lock guards the ledger and the state of the run. The engine does not hold it while it waits for Virtax, so other worlds go on.

## Parts
| File | Does |
|---|---|
| `__main__.py` | The commands |
| `server.py` | Hears the questions of the devices |
| `conductor.py` | Gives each answer, and chooses which world runs next |
| `draws.py` | Lists the error patterns of a model, likeliest first |
| `ledger.py`, `records.py` | Write every world to disk, and read it back |
| `register.py` | The quantum register that a group shares (simulated) |
| `limits.py` | The limits of a run, and of what a guest can do to its host |
| `lock.py` | One engine for each ledger |
| `cluster.py` | Saves, copies and removes machines through `vx` |
| `virtax.py` | The list of what the conductor needs from `cluster.py` |
| `health.py` | Finds machines that stopped, saves that are late, and a full pool |
| `convergence.py` | How F, P and U changed during a run |

The device is in [virtax/patches](../virtax/patches), its driver in [driver](../driver).

## Commands
```bash
sudo -E python3 -m engine explore --ledger run.db --machine ID [--models models.json]
python3 -m engine report --ledger run.db         # F, P and U so far
python3 -m engine convergence --ledger run.db    # how they changed during the run
python3 -m engine export --ledger run.db         # one world on each line, for the checker
sudo -E python3 -m engine clear --ledger run.db  # removes what a stopped run left in Virtax
```
For a group, give `--machine` once for each machine. An engine that was stopped or killed goes on when the same `explore` is run again. `report`, `convergence` and `export` only read.

| Exit code | Means |
|---|---|
| 0 | Done. The run can still have stopped at a limit: `stopped` in the result says why |
| 1 | Virtax did not do what was asked, or a save was late |
| 2 | The engine did not begin: a wrong option, no such ledger, a machine that is not in the ledger, or another engine at work |
| 130 | Stopped by a person |

These options of `explore` set the limits of a run:

| Option | Default | Limits |
|---|---|---|
| `--parallel` | 4 | Worlds that run at once |
| `--worlds` | 1000 | Worlds that run in all. Those that are split do not count |
| `--unknown` | 0 | The run ends once U is not above this |
| `--most-failed` | none | No copy starts once F is above this |
| `--seconds` | none | No copy starts after this time |
| `--world-seconds` | 60 | Time for a world to ask a random question or give a verdict. It has three tries, then it stays unknown. The first world has one, because it has no point |
| `--save-seconds` | 120 | Time for one save. When the pool is full, or more saves in a row are late than worlds run at once, the run ends for good and its points are removed |
| `--depth` | 48 | Random questions in one history |
| `--repeat` | 0 | How often each verdict must come again before it counts |
| `--keep-failed` | 0 | Failed machines that stay, for a person to look inside |

## Tests
`scripts/test-engine.sh` needs only Python 3.12 or later: machines are ordinary processes there. `scripts/test-split.sh`, `test-kills.sh` and `test-nvidia.sh` use real machines. `scripts/test-the-tests.sh` makes small changes to the engine and other parts, [listed here](../scripts/test-the-tests.json). It fails when the tests do not notice one.

## Limits
- **The quantum device is a simulator** of up to 12 qubits. The chances of its measurements are rounded to 1/2^40.
- The range covers the random answers and the stated error model. It does not cover other chance in the software, such as thread timing. With `--repeat 1` each world except the first must give its verdict twice, and one that changes it counts as unknown. Without it, a verdict counts at once.
- Copies start with the same memory. Virtax gives each copy's Linux a new random seed, but a program that seeded its own generator before the split keeps that seed in every copy.
- A group can have 1,000 messages waiting, with 1 MiB of text together, and do 5,000 steps on its shared register. Over a limit, its world is unknown.
- A machine may restart itself: its device goes on with the numbers of its questions. In two cases the engine can see another question under an old number, and the world is then unknown. One is a restart while a question is open. The other is a start by somebody else in a new machine monitor. In that second case, the same question gets its old answer, and nothing shows it.
- One engine for each ledger, and one run at a time. Copies can run on two servers. The server with the engine and the shared disk must stay up.
