from __future__ import annotations

from dataclasses import dataclass
import math


Vector = list[float]
Matrix = list[list[float]]
R_HEADSET_TO_ROBOT: Matrix = [
    [0.0, 0.0, -1.0],
    [-1.0, 0.0, 0.0],
    [0.0, 1.0, 0.0],
]


@dataclass(frozen=True)
class TeleopLimits:
    position_scale: float = 0.5
    grip_threshold: float = 0.9
    control_orientation: bool = False
    watchdog_s: float = 0.15
    max_translation_m: float = 0.15
    max_translation_step_m: float = 0.003
    max_rotation_rad: float = 0.5
    max_rotation_step_rad: float = 0.03

    def __post_init__(self) -> None:
        if self.position_scale < 0.0:
            raise ValueError("position_scale cannot be negative")
        if not 0.0 <= self.grip_threshold <= 1.0:
            raise ValueError("grip_threshold must be between 0 and 1")
        positive = (
            self.watchdog_s,
            self.max_translation_m,
            self.max_translation_step_m,
            self.max_rotation_rad,
            self.max_rotation_step_rad,
        )
        if any(value <= 0.0 for value in positive):
            raise ValueError("watchdog and motion limits must be positive")


@dataclass(frozen=True)
class TeleopOutput:
    fresh: bool
    active: bool
    target_pose: list[float] | None
    hold_requested: bool
    reason: str


def _add(a: Vector, b: Vector) -> Vector:
    return [x + y for x, y in zip(a, b)]


def _subtract(a: Vector, b: Vector) -> Vector:
    return [x - y for x, y in zip(a, b)]


def _scale(vector: Vector, value: float) -> Vector:
    return [value * item for item in vector]


def _norm(vector: Vector) -> float:
    return math.sqrt(sum(item * item for item in vector))


def _limit_norm(vector: Vector, maximum: float) -> Vector:
    norm = _norm(vector)
    return vector if norm <= maximum or norm == 0.0 else _scale(vector, maximum / norm)


def _transpose(matrix: Matrix) -> Matrix:
    return [list(row) for row in zip(*matrix)]


def _matmul(a: Matrix, b: Matrix) -> Matrix:
    b_t = _transpose(b)
    return [[sum(x * y for x, y in zip(row, column)) for column in b_t] for row in a]


def _matvec(matrix: Matrix, vector: Vector) -> Vector:
    return [sum(x * y for x, y in zip(row, vector)) for row in matrix]


def _quat_xyzw_to_matrix(quaternion: Vector) -> Matrix:
    norm = _norm(quaternion)
    if not math.isfinite(norm) or norm < 0.5:
        raise ValueError("invalid XR quaternion")
    x, y, z, w = (item / norm for item in quaternion)
    return [
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ]


def _rpy_to_matrix(rpy: Vector) -> Matrix:
    roll, pitch, yaw = rpy
    cr, sr = math.cos(roll), math.sin(roll)
    cp, sp = math.cos(pitch), math.sin(pitch)
    cy, sy = math.cos(yaw), math.sin(yaw)
    return [
        [cy * cp, cy * sp * sr - sy * cr, cy * sp * cr + sy * sr],
        [sy * cp, sy * sp * sr + cy * cr, sy * sp * cr - cy * sr],
        [-sp, cp * sr, cp * cr],
    ]


def _matrix_to_rpy(matrix: Matrix) -> Vector:
    pitch = math.asin(max(-1.0, min(1.0, -matrix[2][0])))
    if abs(math.cos(pitch)) > 1e-7:
        roll = math.atan2(matrix[2][1], matrix[2][2])
        yaw = math.atan2(matrix[1][0], matrix[0][0])
    else:
        roll = 0.0
        yaw = math.atan2(-matrix[0][1], matrix[1][1])
    return [roll, pitch, yaw]


def _matrix_to_rotvec(matrix: Matrix) -> Vector:
    trace = matrix[0][0] + matrix[1][1] + matrix[2][2]
    angle = math.acos(max(-1.0, min(1.0, (trace - 1.0) / 2.0)))
    if angle < 1e-9:
        return [0.0, 0.0, 0.0]
    axis = [
        matrix[2][1] - matrix[1][2],
        matrix[0][2] - matrix[2][0],
        matrix[1][0] - matrix[0][1],
    ]
    axis_norm = _norm(axis)
    if axis_norm < 1e-7:
        axis = [
            math.sqrt(max(0.0, (matrix[0][0] + 1.0) / 2.0)),
            math.sqrt(max(0.0, (matrix[1][1] + 1.0) / 2.0)),
            math.sqrt(max(0.0, (matrix[2][2] + 1.0) / 2.0)),
        ]
        if matrix[0][1] < 0.0:
            axis[1] = -axis[1]
        if matrix[0][2] < 0.0:
            axis[2] = -axis[2]
        axis_norm = _norm(axis)
    return _scale(axis, angle / axis_norm)


