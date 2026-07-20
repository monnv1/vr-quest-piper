from __future__ import annotations

import importlib.util
import shutil
import sys
from pathlib import Path


def _status(name: str, ok: bool, detail: str = "") -> bool:
    marker = "OK" if ok else "MISSING"
    suffix = f" - {detail}" if detail else ""
    print(f"[{marker:7}] {name}{suffix}")
    return ok


def main() -> int:
    root = Path(__file__).resolve().parents[2]
    pc_service = Path(r"D:\XRoboToolkit\RoboticsServiceProcess.exe")
    checks = [
        _status("Python 3.10", sys.version_info[:2] == (3, 10), sys.version.split()[0]),
        _status("uv", shutil.which("uv") is not None, shutil.which("uv") or ""),
        _status("Git", shutil.which("git") is not None, shutil.which("git") or ""),
        _status("CMake", shutil.which("cmake") is not None, shutil.which("cmake") or ""),
        _status("ADB", shutil.which("adb") is not None, shutil.which("adb") or ""),
        _status("pyAgxArm", importlib.util.find_spec("pyAgxArm") is not None),
        _status("agx_cando", importlib.util.find_spec("agx_cando") is not None),
        _status(
            "xrobotoolkit_sdk",
            importlib.util.find_spec("xrobotoolkit_sdk") is not None,
            "build with scripts/install_xr_binding.ps1 if missing",
        ),
        _status("config.toml", (root / "config.toml").is_file()),
        _status("PC Service", pc_service.is_file(), str(pc_service)),
    ]
    print("\nADB is only required for installing the Quest APK.")
    return 0 if all(checks[:4] + checks[5:]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
