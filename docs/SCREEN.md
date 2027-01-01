# Mission Control: the screen

One local web page that shows a real run while it happens, and replays a recorded one. It exists to make the engine visible: each thing on it is a fact from the ledger or the cluster.

## Open it
`./run demo` writes every recorded run into one file, `build/mission-control.html`, and opens it. That file needs only a browser, and asks no other computer for anything. The page always says "Live now" or "Recorded run" above its title.

The list of runs has two parts. **The main story** is the upgrade of the web server, before and after its fix. Everything else is under **More examples of the same engine**. The page opens with the story.

For the page with a server behind it:
```sh
python3 -m app    # then open http://127.0.0.1:7500
```
This shows recorded runs and needs only Python. On the first server of a cluster from `scripts/install-two-servers.sh` it also starts runs:
```sh
python3 -m app --driver qpu.ko --second worker-1
```
`--second` names the server whose power the page may cut. That restarts it at once. `scripts/rejoin-server.sh ADDRESS` brings it back, in about half a minute. The upgrade missions need the shield in `shield/build` and its older parts in `shield/build-before`, as `split.yml` makes them.

The terminal runs any command, as root, but only in a failed copy that was kept. Such a machine has no network. Its answers to the questions of the mission are also recorded, so that they can be read when it is gone.

## Before and after
For two versions of one program, the button "Before and after" puts the same futures in the same places on both sides. Futures are the same when the same things happened in them. Where the work is killed, they are the same when it was killed before the same step, by what the step does and not by its number. A step that the fix took out is drawn as an empty ring, and never counted as passed. `python3 -m app.compare BEFORE AFTER` prints the same as JSON, and refuses runs that do not ask the same thing.

## What a viewer must understand
| After | They know |
|---|---|
| 5 seconds | One running machine became many, and each dot is a real copy of it |
| 15 seconds | Which copies failed, and that the chance of failure lies between two numbers that come closer |
| 30 seconds | The copies run on two servers, and the run goes on when one is lost |
| One click | What happened in one failed copy, step by step, and how likely that was |

## Parts of the screen
```text
+--------------------------------------------------------------------------+
| Mission name            what is asked, in one sentence          [ Start ] |
+------------------------------------------------------+-------------------+
|                                                      | CHANCE OF FAILURE |
|                                                      | 0.35% to 1.19%    |
|                 THE FUTURES                          | [range, closing]  |
|      the running machine in the middle,              |-------------------|
|      every copy around it, the likeliest nearest     | SERVERS           |
|                                                      | A alive  B LOST   |
|                                                      |-------------------|
|                                                      | THE CHOSEN FUTURE |
|                                                      | step 1, 2, 3, why |
+------------------------------------------------------+-------------------+
| time, futures with a result, still unknown, checker      simulated device |
+--------------------------------------------------------------------------+
```
The numbers in the drawing are an example.

| Part | Shows | Comes from |
|---|---|---|
| The futures | One dot for each world. A tree when a question has few answers, a field when it has many | `worlds` in the ledger |
| Chance of failure | F and F + U, and the known exact value when there is one | sums of exact fractions |
| Servers | Alive or lost, and how many copies run on each | `vx node list`, `vx machine list` |
| The chosen future | Each random answer and its chance, the program's own note, its server and machine | the ledger |
| Step inside | A terminal in the failed machine, which is kept for this | the live cluster only |
| Before and after | What the fix removed and what it added. Steps are matched by what they do, and what cannot be matched is shown as that | two ledgers |
| Checker | "agrees" only after the separate checker ended well | its exit code |

## Design
The look of a launch room: black, calm and exact. It has its own identity: no logo, colour or picture of another company.

| Rule | Value |
|---|---|
| Made for | 3840 x 2160, filmed full screen. Also right at 1920 x 1080 and on a laptop |
| Background | One flat near-black. No gradients, glass, glow, pills or grids of cards |
| Colour | Colour always means something. White: the machine. Grey: passed. Red: failed, and nothing else is red. Amber: running now. Dark outline: not known yet |
| Not by colour alone | A failed future is also larger and has a cross |
| Type | One sans-serif family with even-width digits. At 4K: the chance 120 px, titles 48 px, text 32 px, nothing below 28 px |
| Most important thing | The futures take two thirds of the width. Then the chance. Everything else is quieter |
| Sharpness | The picture is drawn at the real pixels of the display. No scaled images |
| Motion | Only when the data changes: a copy leaves the machine, a result arrives, a server is lost. 200 to 600 ms. None with "reduce motion" |
| Speed | 60 frames a second with 5,000 futures, measured |
| Words | Short everyday words. "Future", not "world" |

## Honest by rule
- The page opens the ledger for reading only, so it cannot change a result.
- A replay says "recorded run" and its date. Time that is sped up says by how much.
- It always says that the quantum device is simulated.
- An unknown stays unknown: never drawn as passed.
- It listens on this computer alone, and starts only the missions in its own list.

## Done when
1. Each item under "What a viewer must understand" is confirmed by a person who has not seen the project.
2. Screenshots at 3840 x 2160, 1920 x 1080 and 1440 x 900 have no cut, overlapping or blurred text.
3. Every number on the screen equals the one in the engine's own report for the same run.
4. Contrast of all text is at least 4.5 to 1, and every control works from the keyboard.

## The release decision
The two recorded upgrades also say PASS, BLOCK or REVIEW. The [release check](../release/README.md) decides that from an evidence package, and the package is from a second run of the same test, on GitHub. The page says so, and links to it. `app/released.json` holds the decision. A test decides all again, so when the shield changes, an old PASS fails that test. A run that somebody makes in the app has no decision: it does not note which code it tested.
