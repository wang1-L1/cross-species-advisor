#!/usr/bin/env bash
# Start Streamlit behind the StereNote notebook gateway.
# Base path is read from container env DCS_OPENSANDBOX_URL (never hardcoded).
#
# The gateway forwards a fixed URL to Pod:8888, so whoever holds 8888 *is* the app
# the user sees. This script refuses to start unless the port is genuinely free,
# and stamps static/genpilot_marker.txt so resolve_notebook_app_access can tell
# this app apart from a stale one.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# run_script_file inherits the terminal session cwd, which is often NOT the app
# directory; anchor to the script location so relative app files resolve.
cd "${SCRIPT_DIR}"

APP_FILE="${1:-app_v4.py}"
PORT="${STREAMLIT_PORT:-8888}"
# Optional: full gateway URL for this slot (from backend_algo_ctx extra_port_list[].url).
# When set, overrides DCS_OPENSANDBOX_URL for baseUrlPath resolution.
NOTEBOOK_GATEWAY_URL="${NOTEBOOK_GATEWAY_URL:-}"
PATH_HELPER="${NOTEBOOK_GATEWAY_PATHS_PY:-${SCRIPT_DIR}/notebook_gateway_paths.py}"
FREE_PORT="${NOTEBOOK_FREE_PORT_SH:-${SCRIPT_DIR}/free_notebook_app_port.sh}"

if [[ ! -f "${APP_FILE}" ]]; then
  echo "App file not found: ${SCRIPT_DIR}/${APP_FILE}" >&2
  exit 1
fi

BASE_PATH=""
if [[ -n "${NOTEBOOK_GATEWAY_URL}" ]]; then
  export NOTEBOOK_GATEWAY_URL
fi
if [[ -f "${PATH_HELPER}" ]]; then
  BASE_PATH="$(python3 "${PATH_HELPER}" streamlit)"
fi

if [[ -z "${BASE_PATH}" ]]; then
  echo "Cannot resolve Streamlit baseUrlPath." >&2
  echo "Set NOTEBOOK_GATEWAY_URL (multi-slot) or DCS_OPENSANDBOX_URL in the container." >&2
  exit 1
fi

if [[ -n "${NOTEBOOK_GATEWAY_URL}" ]]; then
  echo "Using Streamlit baseUrlPath=${BASE_PATH} (from NOTEBOOK_GATEWAY_URL)" >&2
else
  echo "Using Streamlit baseUrlPath=${BASE_PATH} (from DCS_OPENSANDBOX_URL)" >&2
fi

# --------------------------------------------------------------- port gate ---

# Tool-independent LISTEN check. Used as the final gate no matter which cleanup
# path ran above, so we never exec on top of an occupied port.
_port_listening() {
  local hex f
  hex="$(printf '%04X' "${PORT}")"
  for f in /proc/net/tcp /proc/net/tcp6; do
    [[ -r "${f}" ]] || continue
    if awk -v p=":${hex}" '
      NR > 1 && $4 == "0A" && index($2, p) == length($2) - length(p) + 1 { found = 1; exit }
      END { exit !found }
    ' "${f}"; then
      return 0
    fi
  done
  return 1
}

if [[ -f "${FREE_PORT}" ]]; then
  if ! bash "${FREE_PORT}" "${PORT}"; then
    echo "FATAL: could not free port ${PORT}. Starting now would leave the gateway" >&2
    echo "serving the previous Web app. Inspect with:" >&2
    echo "  bash ${FREE_PORT} --check ${PORT}" >&2
    exit 1
  fi
else
  echo "WARN: ${FREE_PORT} missing; falling back to port-only cleanup" >&2
  echo "WARN: do not pkill streamlit/node by name — other extra_port_list slots must survive" >&2
  if command -v fuser >/dev/null 2>&1; then
    fuser -k "${PORT}/tcp" 2>/dev/null || true
  elif command -v lsof >/dev/null 2>&1; then
    old_pids="$(lsof -ti "tcp:${PORT}" -sTCP:LISTEN 2>/dev/null || true)"
    [[ -n "${old_pids}" ]] && kill ${old_pids} 2>/dev/null || true
  fi
  sleep 2
fi

if _port_listening; then
  echo "FATAL: port ${PORT} is still LISTENing after cleanup." >&2
  echo "A stale process (often 'node server.js' that survived pkill) still owns it." >&2
  echo "Copy scripts/free_notebook_app_port.sh next to this script and re-run." >&2
  exit 1
fi

# ------------------------------------------------------------------ marker ---

# Served at {access_url}/app/static/genpilot_marker.txt once static serving is on.
# resolve_notebook_app_access reads it to confirm the gateway is showing THIS app.
# Streamlit resolves static/ against the entrypoint's directory, so anchor there;
# with the usual layout (app.py beside start.sh) that is SCRIPT_DIR anyway.
APP_ID="$(basename "${SCRIPT_DIR}")"
STATIC_DIR="$(cd "$(dirname "${APP_FILE}")" && pwd)/static"
mkdir -p "${STATIC_DIR}"
cat > "${STATIC_DIR}/genpilot_marker.txt" <<EOF
${APP_ID}
app_dir=${SCRIPT_DIR}
app_file=${APP_FILE}
app_type=streamlit
started_at=$(date +%s)
pid=$$
EOF
echo "Wrote marker ${STATIC_DIR}/genpilot_marker.txt (id=${APP_ID})" >&2

# exec keeps $$ — the pid recorded in the marker is the serving process.
exec streamlit run "${APP_FILE}" \
  --server.port="${PORT}" \
  --server.address=0.0.0.0 \
  --server.headless=true \
  --server.enableStaticServing=true \
  --server.baseUrlPath="${BASE_PATH}"
