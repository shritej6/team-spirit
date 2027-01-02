# Mission Control: the screen

Mission Control is one local web page. It shows a real run while it happens, or replays a recorded one. A run tries one mission (a program under test) in many futures. A future is a copy of the running machine with its own random answers. The numbers and results on the page come from the ledger (the file in which the engine keeps every future), from the cluster, or from files recorded with the run.

## Open it
`./run demo` writes every recorded run into one file, `build/mission-control.html`, and opens it. That file needs only a browser, and loads nothing from another computer. It opens the first run of the main story and replays it once. A run that you choose in the list plays at once, and "Replay" shows it again. With "reduce motion" on, only "Replay" plays a run.

The page says "Live now" or "Recorded run" above the title of each run.

The list of runs has two parts. **The main story** is the upgrade of the web server, before and after its fix. All other missions are under **More examples of the same engine**.

To use the page with a server behind it:
```sh
python3 -m app    # then open http://127.0.0.1:7500
```
This shows the recorded runs, opens the newest one, and needs only Python 3.11. `--port` chooses another port.

To start new runs too, use it on the first server of a cluster from `scripts/install-two-servers.sh`:
```sh
./run live PATH_TO_QPU_KO --second worker-1
```
- The page then has a form: the mission, how many futures, and how many at once. One run goes on at a time.
- `--second` names the server whose power the page may cut. The button restarts that server at once, and works once in a run. `scripts/rejoin-server.sh ADDRESS` brings the server back.
- The upgrade missions need the shield in `shield/build`, and its older parts in `shield/build-before`. `.github/workflows/build-shield.yml` shows how to make both.

## Inside a failed machine
The machines of the first three futures that fail stay. "Step inside this failed machine" opens a terminal in the chosen one. It runs any command as root, for up to 10 seconds. It opens only in a machine that failed and was kept. Such a machine has no network.

When a run ends, the app asks these machines the questions of the mission and records the answers. So "See inside this failed machine" still shows them when the machine is gone. The next run removes the kept machines.

"Full report" opens the report of a failed future. Each statement in it says how well it is known: in the records, worked out from them, suspected, or confirmed by a fix. `python3 -m app.incident RUN FUTURE` prints the same report. The file of `./run demo` holds the report of every failed upgrade, and of one failed future in each other mission.

## A replay, told step by step
`static/story.js` decides what a replay shows when. It uses only the records, and never the real speed.

1. The running machine alone, with one sentence about it.
2. The first 12 copies appear one by one, each at the end of a line from the machine, with what is different in it. Then the tree turns into the field of all copies. A run whose copies split again, as the payments do, begins with the field.
3. It stops at the first failure, and at the first failure of another kind. It points at that copy, and says why it failed. An upgrade stops once for each group of failures with the same reason, and says how many they are. At the end one sentence counts them all, from the records. Below each part of the row stands how many copies failed in it.
4. A run with a power cut stops only where the server lost its power.
5. The result.

While copies appear, also in a live run, the right column lists the latest ones: machine, server, what was different, and the verdict. An upgrade also has a row of its steps in order (`static/steps.js`). Each copy colours the step before which it was killed, so one sees in which part of the work it fails.

A live run has no stops and no such sentences. It cannot wait.

### The film view
Most people see this page as a clip in a small player, once and without sound. The key F, or `#film` at the end of the address, shows the same run with larger text and only the main facts. It works for recorded and live runs, on a window at least 1,001 px wide. Press F again to choose a run or to start one. When a replay stops, all but the failed copy is dark. A server that lost its power stays dark to the end. The results of its finished copies still count. What is recorded, live or simulated stays in sight.

### The guided tour
For a judge who opens the page alone. When the recorded page opens, a tour begins of eight stops on the page as it is: the running server, its copies, one failed copy, all copies, the row of steps, the decision, the same test after the fix, and the menu with the other runs. One part is lit and the rest is darker. The text beside it has Next, Back and Skip, and Escape also ends it. So does a click on a button, a link or the menu behind the dark, which then does its usual work. The replay waits at each stop. It does not begin by itself on a live screen, or when the address names a view (`#film`). "Show me around" at the top starts it again. The button is there when the page has the recorded upgrade before the fix, and no run is live. `app/static/guide.js` holds the stops, and takes every number from the run.

## What is this?
The top line says the idea of the project. Its button opens a window for somebody who sees it for the first time: the idea, which runs to watch and in which order, how it works inside Virtax, what is simulated, and how to check it.

The window also lists the tests that have no picture on the page, such as the live server, the power cut and CRIU. `app/tested.py` reads each of their numbers from [results/](../results/README.md). If a result no longer fits its sentence, no page is made.

## Before and after
This button is there when two versions of one program have a finished run. It puts the same futures in the same places on both sides.

- Futures are the same when the same things happened in them.
- In the upgrade, they are the same when the upgrade was killed before the same step. Steps are matched by what they do, and not by their number.
- A step that the fix took out is an empty ring, and never counts as passed.

`python3 -m app.compare BEFORE AFTER` prints the comparison as JSON. It refuses runs that do not ask the same thing.

