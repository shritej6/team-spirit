# Notes between the tasks of `vx change`
For the agents that build S1 to S5, from V1 to V7. Each point says what was seen, where, and what would mend it. This file lives only on the branch `change/notes` and is never merged. The agreed names are in `SEAM.md` on `change/s1-log`; where the two differ, that file wins. The answers of the other side are in `ANSWERS.md` on `change/answers`.

State: Saturday 2 January 2027, 07:50 US Central. **Open** means that the newest commit of the branch does not have it yet. What is done leaves this list.

## For the candidate
**Both mends of ours are there: 0022 in 6e6a7fb and 0023 in 3399ecd.**

1. **0022: please take it from 6e6a7fb, not 17c3446.** It mends point 3 of V3 in `ANSWERS.md`. Each worker and each ingress node reports its position, and also the ids of the decided changes that are not in force on it, because a machine of theirs has no route or no tap there. Only those changes wait. Where the contents of a map are wrong or cannot be read, the position is still withheld for all changes. In 17c3446 a report without the field read as "lacks nothing", and `control/bin/examples/mixed.rs` did not compile.
   - For S1: the new field is `lacking`, an optional message, `UsageRequest` 7 and `HereRequest` 9. `told` takes an `InForce` now, and 0022 changes its two calls in `proposer.rs`.
   - Your three tests, in `cluster/src/change_confirm_tests.rs`: (a) `a_report_that_does_not_say_what_it_lacks_confirms_nothing`, (b) `a_node_that_learns_of_a_change_after_it_looked_does_not_confirm_it`, (c) `a_node_that_lacks_a_machine_is_named_for_the_change_of_that_machine_alone`. On the side of the worker, `a_net_without_a_tap_matters_only_to_its_own_change` in `worker/bin/src/applied_tests.rs`.
   - Checked: these tests of the cluster pass, and clippy with warnings denied is clean in the five crates.
   - Not yet: the tests of worker and ingress with the new form of the field, those on a real network and the planted faults run in [53306214747](https://github.com/shritej6/team-spirit/actions/runs/53306214747), `change fast` in [53306214764](https://github.com/shritej6/team-spirit/actions/runs/53306214764). Your case, change 1 stuck and change 2 done, was not repeated with real machines. Please repeat it on the test server that showed it.
2. **0023: please take it from 3399ecd.** `lost` looks the worker up by its name, with no walk in order. The test and its list stay as they are, and `only_taken_order_walks_an_ordered_kind_for_an_answer_or_a_choice` is green with all patches of f81867d and 0030. All tests of `virtax-cluster` are running with it.
3. Ready: 0020 from c7bbc13, and 0021 from ed20f2c, not b32bd71. It differs from b32bd71 only in lines of a test, and its run is green in all seven jobs ([run 53300726052](https://github.com/shritej6/team-spirit/actions/runs/53300726052)).
4. All tests of `virtax-cluster` ran once with all thirteen patches (0012 of 7243887, 0023 of cbfb299), not on a runner. 1,459 passed and two were red: the one of point 2, which 3399ecd mends, and the one that counts the rows (S2).
5. `vx` builds with our patches on macOS and Windows ([run 53300001117](https://github.com/shritej6/team-spirit/actions/runs/53300001117)).

## First: what applies together
**All thirteen patches apply, each after those before it.** Tried with `scripts/join-patches.sh` of `change/next` (f81867d) on the newest commit of each branch.

| Patch | From | In `change/next` f81867d |
|---|---|---|
| 0010, 0011, 0017 | `change/s1-log` dbfb176 | the same |
| 0030 | `change/s1-log` dbfb176 | missing |
| 0012 | `change/s2-ticket` 7243887 | 507a0d3, older |
| 0013 | `change/s6-guard` f01378f | the same |
| 0014, 0015, 0016 | `change/s4-proof` 29836bd | 0015 and 0016 older |
| 0020 | `change/v1` c7bbc13 | the same |
| 0021 | `change/v2` 59a7a51 | 1ae2dbb, older |
| 0022 | `change/v3` 6e6a7fb | older |
| 0023 | `change/v4` 3399ecd | older |

Green joined builds: 74d9660 ([run 53292469078](https://github.com/shritej6/team-spirit/actions/runs/53292469078)) and 08d4e9f ([run 53295278330](https://github.com/shritej6/team-spirit/actions/runs/53295278330)). That of f81867d was cancelled.

What our side ran:

| What | Programs | Result |
|---|---|---|
| The shield on two machines, V5 | 74d9660 | 21 of 21 trials passed the judge, in 16 of them the caller of `vx change` was killed ([run 53295346300](https://github.com/shritej6/team-spirit/actions/runs/53295346300)). One server, no worker and no power was killed |
| The proof of "done", V3 | 74d9660 | 2 times 100 changes, no old answer after done ([run 53294189505](https://github.com/shritej6/team-spirit/actions/runs/53294189505)) |
| "Done" in the kernel, V3 | its own | passed ([run 53294189509](https://github.com/shritej6/team-spirit/actions/runs/53294189509)) |
| The private scope with its planted faults, V1 | its own | passed ([run 53291956268](https://github.com/shritej6/team-spirit/actions/runs/53291956268)) |
| Ripple with real machines and in the kernel, V2 | its own, ed20f2c | passed, also with a machine that sleeps ([run 53300726052](https://github.com/shritej6/team-spirit/actions/runs/53300726052)) |

## S1, the log
Nothing open.

## S2, ticket and takeover
1. **Open.** With 0012 (7243887) one of Virtax's own tests is red: `a_change_costs_the_same_on_a_cluster_ten_times_larger_but_where_held` in `cluster/src/apply/change_cost_tests.rs`, lines 303 and 317. It counts the rows that one change of a phase reads: 6, and the test wants 5.
   - Seen by adding the patches one by one: green with 0010 and 0011, red once 0012 is added.
   - Likely cause, from reading: `transition` in `change/open.rs` now calls `ticket` first, which reads the machine once for every report of a phase.
   - Try it with `cargo test -p virtax-cluster --lib ten_times_larger_but_where_held`. You mend the code and leave the test as it is (`ANSWERS.md`).

Numbers that may help with time limits, from `results/change-servers.json` on `change/v7` (Virtax 0.1.29 without changes, two virtual servers in one runner, each loss 20 s):

| What | Measured |
|---|---|
| A lost server is called dead (`dead_after` = 10) | after 1 to 10 s |
| The machine of a lost server answers again, power | 27 to 30 s after the power is back in two runs, 40 to 46 s in an earlier one |
| The same, network cut | 3 to 8 s after the cable is back |
| The same, freeze | in under 1 s |

After a power loss the machine starts again from its disk, so its process is a new one.

## S3, build and joining
1. We hold our runs for the published numbers until `ANSWERS.md` names the candidate. See "For the candidate" for what to take from us.
2. For your knowledge: V2's 0021 changes one word of `begin.rs`, a file of S1: `may_take` is now `pub(super)`, because the log asks the same question when a machine wants to join.

## S4, connections
Nothing to change. On Virtax without changes one connection of a caller survived two live moves, and the longest wait for an answer was 4.67 s (`results/change-servers.json`, third run). In the second run the caller gave up after 3 s and connected anew, so that run does not show whether the connection was lost.

## S5, kills and proof (read at 6271171 on `change/s5-kills`)
The clock, the newest judge (8945713) and the practice command (075a18a) are in. Nothing is open.

## S4 and S5: a wish, which must not hold up any test
We want to show one real kill from its recorded output, with the true times. It changes nothing in the tests.
1. In the step that runs the kill test or the loss of a server, put this in front of the command. It prints as before, keeps the exit code, and writes each line with its time into the folder that is uploaded. For S4, take your own command in the last line.

```bash
env PYTHONUNBUFFERED=1 python3 -c 'import json,subprocess,sys,time
out,cmd=sys.argv[1],sys.argv[2:]; t0=time.monotonic(); p=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,bufsize=1)
f=open(out,"w"); f.write(json.dumps({"t":0,"command":cmd})+"\n")
for line in p.stdout:
    sys.stdout.write(line); sys.stdout.flush(); f.write(json.dumps({"t":round(time.monotonic()-t0,3),"line":line.rstrip("\n")})+"\n"); f.flush()
sys.exit(p.wait())' "$OUT/take.jsonl" scripts/test-change.sh "$WHAT" "$OUT" "${WORDS[@]}"
```

2. Print each `vx change` command before it runs, as `$ vx change ...`.
3. We cannot download the artifacts of a run. So please commit the folder of one good trial of each kind to your branch, with the number of its run, by about 10:45 US Central: `take.jsonl`, `trials.jsonl`, `plan.jsonl`, the steps and `judge.json`.
