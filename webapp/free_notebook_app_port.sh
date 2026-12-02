#!/usr/bin/env bash
# Release the notebook Web app port (default 8888) before starting a new app.
#
# Why this exists: StereNote Pods often ship without ss / netstat / lsof / fuser,
# and `ss -tlnp | grep 8888 || echo FREE` then prints FREE for a *busy* port.
# A stale `node server.js` keeps LISTEN, the new Streamlit fails to bind, and the
# gateway URL (fixed to Pod:8888) keeps serving the previous app.
#
# Port-based lookup is authoritative and always available: /proc/net/tcp gives the
# listening socket inode, /proc/<pid>/fd gives the owner — including processes that
# merely inherited the listening fd and whose cmdline looks nothing like a web app.
#
# Usage:
#   free_notebook_app_port.sh [PORT]          # free port (exit 1 if still busy)
#   free_notebook_app_port.sh --check [PORT]  # report only (exit 1 if busy)
#
# Exit codes: 0 free / 1 still busy / 2 bad argument / 3 cannot determine (no /proc)
set -uo pipefail

CHECK_ONLY=false
PORT="8888"

if [[ "${1:-}" == "--check" ]]; then
  CHECK_ONLY=true
  PORT="${2:-8888}"
elif [[ -n "${1:-}" ]]; then
  PORT="$1"
fi

if ! [[ "${PORT}" =~ ^[0-9]+$ ]] || (( PORT < 1 || PORT > 65535 )); then
  echo "Invalid port: ${PORT}" >&2
  exit 2
fi

PORT_HEX="$(printf '%04X' "${PORT}")"
# Never signal ourselves or the start.sh that invoked us; a stale holder from an
# earlier run is never an ancestor of this process, so nothing killable is lost.
SELF_PID="$$"
PARENT_PID="${PPID:-0}"

_log() {
  echo "[free_port:${PORT}] $*" >&2
}

# ---------------------------------------------------------------- discovery ---

_have() {
  command -v "$1" >/dev/null 2>&1
}

_pids_from_ss() {
  _have ss || return 0
  ss -H -ltnp "sport = :${PORT}" 2>/dev/null \
    | grep -oE 'pid=[0-9]+' \
    | cut -d= -f2
}

_pids_from_lsof() {
  _have lsof || return 0
  lsof -ti "tcp:${PORT}" -sTCP:LISTEN 2>/dev/null
}

_pids_from_fuser() {
  _have fuser || return 0
  fuser "${PORT}/tcp" 2>/dev/null | tr ' ' '\n'
}

# LISTEN socket inodes for PORT from /proc/net/tcp{,6}. State 0A == TCP_LISTEN;
# without that filter an outbound connection from the same local port would match.
_listen_inodes_from_proc_net() {
  local f
  for f in /proc/net/tcp /proc/net/tcp6; do
    [[ -r "${f}" ]] || continue
    awk -v hexport=":${PORT_HEX}" '
      NR > 1 && $4 == "0A" && index($2, hexport) == length($2) - length(hexport) + 1 {
        if ($10 != "0") print $10
      }
    ' "${f}" 2>/dev/null
  done
}

# find -lname uses glob rules; unescaped [inode] is a character class, not literal
# brackets, so socket:[3178] would never match the link text socket:[3178].
_find_lname_socket_inode() {
  local inode="$1"
  printf 'socket:[[]%s[]]' "${inode}"
}

