# Architecture

Updated 1 January 2027. The parts below are built. [STATUS.md](STATUS.md) says how each was checked, and what is not finished.

## 1. Overview

```mermaid
flowchart LR
  subgraph M[Virtax machine]
    W[Software under test] --> D[Driver /dev/qpu0]
    S[TLS server] --- A[Shield agent]
  end
  D --> Q[Quantum device in the machine monitor]
  Q <--> E[Engine]
  E --> L[(World ledger)]
  E --> V[Virtax API: capture, copy, start]
  C[Checker] --> L
  H[Shield controller] --> V
  H --> A
```

Two halves share one Virtax cluster. Each calls Virtax's own `vx` program through a small client of its own (`engine/cluster.py`, `shield/virtax.py`), so neither half needs the other to run.

| Component | Runs in | Language | Owner |
|---|---|---|---|
| Quantum device | Virtax machine monitor | Rust | Shritej + Claude |
| Driver | Guest Linux | C | Shritej + Claude |
| Engine: ledger and planner | Host | Python | Shritej + Claude |
| Checker | Anywhere | Python | Venkata + Claude |
| Shield controller | Host | Python | Venkata + Claude |
| Shield agent | Inside the TLS server's process | C | Venkata + Claude |

The checker belongs to the other half on purpose: the person who wrote the engine must not also write its judge.

### One product
Mission Control joins both halves on one screen. The engine, its ledger and the shield also work without it.

```mermaid
flowchart LR
  P[Mission Control in a browser] -->|start a mission| S[App, on this computer alone]
  P -->|read| S
  S -->|read only| L[(Ledger)]
  S -->|starts| E[Futures engine]
  E --> L
  subgraph A[Server A]
    E
    MA[Copies]
  end
  subgraph B[Server B]
    MB[Copies]
  end
  MA <-->|questions, verdicts| E
  MB <-->|encrypted link| E
  MA --- D[(One shared disk)]
  MB --- D
  L --> C[Independent checker]
```

## 2. Futures engine

**World:** one copy of the machine, named by its root point and the list of random answers it received.

### 2.1 How a split works
1. The software asks the device for a random result. The driver waits.
2. The device sends the question to the engine and leaves the request open.
3. The engine captures the machine. The device puts the open request back in its queue, so the saved machine still has it to ask.
4. The engine records the possible answers as worlds. The machine itself goes on as the likeliest one.
5. The engine starts a copy for each other answer it wants to run. The copy's device finds the request in its queue and asks again.
6. The engine knows which world it started the copy for, and gives it that world's answer. The software continues and never sees the split.

Virtax offers the hooks for steps 3 and 5: a device's `Backend` has `quiesce`, `save_more` and `restore_more` (`worker/vmm/src/vm/virtio/mod.rs`). Only the machine monitor is changed. Virtax's other programs run as released.

### 2.2 Two kinds of random request
| Request | Use | Copies |
|---|---|---|
| `MEASURE` | Read a qubit of the small built-in simulator | One for each possible result |
| `DRAW` | Choose a whole error pattern from a stated error model | One for each pattern the planner picks |

`DRAW` matters. Asking 200 separate yes/no questions would need up to 200 layers of copies, and Virtax allows 64. One `DRAW` gives thousands of copies from one point.

### 2.3 The result
`failure rate is between F and F + U`

- **F:** total probability of worlds that failed.
- **P:** total probability of worlds that passed.
- **U:** everything else: not run, no verdict, or different verdicts when repeated.
- **Invariant:** F + P + U = 1. The checker recomputes it with exact fractions.

The range covers the random results and the stated error model. It does not cover thread timing inside the software.

### 2.4 Planner
Runs the most probable unfinished world first, from the point of its parent. One history may ask 48 random questions, so a program that never stops asking cannot fill the server.

## 3. Quantum-safe shield

