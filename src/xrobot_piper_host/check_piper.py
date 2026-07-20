from __future__ import annotations

import argparse
import time

from pyAgxArm import AgxArmFactory, ArmModel, PiperFW, create_agx_arm_config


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


def main() -> int:
    parser = argparse.ArgumentParser(description="Read Piper status; never sends motion commands")
    parser.add_argument("--model", choices=MODELS, default="piper")
    parser.add_argument("--firmware", choices=FIRMWARES, default="default")
    parser.add_argument("--channel", default="0")
    parser.add_argument("--seconds", type=float, default=10.0)
    args = parser.parse_args()

    config = create_agx_arm_config(
        robot=MODELS[args.model],
        firmeware_version=FIRMWARES[args.firmware],
        interface="agx_cando",
        channel=args.channel,
        bitrate=1_000_000,
    )
    robot = AgxArmFactory.create_arm(config)
    print("Connecting in read-only diagnostic mode. No enable() or move_*() call is made.")
    robot.connect()
    deadline = time.monotonic() + args.seconds
    received = False
    try:
        while time.monotonic() < deadline:
            joints = robot.get_joint_angles()
            status = robot.get_arm_status()
            if joints is not None or status is not None:
                received = True
                print(f"joints={joints}\nstatus={status}\n")
            time.sleep(0.2)
    finally:
        robot.disconnect()

    if not received:
        print("CAN opened, but no Piper feedback was received. Check power, CAN wiring, channel and mode.")
        return 2
    print("Piper feedback received. Motion remains disabled in config.toml.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
