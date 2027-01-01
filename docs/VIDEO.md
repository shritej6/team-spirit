# Script of the video

At most 3 minutes: the rules allow no more. It tells one story, a risky change to a running web server. Every number is from [results/](../results/README.md). A failure is never staged, a recorded run says "recorded" on the screen, and a part that runs faster than it did says so.

| Time | On the screen | Words | Filmed |
|---|---|---|---|
| 0:00 | The name of the project | This is a running web server, with twenty customers connected. We must change its encryption, and cut nobody off. | yes, 3 s longer |
| 0:09 | "Safe upgrade, before the fix", live. The futures fill the screen, red ones appear | The new encryption is built to resist quantum computers. But what if the change is killed halfway? We do not guess. Virtax copies the whole running machine. In each copy we kill the change at another step. Ninety-five real machines, and thirty-three of them fail. | yes |
| 0:31 | A terminal in a failed machine: "Is nginx's main process alive?" | The first three that fail stay there, still running. Let us go into one. The main process of the server is gone. This was a real fault in our own code. Three thousand normal upgrades had not found it. | yes |
| 0:48 | "Before and after" | So we fixed it, and killed it at every step again. Before: thirty-three failures. Now: none. | yes |
| 0:57 | The release decision: BLOCK, then PASS | A separate check decides from the evidence. The old version: block. The fixed one: pass. | yes, shorter |
| 1:05 | **New.** The recorded lines of the rehearsal, with "recorded" above them | And the live server itself? First we rehearse on a sealed copy of it, taken while it runs. A plan that would lock out older customers is refused, and the live server stays as it was. The good plan passes on the copy. Only then do we change the live one. A connection that was open all along still answers. | **no** |
| 1:30 | Two pieces of our code: the driver, and the device in the machine monitor | To split a machine like this, we gave Virtax a new device. A program asks it an open question: at which step am I killed? We save the machine while that question is still open, and each copy gets another answer. The device is a simulated quantum device. The machines are real. | yes, moved |
| 1:51 | "Rare memory errors", live, with 1,000 futures. Press "Cut the power of Server B" | It also survives a lost server. A thousand futures run on two servers, and we cut the power of one. Its unfinished futures start again on the other. No result is missing, and every verdict is the same. | yes, shorter |
| 2:08 | "A known fault in NVIDIA's decoder", then "Recorded data from Google's quantum chip", both replayed | The same engine runs other programs too. It measured how often a known bug in NVIDIA's quantum software strikes: about four times in ten thousand, if each error has a chance of one in ten thousand. And it played back recorded data from Google's real chip. | yes, shorter |
| 2:27 | The addresses of the page and the repository | Practise on the copy, not on the customer. Open the recorded runs yourself, and check them. We are Team Spirit. | yes |
| 2:36 | End | | |

## What changes in the draft that is already cut
1. **One new scene, 1:05.** It needs no server. Show [rehearsal.txt](../results/rehearsal.txt) full screen, with "Recorded on a GitHub runner, 1 January 2027" above it. Nothing may look as if it runs live. If this scene is left out, say nothing about the live server: the scenes before it show a test machine.
2. **The two pieces of code move** from the end to 1:30.
3. **The power cut, NVIDIA and Google get shorter** and come last. Google's 1.59% is no longer said.
4. **All captions change**, so read each one against the table.

Payments are not in the video. They are an extra example on the page.

## Where the pictures come from
- The two live scenes were filmed on 31 December on two servers, in one take each. After the power cut, all 1,000 futures ended with the same verdict as in the [recorded run](../results/app/vote-0101-020912).
- The other filmed scenes are the recorded page, which everybody can open.
- The rehearsal is a [separate test](../results/README.md#the-rehearsal-on-a-copy-of-the-live-server). It does not kill the upgrade, so the words must not say that it does.
- NVIDIA's fault is shown with a chance of 1/10,000 for each error: wrong between 0.0394% and 0.0478% of the time, which is about four in ten thousand.

## Before the hand-in
- Compare every spoken number with the screen.
- Do not say that 33 of 95 is a chance in real life: it counts steps.
- The link must open without signing in.
