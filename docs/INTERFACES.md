# Interfaces

Version 1. The two halves depend on this file, not on each other's code. A change here needs both reviewers.

## 1. Software to device: `/dev/qpu0`
Write one request, then read its answer. The write returns when the device has answered, which can take long: the machine may be saved and copied in between.

A request is five little-endian 32-bit numbers, then text of up to 4,096 bytes: `what`, `n1`, `n2`, `n3`, length of the text.

| `what` | Numbers | Text | Answer |
|---|---|---|---|
| 1 `RESET` | qubits, up to 12; 1 to use the group's shared register, 0 for its own. With no qubits, a machine joins the shared register as it is | - | - |
| 2 `GATE` | gate (0 to 6: `H X Y Z S T CX`), one or two qubits, control first | - | - |
| 3 `MEASURE` | qubit | - | `0` or `1`. **May split** |
| 4 `DRAW` | - | name of an error model or table | errors that happened, such as `3,17`, or `none`. For a table, the number of the one outcome. **May split** |
| 5 `VERDICT` | 1 for pass, 0 for fail | short note | - |
| 6 `SEND` | number of the machine in the group, from 0 | message | - |
| 7 `RECEIVE` | - | - | the next message to this machine. Waits for one |
| 8 `GIVE` | qubit of the shared register, number of the machine that gets it | - | - |

| Error | Meaning |
|---|---|
| `EINVAL` | Not a request |
| `EMSGSIZE` | The text is too long |
| `EREMOTEIO` | The engine refused the request. The world stays unknown |

A request is never answered with a guess. While the engine cannot be reached, the request waits. [program.sh](../demo/teleport/program.sh) shows this in shell, and [its version for two machines](../demo/pair/program.sh) the last three.

The machine that resets the shared register holds all its qubits. A machine can use only the qubits it holds.

## 2. Device to engine
A Unix socket on the host, `/run/virtax-quantum/engine.sock`. One connection for each question. Each message is a 4-byte little-endian length, then JSON of up to 1 MiB.

| Question | Fields besides `machine` and `seq` |
|---|---|
| `{"kind": "measure"}` | `one` and `of`: the chance of a 1 is `one`/`of` |
| `{"kind": "draw"}` | `model` |
| `{"kind": "verdict"}` | `result` (`pass` or `fail`), `note` |
| `{"kind": "send"}` | `to`, `text` |
| `{"kind": "receive"}` | - |
| `{"kind": "register"}` | `step`, one of `["reset", qubits]`, `["gate", name, qubit...]`, `["give", qubit, machine]`, `["measure", qubit]` |

The reply is `{"seq": n, "value": "..."}` or `{"seq": n, "error": "..."}`. No reply means: ask again.

- `machine` is Virtax's id of the machine. The engine starts every copy, so it knows which world a machine is.
- The same `machine` and `seq` always get the same answer, so a question is safe to ask again.
- A device that is saved with a question open asks it again in every copy, under the copy's own `machine`. This is what lets each copy have another answer.
- A measurement that can only give one result is answered by the device alone, or by the engine on the shared register. It has no record.
- When one machine of a group asks a random question, the engine answers none of them until all are saved.

## 3. World record
```json
{"world": "root:0.1", "parent": "root:0", "answer": "1", "p": "1/2", "state": "passed", "note": ""}
```
- `p` is the probability of this answer after its parent, as an exact fraction in text.
- A world's own probability is the product along its path.
- `state` is `planned`, `running`, `passed`, `failed` or `unstable`. A world that was split, or that ended with no verdict, is `running`: it has no verdict of its own.
- `(parent, answer)` is unique. The first world is `root`, with `null` for `parent` and `answer`.
- Answers with no record count as unknown.

An error model is JSON: `{"name": ["1/1000", "1/500"]}`, one chance for each error, all independent, each below 1/2.

A table is JSON too: `{"name": {"one_of": ["201/50000", "..."]}}`. Exactly one of its outcomes happens. They are numbered from 0, no chance is 0, and together they add to exactly 1. It is for recorded data: outcome *n* is the *n*-th different record, and its chance is how often that record was seen, divided by all records.

A world may be a group of machines. Its record is the same as for one machine: `answer` is the answer to the question that split the group, whichever machine asked. Messages between the machines are not random answers, so they are not in the record.
- The machines share one quantum register if they ask for it. A machine that does not ask has its own.
- The first verdict of any machine is the verdict of the whole group, and ends it.
- Several machines can wait with a question at once. The engine takes one, and the others ask again in every copy. The record does not say which machine asked.

The checker reads an export with one such record on each line. It shares no code with the engine.

## 4. Upgrade plan
```json
{"target": {"process": "nginx", "library": "libssl.so.3", "version": "3.0.13"},
 "groups": ["X25519MLKEM768", "X25519"], "method": "group-table"}
```
Unknown fields, groups or methods are refused. A plan holds data only, never commands.

## 5. Shield agent
| Command | Reply |
|---|---|
| `status` | `old` or `new`, and open connections |
| `apply` | `new`, or an error with the state still `old` |
| `undo` | `old` |

Each command can be sent again without harm.

## 6. Evidence package
One folder for each run, made by `evidence/`. Anyone can check it with Python alone. It holds these files and no others:

| File | Holds |
|---|---|
| `manifest.json` | What ran, the engine's totals, the other files, and the checks |
| `records.jsonl` | The world records of section 3, one on each line |
| `models.json` | The error models and tables of section 3, if the run kept them |
| `steps.json` | `["first step", "..."]`, for a run that is killed at each step. Answer 0 is "not killed", answer *n* "killed before step *n*" |

