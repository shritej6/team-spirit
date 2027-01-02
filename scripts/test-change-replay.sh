#!/usr/bin/env bash
# Below the seventeenth rules our log must do what the log did before our change: the same
# answer and the same state after every entry. The build without our change makes six logs at
# the sixteenth rules and writes its state after each entry; ours then applies the same bytes.
# usage: test-change-replay.sh CHECKOUT_WITHOUT_THE_CHANGE CHECKOUT_WITH_IT
set -euo pipefail
[ $# = 2 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
before=$(cd "$1" && pwd); ours=$(cd "$2" && pwd)
kept=$(mktemp -d); trap 'rm -r "$kept"' EXIT
name=seventeenth_replay
cp "$ours/cluster/tests/$name.rs" "$before/cluster/tests/$name.rs"
run() { cargo test --locked -p virtax-cluster --test "$name" -- --ignored --exact --nocapture "$1"; }
(cd "$before" && VIRTAX_WRITE_SEVENTEENTH_REPLAY=$kept run the_build_of_the_sixteenth_writes_its_logs_and_what_it_came_to)
[ "$(find "$kept" -name '*.rules-16' -size +0 | wc -l)" = 6 ] || { echo "the older build wrote no logs" >&2; exit 1; }
(cd "$ours" && VIRTAX_SEVENTEENTH_REPLAY=$kept run below_the_seventeenth_rules_this_build_leaves_what_the_one_before_left)
