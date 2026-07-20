from __future__ import annotations

import argparse
import time


def main() -> int:
    parser = argparse.ArgumentParser(description="Read Quest data without controlling a robot")
    parser.add_argument("--seconds", type=float, default=10.0)
    parser.add_argument("--print-hz", type=float, default=1.0)
    args = parser.parse_args()
    if args.print_hz <= 0:
        parser.error("--print-hz must be greater than 0")

    try:
        import xrobotoolkit_sdk as xrt
    except ImportError as exc:
        raise SystemExit(
            "xrobotoolkit_sdk is not installed. Run scripts/install_xr_binding.ps1 first."
        ) from exc

    xrt.init()
    deadline = time.monotonic() + args.seconds
    last_timestamp = None
    next_print = 0.0
    samples = 0
    try:
        while time.monotonic() < deadline:
            timestamp = xrt.get_time_stamp_ns()
            if timestamp != last_timestamp:
                samples += 1
                last_timestamp = timestamp
                now = time.monotonic()
                if now >= next_print:
                    print(
                        f"timestamp={timestamp} "
                        f"right={xrt.get_right_controller_pose()} "
                        f"grip={xrt.get_right_grip():.3f} "
                        f"trigger={xrt.get_right_trigger():.3f}"
                    )
                    next_print = now + 1.0 / args.print_hz
            time.sleep(0.01)
    finally:
        xrt.close()

    if samples == 0 or not last_timestamp:
        print("No Quest frames received. Start PC Service, connect Quest, then enable Controller + Send.")
        return 2
    print(f"Received {samples} changing Quest frames.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
