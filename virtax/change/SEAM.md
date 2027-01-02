# The seam: shared names of one change of several machines
Status: **the names are final** and change only by adding. The log crate compiled and passed the lints with the first version of this patch. The state of all other programs is in the newest run of the workflow `change log` on this branch.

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
| `OpenMember open_member` | 130 | id, machine, on, token, turn (`Opening.tries` at the moment the worker took the state) |
| `TakeOver take_over` | 131 | id, machine, from, lives {disk, live}, why |
| `EndChange end_change` | 132 | id |

- State: `State.changes = 70`, rows `WholeChange` {id, made, state, members, membership, ripple, limit_ms, most, key, scope, asked, why, ended}. Rust: `state.table::<virtax_cluster::state::Changes>()`.
- `ChangeMember` {machine, copy, point, asked_by, address, held, opened, takeovers, memory_lost, room_on}. `ChangeState`: HOLDING, OPEN, CLOSING, COMMITTED, ABORTED, DONE.
- Machine (`Placed`): `change = 22` (id of its change, on the machine and on its copy), `opening = 23` (`Opening` {change, connections_from, by, token, tries}).
- Report: `Reported.Wanted wanted = 29` {scope, address, from (id of the copy)}. The log keeps it in `WholeChange.asked`; the control loop reads it there and proposes `JoinChange`.
- Position in force: `UsageRequest.confirmed = 6` (workers), `HereRequest.confirmed = 8` (ingress).
- Answers: all entries answer `WholeChange`, except `OpenMember` and `TakeOver`, which answer `Placed`.
- Refusals: `NoSuchChange`, `MachineInChange`, `ChangeDecided`, `MembershipMoved`, `ChangeFull`, `ChangeNotReady`, `NotYours`, `AlreadyOpened`, `NotBuilt`.
- Control API: `control/api/proto/virtax/control/change.proto` belongs to V4, whose patch `0023-vx` changes it. This patch has only its first version and leaves it alone from now on.
- Log rules: 17 (`rules::seventeenth(state)`). Below it every entry is refused as an unknown one.

## Lines for the command and the service
In this patch: `control/api/build.rs`, `control/api/src/lib.rs`, `client/src/lib.rs` (`change`), `control/bin/src/main.rs` (modules, `ChangeServer`, `change_loop::run`, `change_watch::watch`), `control/bin/src/given.rs` (`Given` for the four requests), `cli/src/main.rs` (`Change`). The service, the loop and the command are empty: they refuse and say that this part is not built.

## What the row promises (the code is in `0011-log.patch`)
- `held` is set only when the original is safe: whole in the pool AND let go by its worker. `opened` is set only when a ticket is won.
- `open` comes only when `held` is set for ALL members and each has its copy. **When a machine joins later, the state goes back to `holding`** until the new member is held and has its copy too.
- `join::wanted` notes an address in `asked` in every state before the decision, and cancels the change where it must. `commit` is refused, and nothing is decided, while `join::missing(state, &change)` gives an address: one that a machine outside of the change has. An address that no machine has blocks nothing.
- `why` is never empty in a change that was given up, in whatever way, and stays. It is empty in one that was committed. One given up stays `aborted` when it ends, with `ended` true; a committed one becomes `done`.
- Room: `ChangeMember.room_on` names the worker that keeps memory free for a member while neither the machine nor its copy has any (`change::room::reserved(state, worker)`, counted in `place.rs`). `begin` refuses a machine when the pool has no room for its two saves.
- After the decision or an abort, a machine leaves the change (its `change` is taken away) in the entry in which it runs again. So a lost server keeps only its own machines locked. `opened_all` counts a machine that left.
- The private number of a change is never one that a network or a net of a machine has, also one from before rules 17.
- A `commit` with another `membership` is refused in every state but `aborted`, also while the change closes.
- `ended` after an abort does not wait for a lost server: its machine, and its copy, are cleared in the entry in which that server lets go of them.
- After an abort, too, a machine waits for its ticket (`opening`). It gets it in the entry that makes it safe; until then it stays wanted Hibernated.
- `ended`: nothing is left to do for the machines on living servers. A machine of a change given up, on a lost server, stays in the change until it runs again.
- For V2: `begin::hold(state, id, machine)` does all checks of one machine, puts the change on it and has it hibernated. `begin::take_in(state, id, machine, Some((copy, address)))` checks the state and `most`, calls `hold` and adds the member. Both bodies are in `0011-log.patch`; in the seam `hold` is a stub. `join::missing` has a body here, which V2 may replace.

## Taken from the lists of V1, V2 and V3
| Wish | Where |
|---|---|
| V1: a worker without a fabric runs copies (`connected_net` in `worker/bin/src/work.rs`) | in this patch |
| V1: `fabric::not_private(state, evpn)?;` as the first line of the arm `Some(evpn)` of `create_network` in `cluster/src/apply.rs` | V1 carries the line in `0020`, together with the function |
| V2: `begin::hold`, `join::missing` | in this patch, see above |
| V2: lines in `worker/bin/src/main.rs` and `work.rs` | V2 carries them in `0021` |
| V3: `route()`, `to_confirm`, `measure()`, `View`, `serve()`, `mod holds;` | V3 carries them in `0022` |
| `cli/tests/machine.rs`, `cargo fmt` | mended in this patch |

`0017-copy-disk.patch` is one test on top of `0013-lock.patch`: nobody can plug a disk into a copy, as the end of the change removes every disk of a copy.

## Files and owners
Shared files (`apply.rs`, `work.rs`, `lib.rs`, `main.rs`, protos, `rules.rs`) change only in the seam. Ask S1 for a line there.
| File | Rust names | Owner |
|---|---|---|
| `cluster/src/apply/change.rs` | `PRIVATE_SCOPES`, `is_private(scope)`, `MOST_MACHINES`, `change_at(state, id)` | S1 |
| `cluster/src/apply/change/{begin,copy,commit,abort,end,safe,swap,settle}.rs` | `safe(state, machine)`, `swap(state, original, copy)`, `release(state, machine)` | S1 |
| `cluster/src/apply/change/{open,takeover,steps}.rs` | `open`, `transition`, `stayed`, `opened_all(state, id)`, `take_over` | S2 |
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
