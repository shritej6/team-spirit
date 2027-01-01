# One future as plain processes, without Virtax and without a container engine:
# its own view of the files, of the network and of the processes, so that many
# run at once. Nothing of it is left when it ends, and nothing is written to disk.
# usage: sh alone.sh ROOT SPACE HOW NUMBER     as root. SPACE is an empty folder.
# shellcheck shell=sh
# The inner shell stays the first process there: as in a machine, it takes in
# the processes that lost their parent.
# shellcheck disable=SC2016 # the words belong to the inner shell
exec unshare --mount --net --pid --fork --kill-child sh -ec '
  ip link set lo up
  mount -t tmpfs tmpfs "$2"
  mkdir "$2/new" "$2/work" "$2/root"
  mount -t overlay -o "lowerdir=$1,upperdir=$2/new,workdir=$2/work" overlay "$2/root"
  mount --rbind /dev "$2/root/dev"
  mount -t proc proc "$2/root/proc"
  chroot "$2/root" python3 -B /opt/nginx-start/timed.py given "$3" "$4" || exit 1' sh "$@"
