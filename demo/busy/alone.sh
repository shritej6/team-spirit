# One future as plain processes: its own view of files, network and processes, as
# in demo/nginx-start/alone.sh. Nothing is left when it ends or is stopped.
# usage: sh alone.sh ROOT SPACE STATE HOW COUNT INDEX     as root
# shellcheck shell=sh disable=SC2016 # the words belong to the inner shell
exec unshare --mount --net --pid --fork --kill-child sh -ec '
  ip link set lo up
  mount -t tmpfs tmpfs "$2"
  mkdir "$2/new" "$2/work" "$2/root"
  mount -t overlay -o "lowerdir=$1,upperdir=$2/new,workdir=$2/work" overlay "$2/root"
  mount --rbind /dev "$2/root/dev"
  mount -t proc proc "$2/root/proc"
  root=$2/root; shift 2
  chroot "$root" python3 -B /opt/busy/busy.py given "$@" || exit 1' sh "$@"