### 3.1 Flow
1. **Scan:** connect to each server and record the key exchange it accepts.
2. **Plan:** AI proposes a plan as data in a fixed format. A rule-based plan is the fallback.
3. **Rehearse:** copy the live machine and apply the plan to the copy.
4. **Judge:** fixed rules accept or refuse. AI has no vote.
5. **Apply:** the agent changes the real process.
6. **Verify:** a new connection must use `X25519MLKEM768`. Old connections must still answer.
7. **Undo:** if a check fails, the agent switches new connections back to the old settings.

### 3.2 The hard part
OpenSSL 3.0 reads the key-exchange groups from its providers when a TLS context is created (`ssl_load_groups`, called from `SSL_CTX_new_ex`). A provider loaded later is not seen by a context that already exists. So the agent must load the provider **and** give new connections a context that knows the new groups. Task V1 compares two ways:

| Way | Good | Bad |
|---|---|---|
| Twin context for new connections | Public API | Must copy certificates, keys and callbacks |
| Move a fresh group table into the old context | Nothing to copy | Depends on the exact OpenSSL build |

V1 uses the second way. The server name can move a connection to another context in mid-handshake, so a twin would have to be kept for each context and the switch between them rebuilt. The agent finds the table by its contents, and refuses when it does not find exactly one. See [shield/README.md](../shield/README.md).

### 3.3 Limits
- Connections already open keep their old keys.
- Key exchange only. Certificates do not change.
- First target: nginx with shared OpenSSL 3.0. Not Go, Java, OpenSSL 1.1.1 or static builds.
- Undo is a switch in the process. Going back to a point would drop connections, so it is only for a dead machine.

## 4. Where the halves meet
The demonstration is quantum teleportation. Two programs, sender and receiver, run in **one machine** and talk over loopback TLS.

1. The sender measures two qubits: four possible results, so four worlds.
2. The sender passes the two result bits over the connection that the shield upgraded.
3. The receiver corrects its qubit. All four worlds must end in the right state, and their probabilities must add to 1.

One machine, because Virtax captures one machine at a time and a copy keeps loopback connections but not outside ones. This was the first plan. Since then, two machines that talk to each other can also split together (`demo/pair`, in `scripts/test-split.sh`).

## 5. Failures

| Failure | Response |
|---|---|
| Engine stops | Ledger is on disk. Open requests wait. The engine continues from the ledger |
| Copy gives no verdict in time | The same world runs again, three times at most. Then it stays in U |
| Two copies ask for the same answer | One transaction gives each answer to one copy |
| Same verdict arrives twice | A unique key keeps one |
| Repeated world gives another verdict | Marked unstable. Its probability moves to U. Only with `--repeat`: a world runs once otherwise |
| Virtax refuses a copy | Tried again, then the world stays in U |
| Machine restarts itself | Its device counts its questions on. Another question under an old number is refused, and the world stays in U |
| Second engine on one ledger | Refused with one sentence. The lock goes away with its process |
| Copy finds no room, or the engine is killed while it starts | Does not count as one of its three tries |
| Rehearsal fails | The real machine is not touched |
| Agent fails during apply | The old context stays in use until one final pointer change |
| Upgrade is killed during apply | nginx finishes the step alone and keeps every connection. Running `apply` again completes it |

### What a broken or hostile guest program can do
It runs as root in its machine. Virtax keeps it in there: that is not ours, and we did not test it. What it sends out meets these limits:

