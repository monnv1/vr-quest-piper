from __future__ import annotations

import argparse
import configparser
from pathlib import Path
import time

from pyAgxArm import AgxArmFactory, ArmModel, PiperFW, create_agx_arm_config

from .teleop_core import TeleopCore, TeleopLimits


MODELS = {
    "piper": ArmModel.PIPER,
    "piper_h": ArmModel.PIPER_H,
    "piper_l": ArmModel.PIPER_L,
    "piper_x": ArmModel.PIPER_X,
}
FIRMWARES = {
    "default": PiperFW.DEFAULT,
    "v183": PiperFW.V183,
    "v188": PiperFW.V188,
    "v189": PiperFW.V189,
}


def _unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def _wait_for_flange(robot, timeout_s: float = 3.0):
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        flange = robot.get_flange_pose()
        if flange is not None:
            return flange
        time.sleep(0.02)
    return None


def _enable_arm(robot, timeout_s: float = 5.0) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if robot.enable():
            return
        time.sleep(0.05)
    raise RuntimeError("Piper enable timed out")


def _assert_arm_safe_to_enable(robot) -> None:
    status = robot.get_arm_status()
    if status is None or not robot.is_ok():
        raise RuntimeError("Piper status feedback is not healthy")
    arm_status = getattr(status.msg.arm_status, "value", status.msg.arm_status)
    if arm_status != 0 or status.msg.err_code != 0:
        raise RuntimeError(
            f"Piper refuses enable: arm_status={status.msg.arm_status}, err_code={status.msg.err_code}"
        )


def _validate_hardware_settings(safety) -> None:
    if safety.getfloat("command_hz") <= 0.0:
        raise ValueError("safety.command_hz must be positive")
    if not 0 <= safety.getint("speed_percent") <= 100:
        raise ValueError("safety.speed_percent must be between 0 and 100")
    if not 0.0 <= safety.getfloat("gripper_max_m") <= 0.1:
        raise ValueError("safety.gripper_max_m must be between 0 and 0.1")
    if not 0.0 <= safety.getfloat("gripper_force_n") <= 3.0:
        raise ValueError("safety.gripper_force_n must be between 0 and 3")


def main() -> int:
    parser = argparse.ArgumentParser(description="Quest to Piper teleoperation (dry-run by default)")
    parser.add_argument("--config", type=Path, default=Path("config.toml"))
    parser.add_argument(
        "--enable-motion",
        action="store_true",
        help="allow hardware motion only when safety.motion_enabled is also true",
    )
    parser.add_argument("--seconds", type=float, default=0.0, help="0 runs until Ctrl+C")
    parser.add_argument("--print-hz", type=float, default=1.0)
    args = parser.parse_args()
    if args.print_hz <= 0 or args.seconds < 0:
        parser.error("--print-hz must be positive and --seconds cannot be negative")

    data = configparser.ConfigParser()
    data.read(args.config, encoding="utf-8")
    quest_cfg = data["quest"]
    piper_cfg = data["piper"]
    safety = data["safety"]
    _validate_hardware_settings(safety)
    if _unquote(quest_cfg.get("controller", "right")) != "right":
        raise SystemExit("The first Piper backend supports only quest.controller = 'right'.")

    motion_allowed = safety.getboolean("motion_enabled") and args.enable_motion
    limits = TeleopLimits(
        position_scale=float(quest_cfg["position_scale"]),
        grip_threshold=float(quest_cfg["grip_threshold"]),
        control_orientation=quest_cfg.getboolean("control_orientation", fallback=False),
        watchdog_s=float(safety["watchdog_ms"]) / 1000.0,
        max_translation_m=float(safety["max_translation_m"]),
        max_translation_step_m=float(safety["max_translation_step_m"]),
        max_rotation_rad=float(safety["max_rotation_rad"]),
        max_rotation_step_rad=float(safety["max_rotation_step_rad"]),
    )
    core = TeleopCore(limits)

    try:
        import xrobotoolkit_sdk as xrt
    except ImportError as exc:
        raise SystemExit("xrobotoolkit_sdk is missing; run scripts/install_xr_binding.ps1") from exc

    arm_config = create_agx_arm_config(
        robot=MODELS[_unquote(piper_cfg["model"])],
        firmeware_version=FIRMWARES[_unquote(piper_cfg["firmware"])],
        interface=_unquote(piper_cfg["interface"]),
        channel=_unquote(piper_cfg["channel"]),
        bitrate=int(piper_cfg["bitrate"]),
    )
    robot = AgxArmFactory.create_arm(arm_config)
    gripper = robot.init_effector(robot.OPTIONS.EFFECTOR.AGX_GRIPPER)
    xrt.init()
    robot.connect()
    print("Mode:", "LIVE MOTION" if motion_allowed else "DRY-RUN (no enable or motion commands)")

    flange = _wait_for_flange(robot)
    if flange is None:
        robot.disconnect()
        xrt.close()
        print("No Piper flange feedback received.")
        return 2

    firmware = robot.get_firmware()
    if firmware:
        print("Piper firmware:", firmware.get("software_version", firmware))

    if motion_allowed:
        _assert_arm_safe_to_enable(robot)
        _enable_arm(robot)
        robot.set_speed_percent(int(safety["speed_percent"]))

    period = 1.0 / float(safety["command_hz"])
    deadline = time.monotonic() + args.seconds if args.seconds else None
    next_tick = time.monotonic()
    next_print = 0.0
    last_gripper = None
    try:
        while deadline is None or time.monotonic() < deadline:
            now = time.monotonic()
            flange = robot.get_flange_pose()
            if flange is None:
                raise RuntimeError("Piper flange feedback was lost")
            timestamp = int(xrt.get_time_stamp_ns())
            grip = float(xrt.get_right_grip())
            trigger = min(1.0, max(0.0, float(xrt.get_right_trigger())))
            output = core.update(
                now=now,
                timestamp=timestamp,
                xr_pose=list(xrt.get_right_controller_pose()),
                grip=grip,
                flange_pose=list(flange.msg),
            )

            if motion_allowed:
                if output.hold_requested:
                    latest = robot.get_flange_pose()
                    if latest is not None:
                        robot.move_p(list(latest.msg))
                elif output.active and output.target_pose is not None:
                    robot.move_p(output.target_pose)

                gripper_target = float(safety["gripper_max_m"]) * (1.0 - trigger)
                if output.active and (last_gripper is None or abs(gripper_target - last_gripper) >= 0.001):
                    gripper.move_gripper_m(gripper_target, float(safety["gripper_force_n"]))
                    last_gripper = gripper_target

            if now >= next_print:
                target = "-" if output.target_pose is None else "[" + ", ".join(f"{v:.3f}" for v in output.target_pose) + "]"
                print(
                    f"fresh={output.fresh} active={output.active} grip={grip:.2f} "
                    f"trigger={trigger:.2f} target={target} reason={output.reason}"
                )
                next_print = now + 1.0 / args.print_hz

            next_tick += period
            time.sleep(max(0.0, next_tick - time.monotonic()))
    except KeyboardInterrupt:
        print("Stopping on Ctrl+C.")
    finally:
        if motion_allowed:
            latest = robot.get_flange_pose()
            if latest is not None:
                robot.move_p(list(latest.msg))
        robot.disconnect()
        xrt.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