# Map socket inodes -> owning PIDs. Single pass over /proc so cost stays
# O(processes * fds) instead of re-scanning per inode.
_pids_owning_inodes() {
  local inodes="$1"
  [[ -n "${inodes//[[:space:]]/}" ]] || return 0

  local inode
  if _have find; then
    local find_expr=()
    for inode in ${inodes}; do
      (( ${#find_expr[@]} > 0 )) && find_expr+=(-o)
      find_expr+=(-lname "$(_find_lname_socket_inode "${inode}")")
    done
    (( ${#find_expr[@]} > 0 )) || return 0
    find /proc/[0-9]*/fd \( "${find_expr[@]}" \) -print 2>/dev/null \
      | awk -F/ '{print $3}'
    return 0
  fi

  # No find(1): scan /proc by hand. Keep the inode set in a shell string so the
  # per-fd membership test stays a builtin match instead of forking grep.
  local haystack="|"
  for inode in ${inodes}; do
    haystack+="${inode}|"
  done

  local pid_dir fd target
  for pid_dir in /proc/[0-9]*; do
    [[ -d "${pid_dir}/fd" ]] || continue
    for fd in "${pid_dir}"/fd/*; do
      target="$(readlink "${fd}" 2>/dev/null)" || continue
      [[ "${target}" == socket:\[*\] ]] || continue
      inode="${target#socket:[}"
      inode="${inode%]}"
      if [[ "${haystack}" == *"|${inode}|"* ]]; then
        echo "${pid_dir##*/}"
        break
      fi
    done
  done
}

_pids_from_proc_net() {
  _pids_owning_inodes "$(_listen_inodes_from_proc_net)"
}

# True when a LISTEN socket exists on PORT, regardless of whether the owning PID
# could be resolved. "Cannot attribute" must never be reported as "free".
_port_has_listen_socket() {
  [[ -n "$(_listen_inodes_from_proc_net | head -1)" ]]
}

_collect_pids() {
  {
    _pids_from_ss
    _pids_from_lsof
    _pids_from_fuser
    _pids_from_proc_net
  } 2>/dev/null \
    | grep -E '^[0-9]+$' \
    | grep -vx -e "${SELF_PID}" -e "${PARENT_PID}" \
    | sort -un
}

_cmdline_of() {
  local pid="$1"
  if [[ -r "/proc/${pid}/cmdline" ]]; then
    tr '\0' ' ' < "/proc/${pid}/cmdline" | sed 's/ *$//'
  fi
}

# ------------------------------------------------------------------ killing ---

_kill_pids() {
  local sig="$1" pid
  shift
  for pid in "$@"; do
    [[ -n "${pid}" ]] || continue
    [[ "${pid}" != "${SELF_PID}" && "${pid}" != "${PARENT_PID}" ]] || continue
    kill "-${sig}" "${pid}" 2>/dev/null || true
  done
}

_kill_port_holders() {
  if _have fuser; then
    fuser -k "${PORT}/tcp" 2>/dev/null || true
  fi
  local pids
  pids="$(_collect_pids | tr '\n' ' ')"
  if [[ -n "${pids// /}" ]]; then
    _log "TERM -> ${pids}"
    _kill_pids TERM ${pids}
    sleep 1
    pids="$(_collect_pids | tr '\n' ' ')"
    if [[ -n "${pids// /}" ]]; then
      _log "KILL -> ${pids}"
      _kill_pids KILL ${pids}
    fi
  fi
}

# ---------------------------------------------------------------- reporting ---

# A missing tool is only fatal when *every* detection path is gone. Reporting
# "free" because nothing could look is exactly the bug this script exists to fix.
_check_detection_available() {
  local missing=() have_proc=false
  _have ss || missing+=("ss")
  _have lsof || missing+=("lsof")
  _have fuser || missing+=("fuser")
  [[ -r /proc/net/tcp || -r /proc/net/tcp6 ]] && have_proc=true

  if (( ${#missing[@]} > 0 )); then
    _log "note: ${missing[*]} unavailable in this container"
  fi
  if [[ "${have_proc}" == true ]]; then
    (( ${#missing[@]} > 0 )) && _log "note: falling back to /proc/net/tcp inode lookup"
    return 0
  fi
  if (( ${#missing[@]} < 3 )); then
    _log "note: /proc/net/tcp unreadable; relying on available tools only"
    return 0
  fi
  _log "FATAL: no ss/lsof/fuser and /proc/net/tcp unreadable — port state cannot be determined"
  _log "Refusing to report the port as free. Install iproute2/lsof/psmisc or grant /proc access."
  return 1
}

# 0 = busy, 1 = free. Never conflates "cannot tell" with "free".
_report_status() {
  local pids pid desc
  pids="$(_collect_pids | tr '\n' ' ')"
  if [[ -z "${pids// /}" ]]; then
    if _port_has_listen_socket; then
      _log "port ${PORT} is LISTENing but the owning PID could not be resolved"
      return 0
    fi
    _log "port ${PORT} is free"
    return 1
  fi
  _log "port ${PORT} is in use by PID(s): ${pids}"
  for pid in ${pids}; do
    desc="$(_cmdline_of "${pid}")"
    _log "  pid ${pid}: ${desc:-<unknown>}"
  done
  return 0
}

_port_still_busy() {
  [[ -n "$(_collect_pids | head -1)" ]] || _port_has_listen_socket
}

# --------------------------------------------------------------------- main ---

if ! _check_detection_available; then
  exit 3
fi

if [[ "${CHECK_ONLY}" == true ]]; then
  if _report_status; then
    exit 1
  fi
  exit 0
fi

_log "releasing port ${PORT} (hex ${PORT_HEX})"

# Kill only the PIDs that actually LISTEN on PORT. Never pkill by cmdline
# ("streamlit run", "node server.js", …): extra_port_list slots (web:7999 /
# web1:8999 / web2:9999) run concurrently in the same Pod, and a name
# match would take down every slot. Skip the whole path when the port is
# already free so first-launch does not pay the TERM/KILL sleeps.
if ! _port_still_busy; then
  _log "port ${PORT} is already free; nothing to clean up"
  exit 0
fi

_kill_port_holders
sleep 2

if _port_still_busy; then
  _log "port ${PORT} still busy after first pass — retrying"
  _kill_port_holders
  sleep 2
fi

if _port_still_busy; then
  _report_status
  _log "FAILED: port ${PORT} still occupied; starting now would keep serving the OLD app"
  exit 1
fi

_log "port ${PORT} is free"
exit 0