def _rotvec_to_matrix(rotvec: Vector) -> Matrix:
    angle = _norm(rotvec)
    if angle < 1e-9:
        return [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
    x, y, z = (item / angle for item in rotvec)
    sine = math.sin(angle)
    cosine = math.cos(angle)
    one_minus_cosine = 1.0 - cosine
    return [
        [cosine + x * x * one_minus_cosine, x * y * one_minus_cosine - z * sine, x * z * one_minus_cosine + y * sine],
        [y * x * one_minus_cosine + z * sine, cosine + y * y * one_minus_cosine, y * z * one_minus_cosine - x * sine],
        [z * x * one_minus_cosine - y * sine, z * y * one_minus_cosine + x * sine, cosine + z * z * one_minus_cosine],
    ]


class TeleopCore:
    """Pure XR-to-Piper target state machine; it never talks to hardware."""

    def __init__(self, limits: TeleopLimits):
        self.limits = limits
        self._last_timestamp = 0
        self._last_frame_at: float | None = None
        self._active = False
        self._must_release = False
        self._xr_ref_position: Vector | None = None
        self._xr_ref_rotation: Matrix | None = None
        self._flange_ref_position: Vector | None = None
        self._flange_ref_rotation: Matrix | None = None
        self._last_target_position: Vector | None = None
        self._last_target_rotation: Matrix | None = None

    def update(
        self,
        *,
        now: float,
        timestamp: int,
        xr_pose: list[float],
        grip: float,
        flange_pose: list[float],
    ) -> TeleopOutput:
        if timestamp and timestamp != self._last_timestamp:
            self._last_timestamp = timestamp
            self._last_frame_at = now
        fresh = self._last_frame_at is not None and now - self._last_frame_at <= self.limits.watchdog_s

        if not fresh:
            hold = self._deactivate(require_release=True)
            return TeleopOutput(False, False, None, hold, "XR watchdog timeout")

        if (
            len(xr_pose) != 7
            or len(flange_pose) != 6
            or not all(math.isfinite(value) for value in xr_pose + flange_pose)
        ):
            hold = self._deactivate(require_release=True)
            return TeleopOutput(True, False, None, hold, "invalid pose")

        if grip < self.limits.grip_threshold:
            hold = self._deactivate(require_release=False)
            self._must_release = False
            return TeleopOutput(True, False, None, hold, "grip released")

        if self._must_release:
            return TeleopOutput(True, False, None, False, "release grip to re-arm")

        try:
            xr_rotation = _quat_xyzw_to_matrix(xr_pose[3:])
        except ValueError:
            hold = self._deactivate(require_release=True)
            return TeleopOutput(True, False, None, hold, "invalid XR quaternion")

        xr_position = _matvec(R_HEADSET_TO_ROBOT, xr_pose[:3])
        xr_rotation = _matmul(_matmul(R_HEADSET_TO_ROBOT, xr_rotation), _transpose(R_HEADSET_TO_ROBOT))

        if not self._active:
            self._active = True
            self._xr_ref_position = xr_position
            self._xr_ref_rotation = xr_rotation
            self._flange_ref_position = flange_pose[:3]
            self._flange_ref_rotation = _rpy_to_matrix(flange_pose[3:])
            self._last_target_position = flange_pose[:3]
            self._last_target_rotation = self._flange_ref_rotation
            return TeleopOutput(True, True, flange_pose[:], False, "clutch engaged")

        translation = _scale(_subtract(xr_position, self._xr_ref_position), self.limits.position_scale)
        translation = _limit_norm(translation, self.limits.max_translation_m)
        target_position = _add(self._flange_ref_position, translation)
        step = _limit_norm(_subtract(target_position, self._last_target_position), self.limits.max_translation_step_m)
        target_position = _add(self._last_target_position, step)

        if self.limits.control_orientation:
            xr_delta = _matmul(xr_rotation, _transpose(self._xr_ref_rotation))
            total_rotvec = _limit_norm(_matrix_to_rotvec(xr_delta), self.limits.max_rotation_rad)
            target_rotation = _matmul(_rotvec_to_matrix(total_rotvec), self._flange_ref_rotation)
            step_rotation = _matmul(target_rotation, _transpose(self._last_target_rotation))
            step_rotvec = _limit_norm(_matrix_to_rotvec(step_rotation), self.limits.max_rotation_step_rad)
            target_rotation = _matmul(_rotvec_to_matrix(step_rotvec), self._last_target_rotation)
        else:
            target_rotation = self._flange_ref_rotation

        self._last_target_position = target_position
        self._last_target_rotation = target_rotation
        return TeleopOutput(True, True, target_position + _matrix_to_rpy(target_rotation), False, "tracking")

    def _deactivate(self, *, require_release: bool) -> bool:
        was_active = self._active
        self._active = False
        self._must_release = self._must_release or require_release
        self._xr_ref_position = None
        self._xr_ref_rotation = None
        self._flange_ref_position = None
        self._flange_ref_rotation = None
        self._last_target_position = None
        self._last_target_rotation = None
        return was_active
