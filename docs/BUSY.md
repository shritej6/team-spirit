# A busy nginx: do copies beat plain restarts?

The test of the killed upgrade used an nginx with 20 customers, ready in about 0.3 s. There plain restarts tie with copies, or win ([results](../results/README.md#is-a-copy-cheaper-than-a-new-start-for-nginx-no)). A server in real use has more behind it. This page asks from where on copies win, and by how much. It is a measurement: if plain restarts still win, that is the result.

**Copies win once the preparation takes about half a second and there are 53 futures. With few futures they win only after a long one. For a light server plain restarts win clearly.** The largest gain we measured: 30 s in place of 119 s, for a server that keeps the sessions of 4,000 earlier customers in its memory. With session tickets, which nginx uses unless told otherwise, the customers hold that state themselves, and this gain would mostly go. GitHub runners, nested. The quantum device is simulated. The [rules and expectations](#written-down-before-the-first-run) were committed before the run, and four of our six expectations were wrong, wholly or in part.

## Results
Two measurements, each on three runners with 4 CPUs: [the first](https://github.com/shritej6/team-spirit/actions/runs/53204067030) and [the closer look](https://github.com/shritej6/team-spirit/actions/runs/53209494488). Medians, with the range in brackets. Each way is at its faster setting, 4 or 8 at once. Bold wins by [our rule](#what-counts-as-a-win): at least 10% faster, and faster on each runner. `open-N` has N customers who stay connected. `past-N` has 20 who stay, and N who were there before and whose sessions nginx still keeps. The time to prepare is that of one plain nginx with nothing beside it.

| State | To prepare | Futures | Plain | Copies | Plain / copies |
|---|---|---|---|---|---|
| `open-20` | 0.07 s | 53 | **15.3 s** (13.4 to 20.4) | 22.9 s (21.2 to 28.2) | 0.67 |
| `open-100` | 0.25 s | 53 | **20.4 s** (17.0 to 27.1) | 25.2 s (20.6 to 30.9) | 0.81 |
| `open-200` (closer look) | 0.50 s | 53 | 26.1 s (26.1 to 35.0) | 26.6 s (24.8 to 31.9) | 0.98, tie |
| `open-400` | 0.95 s | 53 | 37.8 s (29.4 to 51.7) | **29.5 s** (23.9 to 37.2) | 1.28 |
| `open-1600` | 3.7 s | 53 | 107.6 s (77.9 to 150.0) | **69.9 s** (55.0 to 103.6) | 1.54 |
| `past-300` (closer look) | 0.43 s | 53 | 23.1 s (23.0 to 31.0) | 24.2 s (23.7 to 30.1) | 0.95, tie |
| `past-1000` | 1.3 s | 53 | 40.6 s (36.9 to 54.6) | **25.0 s** (20.8 to 31.1) | 1.62 |
| `past-4000` | 4.9 s | 53 | 118.5 s (99.1 to 160.3) | **30.0 s** (26.4 to 37.9) | 3.95 |
| `open-20` | 0.07 s | 16 | **4.6 s** (4.1 to 6.2) | 10.3 s (9.3 to 11.4) | 0.45 |
| `open-400` | 0.95 s | 16 | **11.6 s** (9.1 to 15.3) | 13.8 s (11.2 to 15.7) | 0.84 |
| `open-400` (closer look) | 0.95 s | 30 | 21.4 s (21.4 to 29.7) | 19.6 s (19.1 to 23.6) | 1.09, tie |
| `open-1600` | 3.7 s | 16 | 32.1 s (24.2 to 44.2) | 31.5 s (25.8 to 38.6) | 1.02, tie |
| `open-1600` (closer look) | 3.7 s | 26 | 53.9 s (53.4 to 73.9) | **41.2 s** (40.8 to 51.7) | 1.31 |
| `past-1000` (closer look) | 1.3 s | 16 | 12.3 s (12.2 to 16.4) | 11.2 s (10.9 to 13.0) | 1.10, tie |
| `past-4000` (closer look) | 4.9 s | 16 | 35.3 s (35.1 to 47.3) | **15.5 s** (15.4 to 18.5) | 2.28 |
| `open-20` | 0.07 s | 6 | **1.8 s** (1.5 to 2.3) | 6.3 s (5.7 to 6.6) | 0.29 |
| `open-400` | 0.95 s | 6 | **4.3 s** (3.5 to 6.2) | 10.4 s (7.8 to 12.3) | 0.41 |
| `open-1600` | 3.7 s | 6 | **12.6 s** (9.5 to 17.1) | 21.7 s (17.2 to 25.4) | 0.58 |
| `past-4000` (closer look) | 4.9 s | 6 | 13.8 s (13.4 to 17.7) | **11.9 s** (11.9 to 14.0) | 1.16 |

`past-1000` with 16 futures is a tie by our rule: the median is 9% lower, though copies were faster on all three.

With 53 futures:

| State | Processor time, plain and copies | Memory added at the peak, plain and copies |
|---|---|---|
| `open-20` | 61 s and 78 s | 230 MB and 562 MB |
| `open-400` | 146 s and 102 s | 147 MB and 543 MB |
| `open-1600` | 415 s and 249 s | 374 MB and 710 MB |
| `past-4000` | 455 s and 90 s | 114 MB and 420 MB |

**Copies took more memory in every state.** That is the price of the time.

### The verdicts
**All 7,722 futures had a verdict, and no future ended differently** between the ways, the settings or the runners. In each, nginx recognised all 8 returning customers. Both ways found both planted faults: the upgrade that ends a worker process failed in the same 3 of 6 futures, and the older shield in the same 33 of 95, now with 400 customers. So a busy server did not show a fault that the quiet one had hidden.

### The break-even
| Futures | Open connections | Customers who are gone |
|---|---|---|
| 6 | not found up to 100 s | from 3.4 s of preparation |
| 16 | from 2.8 s | from 1.1 s |
| 53 | from 0.6 s | from 0.45 s |
| 95 | from 0.44 s | from 0.35 s |

These are the points at which both ways take the same time, by our [second model](#a-closer-look-written-down-before-its-run). To win by our rule needs more. **It was checked against the 7 points of the closer look, which it had not seen: the largest error was 10%**, and the others were 6% or less. Measured on both sides, for 53 futures: plain wins at 0.25 s, ties at 0.43 and 0.50 s, and copies win at 0.95 s. The row for 95 was not measured with the shield of now. The older shield fits it: with 95 futures at 0.95 s copies won, 47.3 s against 69.7 s.

By the number of futures, copies begin to take less time at about 5 (`past-4000`), 14 (`past-1000`), 15 (`open-1600`) and 32 (`open-400`). With `open-20` and `open-100` they never do, at any number up to 1,000.

The first model was off by up to 35%. We [replaced it](#a-closer-look-written-down-before-its-run), and did not use its break-even.

### Why open connections help less than lost ones
Median seconds for the killed upgrade and its checks, 4 at once:

| State | Plain | The first 4 futures in copies (one is the saved machine itself) | The later copies |
|---|---|---|---|
| `open-20` | 0.80 | 1.48 | 1.13 |
| `open-400` | 0.93 | 3.51 | 1.28 |
| `open-1600` | 1.57 | 10.19 | 3.65 |
| `past-4000` | 0.80 | 1.64 | 1.19 |

Every copy must ask every open connection again, and so writes to the memory of all of them. In a copy that costs more than in a plain process. The later copies get those pages before they run, by our second monitor patch. The first ones cannot, because the list comes from the first copy that ends. That is the likely reason for the difference. We did not run this test without the patch.

### What we expected, and what came
1. `open-20` a tie: **wrong**, plain won by a third.
2. `open-100` a small win for copies: **wrong**, plain won. `open-400` half of the time: **wrong**, 78%. `open-1600` a third: **wrong**, 65%. `past-4000` a third or less: right, 25%.
3. Open connections help less than lost ones: right.
4. With 6 futures plain wins in `open-20` and `open-400`: right. `open-1600` is close: **wrong**, plain won clearly.
5. Copies need less memory than plain in the largest states: **wrong**, they always need more.
6. The same verdicts: right.

### What the two ways test differently
Here, nothing that we could see. In both, the customers are our own program in the same machine, so a copy had the same kind of imitation as a restart, and the verdicts were the same. A copy of a server that real people use would hold their connections, its age and its shared memory as they are, and a restart could only imitate them. This page measures what that costs, and not that it finds more. [LIVE.md](LIVE.md) asks that question, and found no customer cut off that a fresh start missed.

### What this does not show
- **About two thirds of the preparation is work of our customers, written in Python, and one third that of nginx.** A faster customer program would make the plain way faster. Then `open-400` would take about 0.3 s to prepare (calculated), and plain would probably win there. So use the seconds of preparation and not the number of customers.
- In the older test, nginx with 20 customers took about 0.3 s to prepare, and here 0.07 s with more requests. Its customers each read the list of authorities again, and its certificate was dearer. So a part of the tie that we published there came from our own slow customers, and not from nginx. We did not measure how much.
- **The largest gain depends on a setting.** Our nginx keeps sessions in memory and gives no tickets, as the settings of certbot have it. With tickets, and the same key file after a restart, a customer who was gone is recognised without anything in memory. We did not measure that. The results with open connections do not depend on it.
- A server whose state comes back from files, such as a proxy cache, gains nothing of this. We did not test one.
- The steps of the upgrade are the same few for every size. A test with more work for each future gains less.
- One nginx, two worker processes, one page, no real users. Runners are nested and have different processors (AMD EPYC 7763, 9V74 and 9V45). Three runs each are few.
- Only 4 and 8 at once. In the older test neither way was faster at another number by more than a little.
- To install Virtax and to make the disk and the folder is not in the times.

## Written down before the first run

### The states
Two scales, and a base that is like the old test. Nothing waits on purpose: all of the preparation is work that nginx and its customers do.

| State | Open connections | Customers of before, now gone |
|---|---|---|
| `open-20`, the base | 20 | 0 |
| `open-100` | 100 | 0 |
| `open-400` | 400 | 0 |
| `open-1600` | 1,600 | 0 |
| `past-1000` | 20 | 1,000 |
| `past-4000` | 20 | 4,000 |

- **Open:** each customer made a TLS connection of its own, got 10 pages over it, and keeps it open. A web server holds such connections all day, because browsers and proxies keep them. nginx's own default allows 768 for each worker process.
- **Gone:** each made a TLS connection, got one page and left. nginx keeps their TLS sessions in memory that its processes share, so that they can come back without a full handshake. Only traffic can fill it: nginx does not write it to disk, and a restart loses it.
- The settings are common ones: session cache in shared memory, kept for one day, without tickets. The certificate has a P-256 key, as certbot makes by default. An RSA key would make every handshake dearer, and so help copies.

### Not in the states, and why
- **Files of a proxy cache.** They are on disk, and nginx finds them there after a restart. So a plain restart can have them back by using the same files, and they would give copies no advantage of preparation. We do not test this.
- **The age of a connection.** To have a connection that has been open for an hour, a restart must wait an hour. That is a true advantage of a copy of a live server, but here it would be a sleep put in to make the rival slow. So no state depends on age.

### The two ways
The same upgrade, killed at the same steps, with the same checks as `demo/upgrade`: every old connection must still answer with the right page, new customers must be served, the upgrade must finish when it runs again, and nginx's main process must live. Each future also notes how many of 8 returning customers nginx still recognises. That is compared, but is no part of the verdict.

- **Plain processes:** each future starts its own nginx and prepares the state by its own traffic. Each has its own network, files and process numbers, without a container engine or a write to disk. Nothing in these two scales can be put back from a file: open connections and the shared memory end with the process.
- **Copies:** one Virtax machine prepares the state once, and each future is a copy of it, with our monitor patches of today. The time includes the start of that machine, its preparation, and the removal of everything.

Both run with 4 and with 8 at once. The faster of the two medians counts, for each way by itself. 53 futures for the shield of now, which is every step. Also 6 and 16 futures, spread evenly over the steps, for `open-20`, `open-400` and `open-1600`.

Three runs, each on its own runner, in an order that turns. Whole time, processor time of the whole host, and the peak of added memory.

### What counts as a win
At one state and one number of futures, a way **wins** if its median time is at least 10% lower **and** it was faster on each of the three runners. Anything else is a **tie**. A future without a verdict counts against nobody, but is listed.

### What we expect
1. `open-20` with 53 futures: a tie, as before.
2. `open-100`: copies win by a little. `open-400`: copies need about half of the time. `open-1600` and `past-4000`: a third or less.
3. The gain with open connections grows more slowly than the preparation, because each copy must ask all of them again and so writes to their memory. With customers who are gone it does not.
4. With 6 futures, plain wins in `open-20` and `open-400`. In `open-1600` it is close.
5. Copies take more memory than in the old test, and less than plain in the largest states.
6. Every future has the same verdict both ways.

### The model, to be checked
- Plain: `seconds = futures x (a + b x preparation)`.
- Copies: `seconds = fixed + preparation + futures x (c + d x open connections)`.

`preparation` is the time to make the state once, as a plain process with nothing beside it. `fixed` is the start of the machine, the save and the end. The model is made **only** from `open-20`, `open-400` and `open-1600` with 53 futures. It is then checked against the others: `open-100`, `past-1000`, `past-4000`, and all with 6 or 16 futures. The break-even comes from the model, and is given with the largest error found in this check.

### Faults that both ways must find
- An upgrade that ends one worker process of nginx (`cut`), in `open-400`.
- The older shield (`before`), which fails at 33 of its 95 steps with 20 customers, in `open-400`.

## Changed after two short tries, before the measurement
[The first try](https://github.com/shritej6/team-spirit/actions/runs/53202314493) had no plain results: our script started them beside their folder and not in it. [The second](https://github.com/shritej6/team-spirit/actions/runs/53203014489) ran a few futures both ways. The states, the rules, the model and what we expect stayed as they were. One thing changed: in the `open` states the 8 returning customers had been the first of those who stay. When such a connection is cut, the customer's own TLS library throws its session away, so the count depended on which worker process had held them. Now 8 customers come and go first, in every state.

## A closer look, written down before its run
[The measurement](https://github.com/shritej6/team-spirit/actions/runs/53204067030) showed two faults of our model. It was up to 35% too low for copies when there are few futures, because the first copies of a machine are much slower than later ones: they run before there is a list of the pages that a copy will write (patch 0002). And it was 13 to 16% too high for plain with customers who are gone, because it took the checks of open connections for preparation.

So we made a second model from all 12 points of that measurement with the shield of now, with one more term for each way (`demo/busy/closer.py`). A model that is made from all points cannot be checked against them. So three new runs measure 7 points that nobody has measured, most of them near the break-even. The rule for a win is the same. Runners differ in speed, so we check how many times the time of the copies plain needs:

| Point | Plain / copies, expected |
|---|---|
| `open-200`, 53 futures | 0.94 |
| `past-300`, 53 futures | 0.99 |
| `open-400`, 30 futures | 0.98 |
| `open-1600`, 26 futures | 1.34 |
| `past-4000`, 6 futures | 1.19 |
| `past-4000`, 16 futures | 2.41 |
| `past-1000`, 16 futures | 1.11 |

## Every run
[First try, no plain results](https://github.com/shritej6/team-spirit/actions/runs/53202314493), [second try](https://github.com/shritej6/team-spirit/actions/runs/53203014489), [the measurement](https://github.com/shritej6/team-spirit/actions/runs/53204067030), [stopped by a wrong test of ours before it measured](https://github.com/shritej6/team-spirit/actions/runs/53209451104), [the closer look](https://github.com/shritej6/team-spirit/actions/runs/53209494488), [a short check of the finished branch](https://github.com/shritej6/team-spirit/actions/runs/53212455378), which is in no table. Results: [first](../results/busy.json) and its [measurements](../results/busy.jsonl) and [futures](../results/busy-futures.jsonl.gz); [closer look](../results/busy-closer.json) and its [measurements](../results/busy-closer.jsonl) and [futures](../results/busy-closer-futures.jsonl.gz); [the second model](../results/busy-model.json). Run it: `scripts/test-busy.sh`, `.github/workflows/busy.yml`.
