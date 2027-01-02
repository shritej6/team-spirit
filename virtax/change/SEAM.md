# The seam: shared names of one change of several machines
Status: **the names are final. The first compile on a runner is under way, so small repairs of the patch may follow.** From now on names change only by adding.

Apply: Virtax v0.1.29 (`scripts/fetch-virtax.sh DIR`), then `git apply --index virtax/patches/*.patch virtax/change/0010-seams.patch`. Your own patch is the difference from there, as `virtax/change/00NN-name.patch`.
Every stub refuses with `NotBuilt` or says "nothing known". None pretends to work.

## Messages (`cluster/proto/virtax/cluster/change.proto`, package `virtax.cluster`)
| `Change.change` entry | No. | Fields |
|---|---|---|
| `BeginChange begin_change` | 125 | id, made, machines, ripple, limit_ms, most, key |
| `JoinChange join_change` | 126 | id, machine, asked_by (id of the copy), address |
| `CopyChange copy_change` | 127 | id, machine, copy, point, captured, disks, made |
| `CommitChange commit_change` | 128 | id, membership |
| `AbortChange abort_change` | 129 | id, why |
| `OpenMember open_member` | 130 | id, machine, on, token |
| `TakeOver take_over` | 131 | id, machine, from, lives {disk, live}, why |
| `EndChange end_change` | 132 | id |

- State: `State.changes = 70`, rows `WholeChange` {id, made, state, members, membership, ripple, limit_ms, most, key, scope, asked, why}. Rust: `state.table::<virtax_cluster::state::Changes>()`.
- `ChangeMember` {machine, copy, point, asked_by, address, held, opened, takeovers}. `ChangeState`: HOLDING, OPEN, CLOSING, COMMITTED, ABORTED, DONE.
- Machine (`Placed`): `change = 22` (id of its change, on the machine and on its copy), `opening = 23` (`Opening` {change, connections_from, by, token, tries}).
- Report: `Reported.Wanted wanted = 29` {scope, address, from (id of the copy)}. The log keeps it in `WholeChange.asked`; the control loop reads it there and proposes `JoinChange`.
- Position in force: `UsageRequest.confirmed = 6` (workers), `HereRequest.confirmed = 8` (ingress).
- Answers: all entries answer `WholeChange`, except `OpenMember` and `TakeOver`, which answer `Placed`.
- Refusals: `NoSuchChange`, `MachineInChange`, `ChangeDecided`, `MembershipMoved`, `ChangeFull`, `ChangeNotReady`, `NotYours`, `AlreadyOpened`, `NotBuilt`.
- Control API: `control/api/proto/virtax/control/change.proto`, service `virtax.control.change.Change`: Begin, Get, Commit, Abort, answer `ChangeSeen` {change, done, silent}. Its fields are being matched to the practice command and may still grow.
- Log rules: 17 (`rules::seventeenth(state)`). Below it every entry is refused as an unknown one.

## Files and owners
Shared files (`apply.rs`, `work.rs`, `lib.rs`, `main.rs`, protos, `rules.rs`) change only in the seam. Ask S1 for a line there.
| File | Rust names | Owner |
|---|---|---|
| `cluster/src/apply/change.rs` | `PRIVATE_SCOPES`, `is_private(scope)`, `MOST_MACHINES`, `change_at(state, id)` | S1 |
| `cluster/src/apply/change/{begin,copy,commit,abort,end,safe,swap,settle}.rs` | `safe(state, machine)`, `swap(state, original, copy)`, `release(state, machine)` | S1 |
| `cluster/src/apply/change/{open,takeover}.rs` | `open`, `transition`, `stayed`, `opened_all(state, id)`, `take_over` | S2 |
| `cluster/src/apply/change/lock.rs` | `check(state, &change)`, called before every entry | S6 |
| `cluster/src/apply/change/join.rs` | `join(state, JoinChange)`, `wanted(state, &Wanted, by)` | V2 |
| `cluster/src/change_confirm.rs` | `must_confirm(state, id)`, `Confirmed::{told, of}`; control reads `cluster.confirmed().of(node)` | V3 |
| `cluster/src/apply/{place,fabric}.rs`, `worker/bin/src/{net,dns}.rs` | no stub: a net of a copy has `NetDevice.scope = WholeChange.scope`; ask `change::is_private` | V1 |
| `worker/network/src/wanted.rs` | `Network::wanted(&mut self) -> Result<Vec<Wanted>, Error>` | V2 |
| `worker/bin/src/ripple.rs` | empty; its module line is there | V2 |
| `worker/network/src/holds.rs` | `Network::holds(&self, &Routes) -> Result<Holds, Error>` | V3 |
| `worker/bin/src/applied.rs` | `confirmed() -> Option<u64>`, sent with every usage report | V3 |
| `ingress/bin/src/cluster.rs` | `confirmed() -> Option<u64>`, sent with every report | V3 |
| `control/bin/src/change.rs`, `change_loop.rs`, `cli/src/change.rs` | the service, `run(api, stop)`, the `vx change` commands | V4 |
| `control/bin/src/change_watch.rs`, `worker/bin/src/work/change.rs` | `watch(api, stop)` | S2 |

A `limit_ms` is data: the leader's loop measures it and proposes `AbortChange`. Apply reads no clock.
`begin` with a key that the record has answers that change again, in the state it is in now.
