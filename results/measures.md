## Is a copy cheaper than a new start for nginx? No
**For our nginx upgrade, plain Linux processes started again for each future are faster than copies.** They needed 20 s where copies needed 32 s (53 futures, medians of three runs). They also needed less processor time and no disk. nginx with 20 customers is ready again in about 0.3 s, and that is too little to save.

We measured three ways to run the same futures, with the same checks, on the same GitHub runner with 4 CPUs (nested):
- **Plain processes:** each future starts nginx, connects its customers, then kills the upgrade and checks. Each has its own network, files and process numbers on ordinary Linux, so many run at once. No container engine, and nothing is written to disk.
- **Copies:** one Virtax machine starts nginx and connects the customers once. Each future is a copy of it. The time includes the start of that machine.
- **Fresh machines:** a new Virtax machine from the same disk for each future.

Each way ran at several settings, in three runs on three different runners, in a turning order. The table has the setting with the lowest median time.

| Upgrade | Way | Best at once | Time, median (range) | Processor time | Memory added, peak | Disk added, peak |
|---|---|---|---|---|---|---|
| Shield now, 53 futures | **Plain** | 8 | **20.3 s** (19.5 to 28.7) | 81 s | 344 MB | 0 |
| | Copies | 4 | 31.8 s (22.2 to 41.7) | 112 s | 388 MB | 279 MB |
| | Fresh machines | 8 | 43.2 s (41.1 to 59.9) | 171 s | 1,344 MB | 283 MB |
| Older shield, 95 futures | **Plain** | 4 | **35.8 s** (34.4 to 50.7) | 139 s | 233 MB | 8 MB |
| | Copies | 4 | 50.2 s (34.2 to 65.6) | 186 s | 418 MB | 276 MB |
| | Fresh machines | 8 | 74.0 s (70.3 to 100.6) | 294 s | 1,417 MB | 269 MB |
| Planted fault, 6 futures | **Plain** | 8 | **1.9 s** (1.9 to 2.6) | 7 s | 217 MB | 0 |
| | Copies | 16 | 5.8 s (4.2 to 6.2) | 12 s | 331 MB | 270 MB |
| | Fresh machines | 8 | 4.7 s (4.2 to 6.0) | 17 s | 956 MB | 270 MB |

The ranges are wide because the runners had different processors. On each runner by itself, plain was faster for the shield of now: 19.5 against 22.2 s, 20.3 against 31.8 s, and 28.7 against 41.7 s. The closest result was the older shield on the first runner, the only one with an Intel processor: 34.4 against 34.2 s, a tie. There, copies one at a time also used less processor time than plain at any setting. Copies did beat fresh machines, except with 6 futures.

[All measurements](https://github.com/shritej6/team-spirit/actions/runs/53118313607), `scripts/test-nginx-start.sh`. [Medians and ranges](measures.json), [one line for each measurement](measures.jsonl), [one line for each future](measures-futures.jsonl.gz).

### Did every way give the same verdict?
**In 153 of 154 futures, yes, in all 48 measurements of each. In one, no.** It is step 30 of the older, faulty shield, killed just after it changed the registers of nginx's main process. It failed in 47 measurements and passed in one, and that one was with plain processes.

So we ran that future 2,400 more times, only as plain processes, half of them before Virtax was on the host ([run](https://github.com/shritej6/team-spirit/actions/runs/53123396069), [lines](measures-again.jsonl.gz)). nginx survived in 25: 12 before Virtax was installed, and 13 after. It is chance inside the faulty shield, and not a difference between the ways. It also means that "33 of 95 failed" holds for most runs, but not for every run. The shield of now passed all its 53 futures in all 48 measurements.

### Where the time of a future goes
Median seconds for the shield of now, two at a time:

| Part | Plain | Copy | Fresh machine |
|---|---|---|---|
| Get a machine: copy the disk, start, wake up | | 0.14 | 0.92 |
| Start nginx, connect the customers | 0.32 | shared | 0.40 |
| The killed upgrade | 0.20 | 0.40 | 0.15 |
| The checks | 0.45 | 0.72 | 0.44 |
| Clean up | in the rest | 0.14 | 0.10 |

- A copy saves 0.3 s of preparation, and pays about that much to be made and removed.
- **The same work is slower in a copy:** 1.1 s for the upgrade and the checks, against 0.6 s in a fresh machine. So it is not the machine, but that it was just copied. We think that a copy loads its memory when it first uses it. We did not prove that.
- All copies together also share about 2.8 s: 1.8 s to start the machine, 0.2 s to save it and 0.7 s at the end. With 6 futures this is half of the time.

For copies to be as fast, the preparation would need about 0.9 s more of processor work for each future with the shield of now, and 0.6 s with the older one. This is calculated from the medians, not measured.

### How many at once
Seconds for the 53 futures of the shield of now, medians:

| At once | 1 | 2 | 4 | 8 | 16 | 32 |
|---|---|---|---|---|---|---|
| Plain | 50.5 | 26.9 | 20.8 | **20.3** | 20.7 | 21.1 |
| Copies | 63.8 | 37.3 | **31.8** | 32.2 | 32.8 | not run |
| Fresh machines | not run | 60.2 | 43.6 | **43.2** | 44.4 | not run |

With 4 CPUs, more than 4 at once gains almost nothing and costs memory: 16 copies added 788 MB, 16 plain futures 701 MB, and 16 fresh machines 2,678 MB.

### Memory and disk: promised and used
- **Memory:** each machine is promised 512 MB, so 16 copies are promised 8 GB. The host used 0.8 GB more. Ten seconds after the end, 50 MB or less was still in use (median for the shield of now, at 4 or more at once).
- **Disk:** Virtax's pool is promised 24 GiB. At the end of a whole run its file took 0.50 to 0.55 GB. The first copies on a host added about 0.16 GB to that file, which stayed. Both ways with Virtax also took about 0.28 GB outside the pool while they ran, and gave it back. We did not find out for what.
- **Before any future runs:** to install Virtax took 73 to 110 s, and to make its boot disk 33 to 35 s. The folder for the plain way took 18 to 33 s. None of this is in the tables.
- Virtax at rest is no burden to the rival: the host used 0.2 to 0.5 s of processor time in 20 s with it, and 0.2 to 0.3 s without. Plain processes took 21.1 s before Virtax was installed and 20.8 s after, both 4 at once.

### What this does not show
- **It does not say that copies never help.** They won for a program with a longer start and 200 futures, and for the Valkey cluster. It says that they do not help for an nginx that starts in 0.3 s.
- The "0.2 seconds" of the made-up program is not a general limit. nginx needs more than that, and copies still lose. The likely reasons: fewer futures, and much more work after the copy.
- An nginx with a big cache, many more customers or a long history would take longer to prepare. We did not test one.
- Plain processes share the kernel of the host. If a future can harm the kernel, or if the machine cannot be started again as it was, this rival is not possible. Then the fair rival is a fresh machine, and copies were faster than that with 53 and 95 futures.
- Everything ran nested, on runners whose neighbours we cannot see. On a server of our own the machines may be faster. Three runs are few.
- Memory and disk were read four times a second for the whole host, so a shorter peak is missed. Memory is the total less what Linux calls available. We cannot split it between futures.
- Other ways to copy processes without a virtual machine, such as CRIU, were not tried.
