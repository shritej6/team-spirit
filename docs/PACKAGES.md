# Ubuntu's own update, stopped halfway

**Result: no real case was found where the two fates differ.** A killed update and a power cut left the same verdict at each instant that was held. What they leave on the disk is not the same. In the normal update, files that dpkg had not finished yet were empty at 7 of 66 steps after a kill. After a power cut they were empty at none (saved at once) or at 14 (saved after 8 s). None of these had a final name. nginx served its customers and started again each time. But at a few instants the owner meets a server that the three usual repair commands do not repair, after a kill and after a power cut alike. dpkg itself names the way out: install the marked package again by its name. That worked each time it was tried.

Everybody who runs a web server updates its packages. What does the owner meet if that update is killed, or if the power goes, in the middle? Here `apt` installs newer libc, OpenSSL and nginx packages on a running nginx with customers. Nothing in `apt`, `dpkg` or the packages is changed.

The update is held just before one of its steps. Virtax saves the machine's memory and disk of that instant. Three machines start from it:

- **Kill:** with its memory. `apt` and all that it started are killed.
- **Power cut:** from a copy of the disk alone. What Linux had not yet written is lost.
- **Goes on:** with its memory. The update runs to its end.

Each step is saved twice: as soon as it is reached, and after it was held for 8 seconds. By then Linux has put a part of the writes on the disk. From the second save, only the kill and the power cut are tried.

## What was tried
- **The server:** Ubuntu 24.04 with the versions that it came out with, updated to the packages of the day of the run ([versions](../results/packages.txt)). One file system, ext4.
- **A step** is a system call that changes the disk, or that waits for the disk. A row of writes to one file is one step. Steps on logs and in memory folders do not count.
- **Which steps:** all steps on files that nginx needs to start (nginx, libc, its loader, both OpenSSL libraries, the loader's list, nginx's settings), and then others at equal distances from the first to the last, if the number that was asked for leaves room. `demo/packages/points.py` is the rule.
- **A second change:** the owner adds a module to the running nginx (`libnginx-mod-stream`, from Ubuntu). nginx loads its file at each start. An update gives new words to files that exist. This one makes files with new names. apt also brings nginx to the newest version, and leaves libc and OpenSSL as they are.
- **Two settings of dpkg**, for each of the two changes:
  - `apt`: dpkg as a normal Ubuntu server has it.
  - `unsafe`: with the setting `force-unsafe-io`, which Ubuntu's own container image has. A machine that is made from that image has it too. dpkg's manual says that it can lose data. So damage there is what the manual warns of ("causing zero-length files on abrupt system crashes"), not a fault of dpkg.
- **Customers:** open connections on both worker processes, 8 new customers for each look, and one download that had begun.

## The rules
Written and committed before the first full run. They are `demo/packages/judge.py`. A machine fails if one of these is true:

1. A customer from before gets nothing, also after connecting again. Or a new customer does not get the right page. Or the download is cut off or wrong.
2. nginx does not start again, or then serves a wrong page.
3. nginx does not start after the two usual repair commands: `dpkg --configure -a`, and then `apt-get -f install` if something is still open.
4. The update cannot be run again to its end. Or dpkg still reports a problem then, or a file is not as its package says, or has the words of neither version.

These are notes, which are counted, and not failures: an unfinished package, because dpkg's manual says that this can be so; and a repair that needs more than the two commands, if running the update again completes it. A machine without a verdict is "unknown", and never passed.

