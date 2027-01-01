# Script of the video

At most 3 minutes: the rules allow no more. This takes 2:38. Every number is from [results/](../results/README.md). A failure is never staged, a recorded run says "recorded" on the screen, and a part that runs faster than it did says so.

| Time | On the screen | Words |
|---|---|---|
| 0:00 | The name of the project | This is one running web server, with twenty customers connected. |
| 0:06 | "Safe upgrade, before the fix", live. The futures fill the screen, red ones appear | We change its encryption to a quantum-safe one, while it runs. What if that upgrade is killed halfway? We do not guess. Virtax copies the whole running machine, once for every step of the upgrade. In each copy we kill the upgrade at another step. Ninety-five real machines, and thirty-three of them fail. |
| 0:32 | A terminal in a failed machine: "Is nginx's main process alive?" | We keep the first three that fail, still running. Let us go into one. The main process of the server is gone. This was a real fault in our own code. Three thousand normal upgrades had not found it. |
| 0:49 | "Before and after" | So we fixed it, and killed it at every step again. The same futures, before and after. Thirty-three failures, now none. |
| 1:00 | The release decision: BLOCK, then PASS | A separate check decides from the evidence. The old version: block. The fixed one: pass. On GitHub, that decision can stop a release. |
| 1:13 | "Rare memory errors", live, with 1,000 futures. Press "Cut the power of Server B" | Now something harder. A thousand futures on two servers, and we cut the power of one. Its unfinished futures start again on the other server. No result is missing, and every verdict is the same as without the power cut. |
| 1:39 | "Recorded data from Google's quantum chip", replayed | This is recorded data from Google's real quantum chip, played back through NVIDIA's decoder. Every different result gets a machine of its own. When each future has its result, the answer is exact: one point five nine percent. |
| 1:56 | "A known fault in NVIDIA's decoder", replayed | The same engine measured a known bug in NVIDIA's quantum software. If each error has a chance of one in ten thousand, the answer is wrong about four times in ten thousand. What we do not know yet counts as not known, never as fine. |
| 2:13 | Two pieces of our code: the driver, and the device in the machine monitor | To do this, we gave Virtax a new device. A program asks it for an uncertain result, and we capture the machine while that question is still open. Each copy gets another answer. The quantum device is simulated. The machines are real. |
| 2:30 | The addresses of the page and the repository | Open the recorded runs yourself, and check them. We are Team Spirit. |

## Where the pictures come from
- The two live scenes were filmed on 31 December on two servers, in one take each. After the power cut, all 1,000 futures ended with the same verdict as in the [recorded run](../results/app/vote-0101-020912).
- The other scenes are the recorded page, which everybody can open.
- NVIDIA's fault is shown with a chance of 1/10,000 for each error: wrong between 0.0394% and 0.0478% of the time, which is about four in ten thousand.
- 1.59% is the rate of one recording of Google's chip, with 50,000 shots.

## Before the hand-in
- Compare every spoken number with the screen.
- The link must open without signing in.
