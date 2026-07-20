import math
import unittest

from xrobot_piper_host.teleop_core import TeleopCore, TeleopLimits


XR_IDENTITY = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0]
FLANGE = [0.3, 0.0, 0.3, 0.0, 0.0, 0.0]


class TeleopCoreTests(unittest.TestCase):
    def setUp(self):
        self.core = TeleopCore(TeleopLimits())

    def test_requires_fresh_nonzero_timestamp(self):
        output = self.core.update(now=1.0, timestamp=0, xr_pose=XR_IDENTITY, grip=1.0, flange_pose=FLANGE)
        self.assertFalse(output.fresh)
        self.assertFalse(output.active)

    def test_grip_clutch_uses_current_flange_as_reference(self):
        output = self.core.update(now=1.0, timestamp=1, xr_pose=XR_IDENTITY, grip=1.0, flange_pose=FLANGE)
        self.assertTrue(output.active)
        self.assertEqual(output.target_pose, FLANGE)

    def test_translation_is_scaled_and_step_limited(self):
        self.core.update(now=1.0, timestamp=1, xr_pose=XR_IDENTITY, grip=1.0, flange_pose=FLANGE)
        moved = [0.1, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0]
        output = self.core.update(now=1.01, timestamp=2, xr_pose=moved, grip=1.0, flange_pose=FLANGE)
        distance = math.dist(output.target_pose[:3], FLANGE[:3])
        self.assertAlmostEqual(distance, 0.003, places=7)

    def test_watchdog_requests_hold_and_requires_release(self):
        self.core.update(now=1.0, timestamp=1, xr_pose=XR_IDENTITY, grip=1.0, flange_pose=FLANGE)
        timed_out = self.core.update(now=1.2, timestamp=1, xr_pose=XR_IDENTITY, grip=1.0, flange_pose=FLANGE)
        self.assertTrue(timed_out.hold_requested)
        blocked = self.core.update(now=1.21, timestamp=2, xr_pose=XR_IDENTITY, grip=1.0, flange_pose=FLANGE)
        self.assertEqual(blocked.reason, "release grip to re-arm")
        released = self.core.update(now=1.22, timestamp=3, xr_pose=XR_IDENTITY, grip=0.0, flange_pose=FLANGE)
        self.assertFalse(released.active)
        rearmed = self.core.update(now=1.23, timestamp=4, xr_pose=XR_IDENTITY, grip=1.0, flange_pose=FLANGE)
        self.assertTrue(rearmed.active)

    def test_invalid_quaternion_deactivates(self):
        invalid = [0.0] * 7
        output = self.core.update(now=1.0, timestamp=1, xr_pose=invalid, grip=1.0, flange_pose=FLANGE)
        self.assertFalse(output.active)
        self.assertEqual(output.reason, "invalid XR quaternion")

    def test_release_requests_hold_only_once(self):
        self.core.update(now=1.0, timestamp=1, xr_pose=XR_IDENTITY, grip=1.0, flange_pose=FLANGE)
        released = self.core.update(now=1.01, timestamp=2, xr_pose=XR_IDENTITY, grip=0.0, flange_pose=FLANGE)
        self.assertTrue(released.hold_requested)
        released_again = self.core.update(now=1.02, timestamp=3, xr_pose=XR_IDENTITY, grip=0.0, flange_pose=FLANGE)
        self.assertFalse(released_again.hold_requested)

    def test_invalid_limits_are_rejected(self):
        with self.assertRaises(ValueError):
            TeleopLimits(watchdog_s=0.0)

    def test_orientation_is_locked_by_default(self):
        flange = [0.3, 0.0, 0.3, 0.2, -0.1, 0.3]
        self.core.update(now=1.0, timestamp=1, xr_pose=XR_IDENTITY, grip=1.0, flange_pose=flange)
        rotated = [0.0, 0.0, 0.0, 0.0, math.sin(math.pi / 4), 0.0, math.cos(math.pi / 4)]
        output = self.core.update(now=1.01, timestamp=2, xr_pose=rotated, grip=1.0, flange_pose=flange)
        for actual, expected in zip(output.target_pose[3:], flange[3:]):
            self.assertAlmostEqual(actual, expected, places=7)


if __name__ == "__main__":
    unittest.main()
