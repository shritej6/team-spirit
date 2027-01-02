# Source this file: points vx at the cluster. Without VIRTAX_API_KEY in the
# environment, the address and key come from the ignored .local-cluster folder.
# It stops the script that sources it when vx, jq or a cluster is missing.
# shellcheck shell=bash
for _tool in vx jq; do
  command -v "$_tool" >/dev/null || { echo "$_tool is not installed" >&2; return 2; }
done
if [ -z "${VIRTAX_API_KEY:-}" ]; then
  # A worktree has no .local-cluster of its own. The main checkout has it.
  _root="$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")"
  [ -r "${_root}/.local-cluster/.virtax-state/api-key" ] || {
    echo "no cluster: set VIRTAX_API and VIRTAX_API_KEY, as README.md says" >&2; return 2; }
  VIRTAX_API="$(cat "${_root}/.local-cluster/address")"
  VIRTAX_API_KEY="$(cat "${_root}/.local-cluster/.virtax-state/api-key")"
  unset _root
fi
unset _tool
export VIRTAX_API VIRTAX_API_KEY
