#!/usr/bin/env bash
# Explicit operator-only native desktop entrypoint, separate from the managed venv.
set -Eeuo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd -P)"
case "${1:-}" in
  session) MODULE=desktop_native_session ;;
  capture) MODULE=desktop_native_capture ;;
  motion) MODULE=desktop_native_motion ;;
  click) MODULE=desktop_native_click ;;
  *) echo "Usage: $0 {session|capture|motion|click} [options]" >&2; exit 2 ;;
esac
shift
exec /usr/bin/python3 -I -c '
import runpy
import sys
from pathlib import Path
root, module = Path(sys.argv[1]), sys.argv[2]
sys.path.insert(0, str(root / "src"))
sys.argv = [module, *sys.argv[3:]]
runpy.run_module("clawfedora." + module, run_name="__main__")
' "$ROOT" "$MODULE" "$@"
