#!/usr/bin/env python3
"""Check and execute Rynix regressions with the installed native Ryn compiler."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
PORTABLE = ("math_check", "physics_check", "geometry_check", "time_check", "projection_check", "transform_check")
RESOURCE_CPU = ("quick_start", "camera_check", "cpu_3d", "features_check")
WINDOWS_NATIVE = ("window_smoke", "graphics_smoke", "native_3d_smoke", "audio_smoke")
LINUX_NATIVE = ("window_smoke", "graphics_smoke", "linux_native_smoke", "audio_smoke")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", default=os.environ.get("RYN_COMPILER", "ryn"))
    parser.add_argument("--all", action="store_true", help="check/build every example, including Win32/Vulkan")
    parser.add_argument("--native", action="store_true", help="also execute native window/Vulkan/audio regressions")
    args = parser.parse_args()
    if args.native and os.name != "nt" and not sys.platform.startswith("linux"):
        parser.error("--native requires Linux or Windows")
    compiler = args.compiler
    if Path(compiler).exists():
        compiler = str(Path(compiler).resolve())

    def run(*arguments):
        print("+", compiler, *arguments, flush=True)
        result = subprocess.run([compiler, *arguments], cwd=ROOT, check=False, timeout=120)
        if result.returncode:
            raise SystemExit(result.returncode if result.returncode > 0 else 1)

    supported = os.name == "nt" or sys.platform.startswith("linux")
    native = WINDOWS_NATIVE if os.name == "nt" else LINUX_NATIVE
    check_all = args.all or supported
    projects = sorted(path.name for path in (ROOT / "examples").iterdir() if path.is_dir()) if check_all else PORTABLE
    try:
        for unit in ("src/math.ryn", "src/procgen.ryn", "src/core.ryn", "tests/unit_tests.ryn"):
            run("test", unit)
        for name in projects:
            run("check", f"examples/{name}")
            run("build", f"examples/{name}", "--release")
        executions = PORTABLE + (RESOURCE_CPU if supported else ()) + (native if args.native else ())
        for name in executions:
            run("run", f"examples/{name}", "--release")
    except subprocess.TimeoutExpired as error:
        print(f"Timed out after {error.timeout} seconds: {error.cmd}", file=sys.stderr)
        return 1
    except OSError as error:
        print(f"Could not run compiler {compiler}: {error}", file=sys.stderr)
        return 1
    print(f"Rynix checks passed: {len(projects)} projects, {len(executions)} regression programs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
