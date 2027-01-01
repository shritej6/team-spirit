# Futures engine

Software that uses a quantum computer gets random answers, so one test run shows one possible future. This engine runs the others too. When a program in a Virtax machine asks for a random answer, the whole machine is saved with the question still open, and a copy is started for each answer. Adding up the exact chances of the copies gives:

> This software fails between **F** and **F + U** of the time.

F is what failed and U is what is not known: not run, or no verdict. A world without a verdict is never counted as passed.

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

## Parts
| File | Does |
|---|---|
| `server.py` | Hears the devices' questions |
| `conductor.py` | Decides each answer, and which world runs next |
| `draws.py` | Lists the error patterns of a model, likeliest first |
| `ledger.py`, `records.py` | Record every world on disk before anything acts on it |
| `register.py` | The quantum register that a group shares (simulated) |
| `limits.py` | Every limit, also of what a guest can do to its host |
| `lock.py` | One engine for each ledger |
| `cluster.py` | Saves, copies and removes machines through `vx` |

The device is in [virtax/patches](../virtax/patches), its driver in [driver](../driver).

## Commands
```bash
sudo -E python3 -m engine explore --ledger run.db --machine ID [--models models.json]
python3 -m engine report --ledger run.db     # F, P and U so far
python3 -m engine export --ledger run.db     # one world a line, for the checker
sudo -E python3 -m engine clear --ledger run.db    # removes what a stopped run left in Virtax
```
An engine that was stopped or killed goes on when the same `explore` is run again. `report` and `export` only read. Exit code 2, with one sentence, means that the engine did not begin: no such ledger, another machine than the ledger's, or another engine at work on it.

## Tests
`scripts/test-engine.sh` needs only Python: machines are ordinary processes. `scripts/test-split.sh`, `test-kills.sh` and `test-nvidia.sh` use real machines. `scripts/test-the-tests.sh` makes small changes of the engine and the checker, [listed here](../scripts/test-the-tests.json), and fails when the tests do not notice one.

## Limits
- **The quantum device is a simulator** of up to 12 qubits. Its numbers are rounded to 1/2^40.
- The range covers the random answers and the stated error model. It does not cover other chance in the software, such as thread timing. With `--repeat 1` each world must give its verdict twice, and one that changes it counts as unknown. Without it, each world runs once.
- Copies start with the same memory. Virtax gives each copy's Linux a new random seed, but a program that seeded its own generator before the split keeps that seed in every copy.
- A guest can have 1,000 messages or 1 MiB of them waiting in its group, and do 5,000 steps on a shared register. Over a limit, its world is unknown.
- A machine may restart itself: its device counts its questions on. If it restarts while a question is open and then asks another one, or is started again by somebody else in a new monitor, the engine sees another question under an old number, and the world is unknown. In that second case the same question again gets its old answer, which nobody can see.
- One engine for each ledger, and one run at a time. Copies can run on two servers. The server with the engine and the shared disk must stay up.