| It tries to | Limit | Enforced in | Test |
|---|---|---|---|
| Write without end, where a person or the app looks into its failed machine | The last 85,000 bytes are held, and 20,000 letters shown. Stopped after 15 s | `app/cluster.py` | `app/tests/test_limits.py` |
| Put a script into the page through a note or its output | Shown as text only. The live page also runs no script but its own; the file of `./run demo` has only the first | `app/static`, `app/__main__.py` | None |
| Ask random questions for ever | 48 in one history. Then the world stays unknown | `engine/conductor.py` | `engine/tests/test_explore.py` |
| Say nothing for ever | 60 s, or `--world-seconds`, and three tries. Then it stays unknown | `engine/conductor.py` | `engine/tests/test_explore.py` |
| Leave messages waiting | 1,000, or 1 MiB together, in a group | `engine/limits.py` | `engine/tests/test_limits.py` |
| Take steps on the shared register for ever | 5,000 in one history | `engine/limits.py`, `engine/register.py` | `engine/tests/test_limits.py` |
| Send one huge question | 1 MiB | `engine/limits.py`, `engine/server.py` | `engine/tests/test_rules.py` |
| Restart its machine and ask something else | The device counts on. Another question under an old number ends the world as unknown | The quantum device, `engine/conductor.py` | `engine/tests/test_restarted.py`, and on real machines `restart.yml` |
| Fill the log with wrong questions | The first of each machine, in one line of 200 letters | `engine/server.py` | `engine/tests/test_server.py` |
| Send a longer text than is allowed | 4,096 bytes. Then `EMSGSIZE` | The quantum device | In the patch, `virtax/patches/` |
| Use all memory or all processors | What its machine was given: one processor and 128 MiB, unless the script says more | Virtax, `scripts/start-machine.sh` | None of ours |
| Fill its disk | The size of the disk. Many copies together can fill the storage of the server: nothing of ours stops that | Virtax | None of ours |
| Reach the network | Machines of `start-machine.sh` have none. The one that installs a disk has, and runs no program under test | `scripts/start-machine.sh`, `scripts/make-disk.sh` | None |

The checker runs the program again **as an ordinary process, without a machine around it**. A line has up to 1,048,576 letters, each run 30 s, and its processes are stopped at the end (`checker/run.py`, `checker/tests/test_run.py`, `test_replay.py`). One that starts a session of its own is not found. So give the checker only a program that you would run yourself, or use a container.

## 6. Repository layout

```
driver/          Linux driver (GPL-2.0)
engine/          Device protocol, ledger, planner (Python)
checker/         Independent checker (Python)
shield/          Controller and in-process agent
virtax/patches/  Our changes to Virtax v0.1.29
app/             Mission Control, live or recorded
evidence/        One folder for each run that anyone can check
release/         PASS, BLOCK or REVIEW from that evidence
chip/            Google's recorded data through NVIDIA's decoding server
ibm/             Measurement records in IBM's format, each outcome judged in its own copy
repro/           NVIDIA's bug without Virtax
demo/            The software under test: teleportation, the upgrade, the payment and others
infra/ scripts/  Test bench
results/         Raw output behind every published number
docs/
```
A folder appears with its first working code, not before.

## 7. Proof

| Claim | Check | Target |
|---|---|---|
| Probabilities are right | Compare small circuits with exact answers | All equal within rounding |
| Faults are found | Plant known faults | All found, none in the clean version |
| No world is lost | Stop the engine and copies at random | F + P + U = 1 every time |
| Upgrades are safe | 1,000 live upgrades under load | 0 dropped connections, 0 wrong bytes |
| It works on real software | Reproduce NVIDIA [cudaq-qec #1010](https://github.com/NVIDIA/cudaq-qec/issues/1010) | Fault repeated and its rate bounded |
| It is worth it | Compare with random sampling and plain replay | Publish every result |

## 8. Questions we began with, and the answers
1. **Can a running nginx take a new key exchange without dropping a connection?** Yes. 1,000 upgrades under load lost none of 20,000 open connections ([results](../results/README.md#1000-live-upgrades)). It does not move to a new TLS context: the agent changes the group table in the old one (section 3.2).
2. **How many worlds can we run each minute?** About 710 with four at a time, for a small program on a GitHub runner with 4 CPUs ([worlds-1000.json](../results/worlds-1000.json)). Software that does more in each world takes longer.
3. **Does the guest kernel (6.18.66) load a driver that is not signed?** Yes, by hand, on arm64 and x86-64.
