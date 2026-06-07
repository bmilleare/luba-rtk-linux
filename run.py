#!/usr/bin/env python3
"""
Linux launcher for Mammotion's LubaBaseStationUpgrade RTK firmware tool.

This runs the *vendor's own* program bytecode (client/, qttoy/, msgbus/ — all
unmodified Python 3.10 .pyc extracted from the official Windows build) on Linux.
The only thing this launcher adds is a tiny compatibility shim for one Windows
API the vendor calls unconditionally at import time.

Nothing in the flashing protocol, firmware, or device handshake is altered.
"""
import os
import sys
import asyncio

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

# --- Windows-API compatibility shim -----------------------------------------
# qttoy/backstage.py does, at module load:
#     asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
# That class only exists on Windows. On Linux the default policy already uses a
# selector event loop, so aliasing it is behaviourally equivalent.
if not hasattr(asyncio, "WindowsSelectorEventLoopPolicy"):
    asyncio.WindowsSelectorEventLoopPolicy = asyncio.DefaultEventLoopPolicy

# qttoy.AppData.set_name() stores config under os.path.join(os.getenv('APPDATA'),
# app_name). APPDATA is Windows-only; point it at the XDG data dir on Linux so
# the tool keeps its config in ~/.local/share/LubaBaseStationTools/.
os.environ.setdefault("APPDATA", os.path.expanduser("~/.local/share"))

# client.InstallSerialDriverWorker.install_ch341_by_inf() shells out to the
# Windows driver installer:  pnputil /add-driver CH341SER.INF /install
# It runs this unconditionally on startup and, on Linux, dies with
# FileNotFoundError('pnputil') before the UI unlocks the "Upgrade" button.
# On Linux the CH341 driver (ch341.ko) is already in the kernel, so installing
# it is genuinely a no-op. Put a no-op `pnputil` on PATH so the "driver install"
# reports success and the flow proceeds. (This does not touch the flash path,
# which is a separate worker, BaseMcuUpgradeWorker, that never calls pnputil.)
if sys.platform != "win32":
    _shim_bin = os.path.join(ROOT, ".shim-bin")
    os.makedirs(_shim_bin, exist_ok=True)
    _pnputil = os.path.join(_shim_bin, "pnputil")
    if not os.path.exists(_pnputil):
        with open(_pnputil, "w") as _fh:
            _fh.write("#!/bin/sh\n"
                      "# Linux no-op: the CH341 driver (ch341.ko) is already "
                      "provided by the kernel; nothing to install.\n"
                      "exit 0\n")
        os.chmod(_pnputil, 0o755)
    os.environ["PATH"] = _shim_bin + os.pathsep + os.environ.get("PATH", "")
# ---------------------------------------------------------------------------

import marshal


def _load_pyc(path):
    with open(path, "rb") as fh:
        return marshal.loads(fh.read()[16:])  # skip 16-byte CPython 3.7+ .pyc header


def main():
    code = _load_pyc(os.path.join(ROOT, "LubaBaseStationUpgrade.pyc"))
    g = {
        "__name__": "__main__",
        "__file__": os.path.join(ROOT, "LubaBaseStationUpgrade.py"),
        "__builtins__": __builtins__,
    }
    exec(code, g)


if __name__ == "__main__":
    main()