Four short tries came before, to find errors of the test itself ([1](https://github.com/shritej6/team-spirit/actions/runs/53151084701), [2](https://github.com/shritej6/team-spirit/actions/runs/53153100470), [3](https://github.com/shritej6/team-spirit/actions/runs/53154095738), [4](https://github.com/shritej6/team-spirit/actions/runs/53155044838)). They changed this: nginx starts by its full path, as on Ubuntu; the old packages are now in `apt`'s folder too, as a server with a network would fetch them, and the package of nginx may replace the nginx that runs, as on a server with systemd. Before that, `apt-get -f install` could not finish in this machine, which an owner would not see.

## What we expected
Points 1 to 6 were written before the first full run, and point 7 after it, before the second.

1. **Normal dpkg:** no machine fails, neither after a kill nor after a power cut. dpkg waits for the disk before it gives a file its final name.
2. In many machines dpkg reports an unfinished package. At first we expected that the two usual commands repair each. The tries showed that they do not while libc or OpenSSL is unpacked, and that running the update again does. So rule 3 was made less strict before the full run: it had counted this as a failure. We now expect it for kills and for power cuts alike, and also in a machine with a network.
3. **`force-unsafe-io`:** some power cuts at 8 seconds leave empty or damaged files that the kill from the same instant does not have. We do not know if nginx still starts.
4. When nginx is replaced, it closes idle connections. Those customers connect again and are served. This is normal.
5. **Planted faults are found:** half-written settings of nginx (runs on, does not start again), a half-written page, and a half-written package list of dpkg (no repair works).
6. **The control**, a finished update and a normal stop and start, passes.
7. **The module, added after the first full run.** That run found no torn file with `force-unsafe-io`, against point 3. We think the reason is ext4: it writes a file out when it gets the name of an older file. A file with a new name has no such help. So we expect: with dpkg's normal setting no machine fails. With `force-unsafe-io`, some power cuts leave the module's file empty and nginx does not start, and the kill from the same instant passes. dpkg then reports nothing.

## What we found
The second full run is complete: 904 machines, none unknown, none tried again ([run](https://github.com/shritej6/team-spirit/actions/runs/53166414022), [summary](../results/packages.json), [each machine](../results/packages-machines.jsonl.gz)).

| Change | Steps in all | Steps held | Kill and power cut both pass | Both fail | Only one fails |
|---|---|---|---|---|---|
| Update, normal dpkg | 5,498 | 66 | 60 | 6 | 0 |
| Update, `force-unsafe-io` | 4,805 | 50 | 44 | 6 | 0 |
| Module, normal dpkg | 1,051 | 33 | 32 | 1 | 0 |
| Module, `force-unsafe-io` | 998 | 25 | 24 | 1 | 0 |

The numbers are the same for both saves of a step. All 174 machines in which the change went on to its end passed.

**What an owner meets** after the normal update was stopped, in 66 kills and in 66 power cuts of the first save, with the same numbers for both:
- nginx serves, and starts again: 66.
- dpkg reports an unfinished package: 64.
- `dpkg --configure -a` is not enough: 54. `apt-get -f install` is not enough either: 39.
- Running the update again completes it: 60.
- It does not: 6. `apt-get install --reinstall` with the marked package's name, and then the update, completes these 6.

**The 14 instants that fail** (6, 6, 1 and 1) are all of one kind. dpkg has put the new files of a package in place and is removing its copies of the old ones (names that end in `.dpkg-tmp`). In the normal update, 345 of the 5,498 steps are such removals. The package is then marked "reinstall required". It was libc, OpenSSL's library or nginx. The repair commands and the update then stop with an error, and dpkg says that the package should be reinstalled. So this is a state that dpkg knows and names, not a hidden fault. The machine looks healthy from outside: nginx serves and starts.

**With a network** ([each line](../results/packages-network.jsonl)) the result is the same. This is a plain container, in which the update was killed before three steps. At the step before the files are put in place, running the update again was enough. At the two removals only the reinstall was.

| What we expected | What we found |
|---|---|
| 1. Normal dpkg: no machine fails | **Wrong.** 7 of 99 instants fail rule 4. No file was torn or lost |
| 2. The two commands are often not enough, running the update again is | True for 60 of 66 instants of the normal update. **Wrong** for the other 6 |
| 3. `force-unsafe-io`: some power cuts leave empty or damaged files | **Wrong.** None had a final name. Empty files were only ones that dpkg had not yet given their final name |
| 4. Idle customers connect again when nginx is replaced | True. In each of the 174 that went on, all 20 connected again and were served |
| 5. The three planted faults are found | True. And each of them shows a difference between the fates, so the test can see one: from the first save, the kill fails and the power cut passes |
| 6. The control passes | True, for each of the four changes |
| 7. The module's file is empty after some power cuts with `force-unsafe-io` | **Wrong.** It was whole |

Why was nothing lost with `force-unsafe-io`? Our reading, which we did not test on its own: dpkg still tells Linux to begin writing each file (`sync_file_range`, "begin to sync" in our lists), and only leaves out the wait. So the time in which a file can be lost is short. The manual's warning stays right, and this test does not show that the setting is safe.

**The first full run is not complete** ([run](https://github.com/shritej6/team-spirit/actions/runs/53155959874), [summary](../results/packages-first.json), [each machine](../results/packages-machines-first.jsonl.gz)). One of its four parts had a slow runner and was stopped at the limit of 40 minutes. One step was never reached, because `apt` drew a temporary name that our program did not know as one: 6 machines are unknown. It held more steps of the update: 108 with normal dpkg (99 both pass, 8 both fail, 1 unknown) and 66 of 72 with `force-unsafe-io` (59 and 7). All these failures are of the same kind, and again no instant differs. A run between the two ([run](https://github.com/shritej6/team-spirit/actions/runs/53162087231)) was stopped: an error in our own new code made each machine of its finished part unknown.

Count again from the raw file:

```
python3 - <<'END'
import collections, gzip, json
fates = collections.defaultdict(dict)
for line in gzip.open("results/packages-machines.jsonl.gz"):
    row = json.loads(line)
    fates[row["how"], row["age"], row["number"]][row["fate"]] = row["state"]
print(*sorted(collections.Counter((how, age, there["kill"], there["power"])
      for (how, age, _), there in fates.items() if "kill" in there).items()), sep="\n")
END
```

## Limits
- One computer type: GitHub's runners, on which our machines are nested. One file system (ext4), one Ubuntu, one update.
- **Not each step was held.** In the second run almost only steps on files that nginx needs: 4 others in the normal update, none in the other three changes. The first run held 46 others in the normal update. For the module, no step after it was switched on was held. No later step in the list writes to its file.
- One state of the disk for each save, not each order of writes. What was already on its way to the disk is kept. A row of writes is one step. A save came at most 1.1 seconds after its step was reached.
- No systemd in the machine: nginx starts by its command. The customers are in the same machine. The machine has no network, so the packages are in `apt`'s folder.
- The share of failing steps is not a chance: we did not measure how long an update stays in that state.

## Run it
`scripts/test-packages.sh DIRECTORY HOW:MOST...` on Linux with KVM, or the workflow `packages.yml`. Then `python3 demo/packages/together.py DIRECTORY` judges all machines together.
