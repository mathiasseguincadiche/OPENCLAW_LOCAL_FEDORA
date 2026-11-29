#!/usr/bin/env bash
# Build/check the native adapter; never open a portal, capture, or inject input.
set -Eeuo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd -P)"
# shellcheck disable=SC1091
source /etc/os-release
[[ "${ID:-}" == fedora && "${VERSION_ID:-}" == 45 ]] || {
  echo "ERREUR: Fedora 45 requis pour le pont Wayland." >&2; exit 2;
}
case "${1:---check}" in
  --check) MODE=check ;;
  --install-adapter) MODE=install ;;
  *) echo "Usage: $0 [--check|--install-adapter]" >&2; exit 2 ;;
esac
[[ $# -le 1 ]] || exit 2
if [[ "$MODE" == install && "$EUID" == 0 ]]; then
  echo "ERREUR: installation du pont dans le compte utilisateur uniquement." >&2
  exit 2
fi
pkg-config --exists 'libei-1.0 >= 1.4'
BUILD="$(mktemp -d)"
trap 'rm -rf -- "$BUILD"' EXIT
# pkg-config returns compiler/linker arguments, not shell code.
read -r -a CFLAGS <<< "$(pkg-config --cflags libei-1.0)"
read -r -a LIBS <<< "$(pkg-config --libs libei-1.0)"
cc -std=c11 -Wall -Wextra -Werror -fPIC -shared -Wl,-z,defs \
  "${CFLAGS[@]}" "$ROOT/native/wayland_eis_motion.c" \
  -o "$BUILD/libclawfedora-eis.so" "${LIBS[@]}"
# The system interpreter owns the RPM-provided Gio/GStreamer/Pillow ABI.
# Isolate it from PYTHONPATH, user site packages and the managed Python 3.13 venv.
/usr/bin/python3 -I - "$ROOT" "$BUILD/libclawfedora-eis.so" "$MODE" <<'PY'
import ctypes
import os
import shutil
import stat
import sys
import tempfile
from pathlib import Path

root, binary, mode = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
sys.path.insert(0, str(root / "src"))
import gi
gi.require_version("Gio", "2.0")
gi.require_version("Gst", "1.0")
from gi.repository import Gio, Gst
from PIL import Image
from clawfedora import desktop_native_capture, desktop_native_click, desktop_native_motion
from clawfedora import desktop_native_session

Gst.init(None)
for name in ("pipewiresrc", "capsfilter", "videoconvert", "pngenc", "appsink"):
    if Gst.ElementFactory.find(name) is None:
        raise SystemExit(f"Greffon GStreamer absent: {name}")
if not hasattr(Gio.DBusConnection, "call_with_unix_fd_list_sync"):
    raise SystemExit("Gio sans support de descripteurs Unix")
source = Gst.ElementFactory.make("pipewiresrc")
if source is None or any(source.find_property(p) is None for p in ("fd", "target-object", "path")):
    raise SystemExit("pipewiresrc sans sélection de flux restreint")

library = ctypes.CDLL(str(binary))
callback_type = ctypes.CFUNCTYPE(ctypes.c_int)
for name in ("clawfedora_eis_move", "clawfedora_eis_click"):
    function = getattr(library, name)
    function.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_uint32,
                         ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32, callback_type]
    function.restype = ctypes.c_int
    # Invalid coordinates and a denied callback must fail before any connection.
    if function(-1, b"atlas", 640, 480, 640, 0, callback_type(lambda: 1)) != 2:
        raise SystemExit("Coordonnées invalides acceptées")
    if function(-1, b"atlas", 640, 480, 1, 1, callback_type(lambda: 0)) != 2:
        raise SystemExit("Consentement absent accepté")

if mode == "install":
    target = Path.home() / desktop_native_motion.ADAPTER
    for parent in reversed(target.parents):
        if parent.is_symlink():
            raise SystemExit("Chemin d'installation lié refusé")
        if not parent.exists():
            parent.mkdir(mode=0o700)
        if not parent.is_dir():
            raise SystemExit("Parent d'installation invalide")
    if (target.parent.stat().st_uid != os.geteuid()
            or stat.S_IMODE(target.parent.stat().st_mode) & 0o077):
        raise SystemExit("Dossier du pont privé requis")
    if target.is_symlink() or (target.exists() and not target.is_file()):
        raise SystemExit("Destination du pont invalide")
    fd, name = tempfile.mkstemp(prefix=".eis-", dir=target.parent)
    try:
        with os.fdopen(fd, "wb") as output, binary.open("rb") as source_file:
            shutil.copyfileobj(source_file, output)
            output.flush()
            os.fsync(output.fileno())
        os.replace(name, target)
    finally:
        Path(name).unlink(missing_ok=True)
    desktop_native_motion._load_sender()
    desktop_native_motion._load_sender(click=True)

print("WAYLAND_NATIVE_BUILD=PASS qualification=PENDING portal=NOT_RUN")
PY
