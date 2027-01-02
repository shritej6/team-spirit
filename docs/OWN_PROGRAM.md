# Put a program of your own under test

Can you test a program of your own with this? Yes, if you can change it a little. You give the program and the chances of what can go wrong. You get every way that it can go, a **future**, each with a verdict, and the exact chance that it fails. The quantum device that decides what goes wrong is simulated.

**Your program must be changed for this.** At each uncertain point it has to ask the device what happens, and at the end it has to say whether all was right. We do not claim that any unmodified program works. For a server that you cannot change, a program beside it asks the device and then does the harm from outside: [demo/valkey](../demo/valkey/cluster.py) cuts the links of a Valkey cluster, and [demo/upgrade](../demo/upgrade/mission.py) kills an upgrade of nginx at one of its steps.

## 1. Try the example, without Virtax
You need Python 3.11 or newer, on a Mac or on Linux. In this repository:
```bash
python3 demo/own/laptop.py demo/own before    # a job queue with a fault: fails in 1467799/25000000, about 5.9%
python3 demo/own/laptop.py demo/own now       # the same with its fix: never fails
```
Each takes about 20 seconds for 49 futures. [jobs.py](../demo/own/jobs.py) says at its top how it starts, what is uncertain, what is right and what is a failure.

## 2. Make a folder with three files
This program saves a file and can be stopped halfway. `over` writes over the old file. `aside` writes a new one and then puts it in place.

`mine/save.py`:
```python
import os, sys, tempfile
from pathlib import Path
from qpu import Qpu

def save(device, path, words, how):
    target = path if how == "over" else path.with_suffix(".new")
    with open(target, "w") as file:
        for word in words:
            if device.draw("stopped"):      # an uncertain point: ask
                return                      # as if it was stopped here
            file.write(word)
    os.replace(target, path)

device = Qpu()
with tempfile.TemporaryDirectory() as folder:
    path = Path(folder) / "settings"
    path.write_text("old")
    save(device, path, ["new", "er"], sys.argv[1])
    found = path.read_text()
device.verdict(found in ("old", "newer"), f"the file holds {found!r}")    # say what is right
```
`mine/models.json`, the chance of each thing that can go wrong. These are your assumptions, so say where they come from:
```json
{"stopped": ["1/100"]}
```
`mine/program.sh`, which starts it. `OWN` is the folder, and `$1` the version to run:
```sh
exec python3 -B "${OWN:-/opt/own}/save.py" "$1"
```

## 3. Run it, and repeat a failure
```bash
python3 demo/own/laptop.py mine over                       # fails in 199/10000
python3 demo/own/laptop.py mine aside                      # never fails
python3 demo/own/laptop.py mine over --future root:0       # one future again: 0 is "stopped", none is "not"
```
Exit code 0: every future passed. 1: one failed or is unknown. 2: it could not be done. Before that, the [independent checker](../checker/README.md) runs each future twice more and calculates the totals itself.

## 4. Run it in real Virtax machines
On an x86-64 Linux server with Virtax and our monitor, one machine for each future, and then the same without Virtax. It fails when one future does not end the same in both:
```bash
scripts/test-own.sh PATH_TO_QPU_KO results-of-mine mine over aside
```
[own.yml](../.github/workflows/own.yml) does all of this on a GitHub runner, where the machines are nested. To use it, commit your folder, and add your branch and this line to it. Never run this step on a Mac.

## What your program must do
- **Ask at each uncertain point**, with `draw(name)`. It gives the numbers of the errors that happen, and an empty list when nothing does. Then do the harm for real, as jobs.py does with `SIGKILL`, or say that you only act it.
- **Ask one at a time.** The processes of a program share the device.
- **Ask the same each time** when it gets the same answers: no clock, no other random numbers. Otherwise it is refused, or the checker finds it.
- **Give one verdict** with `verdict(passed, note)`. Without one, a future is unknown, and never passed.
- **Keep its own text on stderr.** On a laptop, stdout belongs to the device.
- **Need no network in the machine.** Programs in Python need nothing more. `IMAGE` and `INSTALL` of test-own.sh change what is on the disk.

`qpu.py` is given: [one](../demo/qpu.py) for the machine, [one](../demo/played/qpu.py) for the laptop. Another language can use `/dev/qpu0` as in [INTERFACES.md](INTERFACES.md), and needs the small adapter of the checker on a laptop.

## Limits
- `laptop.py` plays `DRAW` from lists of up to 10 chances. Not tables, qubits or groups of machines: those need Virtax.
- Every uncertain point multiplies the futures. With `--futures N` the likeliest run, and the rest is "unknown".
- `python3 -m app.reduce RUN FUTURE --text` finds the smallest set of events that still fails, but only for the payment and for demo/own. Try it: `python3 -m app.reduce demo/own/recorded/before root:0.0.0.0 --text`, on a run that [a GitHub runner made](https://github.com/shritej6/team-spirit/actions/runs/53118232558).
