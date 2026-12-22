TERMUX_BOOTSTRAP_PREFIX="/data/data/com.termux/files/usr"

run_with_termux_prefix() {
  local prefix="${PREFIX:-${TERMUX_PREFIX:-}}"
  local proot_bin="${PROOT_BIN:-$prefix/bin/proot}"
  [[ -n "$prefix" && -d "$prefix" ]] || {
    echo "PREFIX must point to the app-private bootstrap" >&2
    return 2
  }
  [[ -x "$proot_bin" ]] || {
    echo "PRoot host binary not found: $proot_bin" >&2
    return 3
  }
  [[ $# -gt 0 ]] || {
    echo "Command is required for the Termux-prefix compatibility run" >&2
    return 4
  }

  # Present the bootstrap's compiled path only inside this app-owned PRoot process tree.
  "$proot_bin" --bind="$prefix:$TERMUX_BOOTSTRAP_PREFIX" "$@"
}
