#!/usr/bin/env bash
# Normalize official Web-app helper scripts after copying into an app directory.
# Run once immediately after cp from /public/skills/builtin_skills/cloud-terminal/scripts/
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${SCRIPT_DIR}"

for f in start.sh free_notebook_app_port.sh notebook_gateway_paths.py; do
  [[ -f "${SCRIPT_DIR}/${f}" ]] || continue
  sed -i 's/\r$//' "${SCRIPT_DIR}/${f}" 2>/dev/null || python3 -c "
from pathlib import Path
p = Path('${SCRIPT_DIR}/${f}')
p.write_bytes(p.read_bytes().replace(b'\r\n', b'\n').replace(b'\r', b'\n'))
"
done

chmod +x "${SCRIPT_DIR}/start.sh" "${SCRIPT_DIR}/free_notebook_app_port.sh" 2>/dev/null || true
echo "Prepared Web app scripts in ${SCRIPT_DIR} (LF line endings, +x on .sh)" >&2
