# A busy nginx: do copies beat plain restarts?

The test of the killed upgrade used an nginx with 20 customers, ready in about 0.3 s. There plain restarts tie with copies, or win ([results](../results/README.md#is-a-copy-cheaper-than-a-new-start-for-nginx-no)). A server in real use has more behind it. This page asks from where on copies win, and by how much. It is a measurement: if plain restarts still win, that is the result.

GitHub runners, nested. The quantum device is simulated.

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
