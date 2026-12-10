"""Blender XYZ-euler degrees (Z-up, right-handed) -> Unreal (roll, pitch, yaw) degrees, with UE Y = -Blender Y. Pure Python; run this file to self-check.
UE matrix = S R S (S = diag(1,-1,1)); FRotationMatrix rows: X axis = (CP CY, CP SY, SP), Y row z = -SR CP, Z row z = CR CP.
Result: yaw = -rz, pitch = -ry, roll = rx for single-axis turns (the landmark importer's yaw=-rz is the yaw case)."""
import math
import random


def _mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def blender_matrix(rx, ry, rz):
    """Blender XYZ euler (X applied first): R = Rz Ry Rx, radians"""
    cx, sx, cy, sy, cz, sz = math.cos(rx), math.sin(rx), math.cos(ry), math.sin(ry), math.cos(rz), math.sin(rz)
    return _mul([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]], _mul([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]], [[1, 0, 0], [0, cx, -sx], [0, sx, cx]]))


def ue_matrix(roll, pitch, yaw):
    """column-vector matrix whose columns are UE's FRotationMatrix basis rows (radians)"""
    sp, cp, sy, cy, sr, cr = math.sin(pitch), math.cos(pitch), math.sin(yaw), math.cos(yaw), math.sin(roll), math.cos(roll)
    rows = [[cp * cy, cp * sy, sp], [sr * sp * cy - cr * sy, sr * sp * sy + cr * cy, -sr * cp], [-(cr * sp * cy + sr * sy), cy * sr - cr * sp * sy, cr * cp]]
    return [[rows[j][i] for j in range(3)] for i in range(3)]


def to_ue(rot_deg):
    """[rx, ry, rz] Blender degrees -> (roll, pitch, yaw) UE degrees"""
    m = blender_matrix(*(math.radians(v) for v in rot_deg))
    m = [[m[i][j] * (-1 if (i == 1) != (j == 1) else 1) for j in range(3)] for i in range(3)]      # S R S
    yaw = math.atan2(m[1][0], m[0][0])
    pitch = math.asin(max(-1.0, min(1.0, m[2][0])))
    roll = math.atan2(-m[2][1], m[2][2])
    return tuple(math.degrees(v) for v in (roll, pitch, yaw))


def _check():
    near = lambda a, b: all(abs(x - y) < 1e-6 for x, y in zip(a, b))
    assert near(to_ue([0, 0, 0]), (0, 0, 0))
    assert near(to_ue([0, 0, 30]), (0, 0, -30))           # yaw = -rz (landmark importer)
    assert near(to_ue([0, 20, 0]), (0, -20, 0))           # nose-down in Blender = negative UE pitch
    assert near(to_ue([15, 0, 0]), (15, 0, 0))
    assert near(to_ue([0, 0, 180]), (0, 0, 180)) or near(to_ue([0, 0, 180]), (0, 0, -180))
    random.seed(1)
    for _ in range(200):                                   # round trip: UE rotator rebuilds S R S, i.e. maps every axis like the mirrored Blender turn
        r = [random.uniform(-80, 80) for _ in range(3)]
        b = blender_matrix(*(math.radians(v) for v in r))
        want = [[b[i][j] * (-1 if (i == 1) != (j == 1) else 1) for j in range(3)] for i in range(3)]
        got = ue_matrix(*(math.radians(v) for v in to_ue(r)))
        assert all(abs(got[i][j] - want[i][j]) < 1e-9 for i in range(3) for j in range(3)), r
    # a Blender +X-forward prop yawed 90 deg CCW (towards +Y north) must face UE -Y (north in UE) after conversion
    yaw = to_ue([0, 0, 90])[2]
    f = ue_matrix(0, 0, math.radians(yaw))
    assert abs(f[0][0]) < 1e-9 and abs(f[1][0] + 1) < 1e-9
    print("nm_rot self-check OK")


if __name__ == "__main__":
    _check()
