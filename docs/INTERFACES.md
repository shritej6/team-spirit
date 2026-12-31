# Interfaces

Version 0. The two halves depend on this file, not on each other's code. A change here needs both reviewers.

## 1. Software to device: `/dev/qpu0`
One request at a time for each open file.

| Command | Input | Output |
|---|---|---|
| `RESET` | number of qubits, up to 12 | - |
| `GATE` | gate (`H X Y Z S T CX`), one or two qubits | - |
| `MEASURE` | qubit | 0 or 1. **May split** |
| `DRAW` | name of an error model | list of errors that happened. **May split** |
| `VERDICT` | `pass` or `fail`, short note | - |

Errors use normal Linux codes: `EINVAL` for a bad request, `EIO` when the engine cannot be reached. A request is never answered with a guess.

## 2. Device to engine
A Unix socket on the host. Each message is a 4-byte little-endian length, then JSON of up to 1 MiB.

| Message | Fields |
|---|---|
| `ask` | `world`, `seq`, `kind`, `outcomes` or `model` |
| `resumed` | `world`, `seq`: "I am a copy, stopped at this request" |
| `answer` | `world` (the new one), `seq`, `value` |
| `verdict` | `world`, `result`, `note` |

`world` and `seq` make every message safe to send again.

## 3. World record
```json
{"world": "root:0.1", "parent": "root:0", "answer": "1", "p": "1/2", "state": "passed", "note": ""}
```
- `p` is the probability of this answer after its parent, as an exact fraction in text.
- A world's own probability is the product along its path.
- `state` is `planned`, `running`, `passed`, `failed` or `unstable`.
- `(parent, answer)` is unique.

The checker reads an export with one such record on each line. It shares no code with the engine.

## 4. Upgrade plan
```json
{"target": {"process": "nginx", "library": "libssl.so.3", "version": "3.0.13"},
 "groups": ["X25519MLKEM768", "X25519"], "method": "twin-context"}
```
Unknown fields, groups or methods are refused. A plan holds data only, never commands.

## 5. Shield agent
| Command | Reply |
|---|---|
| `status` | `old` or `new`, and open connections |
| `apply` | `new`, or an error with the state still `old` |
| `undo` | `old` |

Each command can be sent again without harm.