## What a viewer must understand
| After | They know |
|---|---|
| 5 seconds | One running machine became many, and each dot is a real copy of it |
| 15 seconds | Which copies failed, and how many, or between which two numbers the chance of failure is |
| 30 seconds | On how many servers the copies ran, and that a run goes on when one server is lost |
| One click | What happened in one failed copy, and how likely that was when the mission has chances |

## Parts of the screen
```text
+---------------------------------------------------------------------------+
| Recorded run                                                              |
| Name of the mission             [list of runs] [Replay] [Before and after]|
| What it asks, in one sentence                                             |
|                                                                           |
| 1 running machine went on as 1,000 copies on 2 servers. ... |
+-------------------------------------------------------+-------------------+
| Server A                                     Server B | CHANCE OF FAILURE |
|                                                       | 0.35% to 1.19%    |
|                    THE FUTURES                        | [graph of range]  |
|        the running machine in the middle,             |-------------------|
|        every copy around it, the first to             | RELEASE DECISION  |
|        start nearest                                  |-------------------|
|                                                       | THE CHOSEN FUTURE |
| legend                                                | [See inside]      |
|                                                       | [Full report]     |
+-------------------------------------------------------+-------------------+
| date, futures with a result, time, checker               simulated device |
+---------------------------------------------------------------------------+
```
The numbers in the drawing are an example.

| Part | Shows | Comes from |
|---|---|---|
| The futures | One dot for each future. Up to 24 ends are a tree, and more are a field | `worlds` in the ledger |
| Chance of failure | The range from F to F + U ([what they mean](ARCHITECTURE.md#23-the-result)), and the rate known from theory when there is one. With every result known, it is one exact number | Sums of exact fractions |
| Copies that failed | In place of the chance, for the upgrade: how many of its steps failed | The ledger |
| Servers | How many futures ran on each, and whether one lost its power or is not alive | `vx node list`, `vx machine list` |
| Release decision | PASS, BLOCK or REVIEW, for the upgrade only | [The release check](../release/README.md) |
| The chosen future | Each thing that went wrong and its chance, the program's own note, its machine and server | The ledger |
| Step inside, or See inside | A terminal in the failed machine, or its recorded answers | The live cluster, or `inside.json` |
| Independent checker | "agrees" only after the separate checker ended well | The exit code of the run's script, or the checker's output |

## The release decision
The two recorded upgrades have a decision: may this version be released? The page shows two decisions, because they are about two runs:

- **The large word** is about a second run of the same test, on GitHub, which has an [evidence package](../evidence/README.md). It is BLOCK before the fix and PASS after it. The page links to that run.
- **"This run alone"** is about the recorded run that the page shows. It is REVIEW (a person must look), because that run did not note which code it tested.

`app/released.json` holds these decisions. A test makes them again, so an old PASS fails that test when the shield changes.

An upgrade that somebody runs in the app gets a decision of its own when it ends. It notes the code that it tested if the build of the shield has the note of `scripts/note-build.sh`. Without that note the decision is REVIEW. Other missions have no release decision.

## Design
The page is black, calm and exact. It uses no logo, colour or picture of another company.

| Rule | Value |
|---|---|
| Made for | 3840 x 2160, filmed full screen. Also 1920 x 1080 and a laptop |
| Background | One flat black. No gradients, glass, glow, pills or grids of cards |
| Colour | Each colour has a meaning. White: the machine. Grey: passed. Red: failed, and also a lost server, BLOCK and an error. Amber: running now, and also REVIEW and what needs attention. Dark outline: not known yet |
| Not by colour alone | A failed future also has a cross, and is larger in a field |
| Type | One sans-serif family with digits of equal width, and a fixed-width one in the terminal. At 3840 x 2160: the chance 96 px, or 144 px when exact, the sentence above the picture 56 px, the title 40 px, text 32 px, nothing below 28 px |
| Most important thing | The futures take three quarters of the width. Then the chance. Everything else is quieter |
| Sharpness | The picture is drawn at the real pixels of the display. No scaled images |
| Shape | The field of an upgrade is a slightly flat circle. Its shape depends on the run alone, not on the window: in a small window the dots are smaller |
| Motion | A copy moves from its parent to its place in about a second. A replay takes up to 30 seconds, with its stops. "Before and after" changes one side in about two seconds. No motion of copies with "reduce motion" |
| Speed | The goal is 60 frames a second with 5,000 futures. It is not yet measured in a real window |
| Words | Short everyday words. The page says "copy", not "world" or "future". The command line and the records say "future" for the same thing. One of them is the saved machine itself, which goes on too: 95 are 94 new machines and that one |

## Honest by rule
- The page opens the ledger for reading only, so it cannot change a result.
- A recorded run says so, and shows its date. A replay says that it is not at the real speed.
- It always says that the quantum device is simulated.
- An unknown future stays unknown. It is never drawn as passed.
- The app listens on this computer alone, and starts only the missions in its own list.

## Done when
These are the goals for the page. [STATUS.md](STATUS.md) says which are still open.

1. A person who has not seen the project confirms each item under "What a viewer must understand".
2. Screenshots at 3840 x 2160, 1920 x 1080 and 1440 x 900 have no cut, overlapping or blurred text.
3. Every number on the screen equals the one in the engine's own report for the same run.
4. The contrast of all text is at least 4.5 to 1, and every control works from the keyboard.