```json
{"format": "evidence 2",
 "run": {"program": "upgrade", "title": "...", "where": "...", "link": "https://github.com/...", "ended_well": true},
 "origin": {"kind": "live", "commit": "9ebc2d26...", "engine": "d6d1ba7f...", "virtax": "0.1.29", "at_once": 4,
            "hardware": {"cpus": 4, "memory_gib": 16, "nested": true}},
 "level": "arithmetic", "limits": ["One server with nginx was tried"],
 "code": {"shield/agent": "e3995020dbbe13451bfec945850e49a8703bfa52"},
 "totals": {"failed": "0", "passed": "1", "unknown": "0"},
 "files": {"records.jsonl": {"bytes": 8790, "sha256": "..."}},
 "checks": {"records": {"state": "passed", "why": "54 records"}, "repeated": {"state": "not done", "why": "..."}}}
```
- **Format 1** is the same without `origin`, `level` and `limits`. Its packages stay valid, with the same ids. `pack` writes it when it is not told where a run comes from.
- `origin.kind` is `live` (real Virtax machines), `recorded` (real machines, fed with recorded data) or `simulated` (no real machines). `commit` is the one that ran, and `engine` Git's id of `engine/` in it. What the run did not note is `null`, never a guess. `code` needs a `commit`.
- `limits` says in sentences what the run does not show. At least one.
- `totals` are the engine's own. The check calculates them again from the records.
- `code` names what was tested: Git's id of each file or folder (`git rev-parse COMMIT:PATH`). It is `null` when the run did not note it.
- `link` may be `null`. `ended_well` is false when the engine or the checker stopped early.
- A check is `passed`, `failed` or `not done`, and `why` says so in words. The checks: `manifest`, `files`, `records`, `totals`, `chances`, `steps`, `private`, `repeated`. The manifest lists all but the first two. Whoever checks a package does them again and does not trust that list.
- `repeated` can also be `varies`: a future ended otherwise when it ran again, but not each time. It never counts as `passed`. A difference or a variation that the maker found counts for everyone.
- `level` is how far the checks reach. A reader works it out again, and a manifest whose own checks do not reach its level is refused.

| Level, lowest first | Needs |
|---|---|
| `structure` | `manifest`, `files`, `records` and `private` passed |
| `arithmetic` | Also `totals`: calculated again from the records. Whether the chances fit the run's model is the check `chances`, which can be `not done` |
| `application replayed` | `repeated`: each future with a result ran again without Virtax, with the same chance and result |
| `machine reproduced` | The same in new Virtax machines. No check gives this yet |
| `inconsistent` | No level: something is missing, changed, or contradicts itself |
| `not supported` | No level: a format that this version does not know |

- **The id of a package** is the SHA-256 of its `manifest.json`. Somebody who changes a result can also write a new manifest, so a change is only sure to be found by comparing the id with one from a place that they cannot change, such as a commit or the log of the run.
- It never holds keys, network addresses, ids of machines or points, or memory. The ledger and the logs stay out because they do.

`python3 -m evidence check FOLDER [--id ID] [-- PROGRAM]` prints `{"ok": true, "id": "...", "level": "...", "level_said": "...", "checks": {...}}`. `level` is what this check found, and `level_said` what the maker wrote (`null` in format 1). Exit code 0: no check failed. 1: one did, or varies. 2: could not check, or PROGRAM was given and could not repeat the futures.

## 7. Release decision
`python3 -m release FOLDER --policy FILE --id ID --code COMMIT [-- PROGRAM]` prints one JSON object:
```json
{"decision": "PASS", "reasons": ["..."], "id": "...", "program": "upgrade",
 "futures": {"failed": 0, "passed": 53, "unknown": 0}, "failure_rate_between": ["0", "0"], "checks": {"...": {}},
 "policy": "...", "commit": "...", "level": "arithmetic", "level_said": null,
 "checks_passed": ["manifest", "..."], "checks_failed": [], "checks_missing": ["repeated"], "means": "..."}
```
- `policy` is the SHA-256 of the policy's file, and `commit` the full id of COMMIT, which is to be released. The commit that was tested is in the package. They may differ when the files in `code` are the same.
- `level` and `level_said` are those of section 6.
- Each check is in one of the three lists. `checks_failed` has those that failed or vary. `checks_missing` has all that were not done, also when the policy does not ask for them.
- `means` is one sentence for a reader. `PASS` never means "safe in production", and the sentence says so.
- With PROGRAM, every future runs again, and `repeated` must be `passed` for a `PASS`.

| Decision | When | Exit code |
|---|---|---|
| `BLOCK` | The package is sound and shows more failures than the policy allows | 1 |
| `PASS` | Sound and complete, its id and code are the expected ones, and failures **and** unknowns together are within the policy | 0 |
| `REVIEW` | Everything else: half a run, futures that did not run `live` or that vary, a changed or missing file, other code, no id given, an error | 2 |

Only 0 may let a release go on. A damaged package gives `REVIEW`, not `BLOCK`: it shows nothing about the software.

The policy is a file in `release/`, never in the package, so a package cannot set its own bar:
```json
{"program": "upgrade", "most_failed": "0", "least_futures": 50,
 "checks": ["chances", "steps"], "code": ["shield/agent", "shield/shield.py"]}
```
`most_failed` is an exact fraction. `checks` must be `passed`, besides `manifest`, `files`, `records`, `totals` and `private`, which always must. Each path in `code` must be the same in the package and in COMMIT.
