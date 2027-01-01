# Script of the video

At most 3 minutes: the rules allow no more. The words alone take a little over 2 minutes at a calm speed, which leaves room for the pictures. Every number is from [results/](../results/README.md). Film the page full screen at 3840x2160. Say "recorded" when a recorded run is shown, and never stage a failure.

| Time | On the screen | Words |
|---|---|---|
| 0:00 | Mission Control, "Safe upgrade, before the fix". Press Start. The machine appears | This is one running web server, with twenty customers connected. We are about to change its encryption to a quantum-safe one, while it runs. What if that upgrade is killed halfway? |
| 0:15 | The futures fill the screen from both servers, red ones appear | We do not guess. Virtax copies the whole running machine, once for every step of the upgrade. In each copy we kill the upgrade at another step. Ninety-five real machines, on two servers. Thirty-three of them fail. |
| 0:40 | Click a red dot, step inside, ask "Is nginx's main process alive?" | Each red dot was a real machine. We keep the first three that fail, still running. Let us go into one. The main process of the server is gone. This was a real fault in our own code. Three thousand normal upgrades had not found it. |
| 1:05 | "Before and after" | So we fixed it, and killed it at every step again. The same futures, before and after. Thirty-three failures, now none. |
| 1:20 | The release decision: BLOCK, then PASS | An independent check decides from the evidence. The old version: block. The fixed one: pass. In our tests on GitHub, that decision can stop a release. |
| 1:35 | "Rare memory errors", live. Press "Cut the power of Server B" | Now something harder. A thousand futures on two servers, and we cut the power of one. Its unfinished futures start again on the other. No result is missing, and the answer is the same. |
| 2:00 | The range gets narrower, with the known answer inside it | The result is not an estimate from random tests. Every future has an exact chance. What we do not know yet is counted as not known, never as fine. |
| 2:12 | The driver and the patch in the editor, for a moment | To do this, we gave Virtax a new device. A program asks it for an uncertain result, and we capture the machine while that question is still open. The quantum device is simulated. The machines are real. |
| 2:30 | The NVIDIA row of the results, then the page with its public address | The same engine measured a known bug in NVIDIA's quantum software, down to four in a hundred thousand. Open the recorded runs yourself, and check them. We are Team Spirit. |

## Before filming
- The live scenes need the two servers. The others work from the recorded page: `./run demo`.
- Say so in the video when a scene is cut shorter or runs faster than it did.
- After filming, compare every spoken number with the screen: a live run can differ in its time, not in its counts.
- The link must open without signing in.
