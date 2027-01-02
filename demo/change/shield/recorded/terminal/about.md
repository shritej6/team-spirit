Real terminal recordings, 2 January 2027. For the film, not a counted test.
- Run: https://github.com/shritej6/team-spirit/actions/runs/53313283645 (commit 5515114 of change/v5)
- Programs: Virtax 0.1.29 with our patches, change/next 08d4e9f (build.json). Not the final build.
- Where: one GitHub runner, a cluster of one server; two nginx machines web-a and web-b.
- NAME.cast plays in asciinema (90 x 24). NAME.txt is the same text without colours, each line with its second. Nothing is edited.
- A program typed the keys into a real shell. film/check.sh asks both servers from a third machine in another network, through their public addresses. X25519MLKEM768 is the new key exchange, X25519 the old one. `upgrade` is a short script in each machine that runs our shield.
- kill: film/kill-between.py runs the program and sends SIGKILL when it says "changed". `2>/dev/null` hides the longer messages of both programs. Before each of the two recordings both servers were put back to old; this is not shown. After the kill of vx change, the change is given up by hand with `vx change abort`. That line must stay in the film or be said: the recording does not show what happens without it.
- The counted numbers are from another run, 53295346300: script 10 of 10 mixed, vx change 0 of 10.
