# What a copy of several machines guarantees

Can machines that send each other messages be copied together, so that no message is lost or doubled? **Yes, if the messages go through the engine.** In 126 group saves with 843 messages under way there was no fault. **But it is not one atomic snapshot of all machines.** Virtax saves one machine at a time, and the saves of a group are milliseconds to more than a second apart. What holds is that the saved machines agree on every message that went through the engine.

## How a group is saved
1. A machine asks a random question. The engine writes in its ledger that this group is being saved. From then on it answers no machine of the group.
2. It asks for the save of every machine at once. They end in any order. A machine can go on computing meanwhile, but it can send and hear nothing.
3. When all are saved, one step in the ledger records the saves, the messages under way and the shared quantum register (simulated).
4. The machines themselves go on with the likeliest answer. Each other answer gets a new group, started from the same saves and given the same messages.

The programs need not know of this. But they must send their messages with `SEND` and `RECEIVE` of `/dev/qpu0` ([interfaces](INTERFACES.md)).

## What is guaranteed, and what is not
| Question | Answer | Shown by |
|---|---|---|
| Messages under way through the engine | Each arrives once, in order, in every copy | 126 group saves with 843 messages under way: 0 lost, doubled, reordered or impossible |
| One moment for all machines? | **No.** In the normal runs all three saves were done within 78 to 97 ms (medians of two runs), 988 ms at most | `saves_ms` of each save. These are the times of the calls: an upper limit |
| Does the time between the saves matter? | Not for these messages. With the saves half a second apart the counts are still 0 | runs `apart` |
| Do all copies of one save begin equal? | Yes, as far as the programs' logs show: the same past up to the same entry. It is not a comparison of whole memories. One of the worlds is the saved machines themselves, going on: they are no copy | 126 of 126 saves, three copies each |
| Connections over a network between the machines | **Not supported.** The engine gives a copy no network, so Virtax refuses to start it. Those worlds stay unknown | run `network`: 3 of 3 refused |
| Connections inside one machine | They belong to that machine's own save | [same state](../results/README.md) |
| Clocks, a shared disk, services outside the group | **Not covered.** The engine does not hold them | not tested |
| Machines of one group on different servers | The same steps, but this test ran on one server | not tested |

## When something fails
| What happens | What the engine does | Tested |
|---|---|---|
| One machine cannot be saved | The group stays held, and the missing save is tried again. If it never works, the world ends as unknown, never as passed | simulated; real, in run `failing` |
| One machine of a copy does not start | The world is tried three times in all, and the machines that did start are used again. Until all are there, none is answered. After that it is unknown | simulated; real, in run `failing` |
| One machine of a copy dies | The group says nothing more, is removed after `--world-seconds`, and starts again from the same saves. The first group has no save to go back to: it is unknown (read in the code, not tested) | simulated |
| The engine is killed | The ledger still says which group is held. The next engine finds the saves by their names and goes on | simulated; real, 15 kills in run `killed` |
| Too little room for two groups that start at once | They run one after the other. A group that is too large for the room is given up and stays unknown. This test found the fault that each group kept its started machines and waited for the other; it is fixed | simulated |

## How it was tested
Two machines keep about 8 messages going between them: 6 to 8 were under way at each group save in the clean runs. A third has the group copied three times in each history, each time with four answers: 21 group saves and 64 worlds in a run. Each message has a number and the time at which it was made. A message that was received, but is not in its sender's log with that time, is impossible: it came from a past that this sender does not have. At the end one machine compares both logs.

**The planted fault is seen.** With an engine that goes on answering between the saves, half a second apart, 63 of the 64 worlds had faults: 4,415 messages lost, 3,095 doubled, 337 reordered and 4,423 impossible. The one without a fault is the three first machines, which were never started from a save.

All real machines were nested, on GitHub runners ([run](https://github.com/shritej6/team-spirit/actions/runs/53128961399)). Results: [totals](../results/group.json), [each group save](../results/group-copies.jsonl) with its machines, times and order, [both logs of each world](../results/group-logs.jsonl.gz). In the run with the planted fault, the logs of 15 worlds were too long to keep: for these there are only the counts.

```
python3 -m unittest discover -s demo/group/tests               # simulated, one minute
scripts/test-group.sh built/qpu.ko group held-1 unheld-1       # real machines, x86-64 server only
```
