#!/usr/bin/env bash
# Pre-start checks for Streamlit multi-slot Web apps. Exit non-zero on hard failures.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${SCRIPT_DIR}"

APP_FILE="${1:-app.py}"
fail=0

_check() {
  local label="$1"
  shift
  if "$@"; then
    echo "OK  ${label}" >&2
  else
    echo "FAIL ${label}" >&2
    fail=1
  fi
}

_check "streamlit installed" python3 -c "import importlib.util; import sys; sys.exit(0 if importlib.util.find_spec('streamlit') else 1)"
_check "app compiles" python3 -m py_compile "${APP_FILE}"
_check "start.sh exists" test -f "${SCRIPT_DIR}/start.sh"
_check "free_notebook_app_port.sh exists" test -f "${SCRIPT_DIR}/free_notebook_app_port.sh"
_check "notebook_gateway_paths.py exists" test -f "${SCRIPT_DIR}/notebook_gateway_paths.py"
_check "start.sh executable" test -x "${SCRIPT_DIR}/start.sh"
_check "free_port executable" test -x "${SCRIPT_DIR}/free_notebook_app_port.sh"

if [[ -n "${NOTEBOOK_GATEWAY_URL:-}" ]]; then
  echo "INFO NOTEBOOK_GATEWAY_URL=${NOTEBOOK_GATEWAY_URL}" >&2
  _check "gateway path parses (NOTEBOOK_GATEWAY_URL)" python3 "${SCRIPT_DIR}/notebook_gateway_paths.py" streamlit
elif [[ -n "${DCS_OPENSANDBOX_URL:-}" ]]; then
  echo "INFO DCS_OPENSANDBOX_URL=${DCS_OPENSANDBOX_URL}" >&2
  _check "gateway path parses (DCS_OPENSANDBOX_URL)" python3 "${SCRIPT_DIR}/notebook_gateway_paths.py" streamlit
else
  echo "WARN neither NOTEBOOK_GATEWAY_URL nor DCS_OPENSANDBOX_URL set (start.sh will fail at runtime)" >&2
fi

exit "${fail}"
