import asyncio
import binascii
import random
import sys
import time

try:
    from framebuf import FrameBuffer as F

    FrameBuffer = F
except ImportError:

    class FB:
        pass

    FrameBuffer: type["F"] = FB  # type: ignore
try:
    from collections.abc import Callable, Generator
    from typing import Any, Self
except ImportError:
    pass

from math import acos, atan2, ceil, cos, floor, pi, sin, sqrt

TICKMODE_TICKABLE = 0
TICKMODE_INHERIT = 1
TICKMODE_ALWAYS = 2
TICKMODE_NEVER = 3

CHARLIB: dict[str, list[list[int]]] = {
    char: [[(row >> column) & 1 for column in range(8)] for row in glyph]
    for char, glyph in {
        " ": (0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00),
        "!": (0x18, 0x3C, 0x3C, 0x18, 0x18, 0x00, 0x18, 0x00),
        '"': (0x36, 0x36, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00),
        "#": (0x36, 0x36, 0x7F, 0x36, 0x7F, 0x36, 0x36, 0x00),
        "$": (0x0C, 0x3E, 0x03, 0x1E, 0x30, 0x1F, 0x0C, 0x00),
        "%": (0x00, 0x63, 0x33, 0x18, 0x0C, 0x66, 0x63, 0x00),
        "&": (0x1C, 0x36, 0x1C, 0x6E, 0x3B, 0x33, 0x6E, 0x00),
        "'": (0x06, 0x06, 0x03, 0x00, 0x00, 0x00, 0x00, 0x00),
        "(": (0x18, 0x0C, 0x06, 0x06, 0x06, 0x0C, 0x18, 0x00),
        ")": (0x06, 0x0C, 0x18, 0x18, 0x18, 0x0C, 0x06, 0x00),
        "*": (0x00, 0x66, 0x3C, 0xFF, 0x3C, 0x66, 0x00, 0x00),
        "+": (0x00, 0x0C, 0x0C, 0x3F, 0x0C, 0x0C, 0x00, 0x00),
        ",": (0x00, 0x00, 0x00, 0x00, 0x00, 0x0C, 0x0C, 0x06),
        "-": (0x00, 0x00, 0x00, 0x3F, 0x00, 0x00, 0x00, 0x00),
        ".": (0x00, 0x00, 0x00, 0x00, 0x00, 0x0C, 0x0C, 0x00),
        "/": (0x60, 0x30, 0x18, 0x0C, 0x06, 0x03, 0x01, 0x00),
        "0": (0x3E, 0x63, 0x73, 0x7B, 0x6F, 0x67, 0x3E, 0x00),
        "1": (0x0C, 0x0E, 0x0C, 0x0C, 0x0C, 0x0C, 0x3F, 0x00),
        "2": (0x1E, 0x33, 0x30, 0x1C, 0x06, 0x33, 0x3F, 0x00),
        "3": (0x1E, 0x33, 0x30, 0x1C, 0x30, 0x33, 0x1E, 0x00),
        "4": (0x38, 0x3C, 0x36, 0x33, 0x7F, 0x30, 0x78, 0x00),
        "5": (0x3F, 0x03, 0x1F, 0x30, 0x30, 0x33, 0x1E, 0x00),
        "6": (0x1C, 0x06, 0x03, 0x1F, 0x33, 0x33, 0x1E, 0x00),
        "7": (0x3F, 0x33, 0x30, 0x18, 0x0C, 0x0C, 0x0C, 0x00),
        "8": (0x1E, 0x33, 0x33, 0x1E, 0x33, 0x33, 0x1E, 0x00),
        "9": (0x1E, 0x33, 0x33, 0x3E, 0x30, 0x18, 0x0E, 0x00),
        ":": (0x00, 0x0C, 0x0C, 0x00, 0x00, 0x0C, 0x0C, 0x00),
        ";": (0x00, 0x0C, 0x0C, 0x00, 0x00, 0x0C, 0x0C, 0x06),
        "<": (0x18, 0x0C, 0x06, 0x03, 0x06, 0x0C, 0x18, 0x00),
        "=": (0x00, 0x00, 0x3F, 0x00, 0x00, 0x3F, 0x00, 0x00),
        ">": (0x06, 0x0C, 0x18, 0x30, 0x18, 0x0C, 0x06, 0x00),
        "?": (0x1E, 0x33, 0x30, 0x18, 0x0C, 0x00, 0x0C, 0x00),
        "@": (0x3E, 0x63, 0x7B, 0x7B, 0x7B, 0x03, 0x1E, 0x00),
        "A": (0x0C, 0x1E, 0x33, 0x33, 0x3F, 0x33, 0x33, 0x00),
        "B": (0x3F, 0x66, 0x66, 0x3E, 0x66, 0x66, 0x3F, 0x00),
        "C": (0x3C, 0x66, 0x03, 0x03, 0x03, 0x66, 0x3C, 0x00),
        "D": (0x1F, 0x36, 0x66, 0x66, 0x66, 0x36, 0x1F, 0x00),
        "E": (0x7F, 0x46, 0x16, 0x1E, 0x16, 0x46, 0x7F, 0x00),
        "F": (0x7F, 0x46, 0x16, 0x1E, 0x16, 0x06, 0x0F, 0x00),
        "G": (0x3C, 0x66, 0x03, 0x03, 0x73, 0x66, 0x7C, 0x00),
        "H": (0x33, 0x33, 0x33, 0x3F, 0x33, 0x33, 0x33, 0x00),
        "I": (0x1E, 0x0C, 0x0C, 0x0C, 0x0C, 0x0C, 0x1E, 0x00),
        "J": (0x78, 0x30, 0x30, 0x30, 0x33, 0x33, 0x1E, 0x00),
        "K": (0x67, 0x66, 0x36, 0x1E, 0x36, 0x66, 0x67, 0x00),
        "L": (0x0F, 0x06, 0x06, 0x06, 0x46, 0x66, 0x7F, 0x00),
        "M": (0x63, 0x77, 0x7F, 0x7F, 0x6B, 0x63, 0x63, 0x00),
        "N": (0x63, 0x67, 0x6F, 0x7B, 0x73, 0x63, 0x63, 0x00),
        "O": (0x1C, 0x36, 0x63, 0x63, 0x63, 0x36, 0x1C, 0x00),
        "P": (0x3F, 0x66, 0x66, 0x3E, 0x06, 0x06, 0x0F, 0x00),
        "Q": (0x1E, 0x33, 0x33, 0x33, 0x3B, 0x1E, 0x38, 0x00),
        "R": (0x3F, 0x66, 0x66, 0x3E, 0x36, 0x66, 0x67, 0x00),
        "S": (0x1E, 0x33, 0x07, 0x0E, 0x38, 0x33, 0x1E, 0x00),
        "T": (0x3F, 0x2D, 0x0C, 0x0C, 0x0C, 0x0C, 0x1E, 0x00),
        "U": (0x33, 0x33, 0x33, 0x33, 0x33, 0x33, 0x3F, 0x00),
        "V": (0x33, 0x33, 0x33, 0x33, 0x33, 0x1E, 0x0C, 0x00),
        "W": (0x63, 0x63, 0x63, 0x6B, 0x7F, 0x77, 0x63, 0x00),
        "X": (0x63, 0x63, 0x36, 0x1C, 0x1C, 0x36, 0x63, 0x00),
        "Y": (0x33, 0x33, 0x33, 0x1E, 0x0C, 0x0C, 0x1E, 0x00),
        "Z": (0x7F, 0x63, 0x31, 0x18, 0x4C, 0x66, 0x7F, 0x00),
        "[": (0x1E, 0x06, 0x06, 0x06, 0x06, 0x06, 0x1E, 0x00),
        "\\": (0x03, 0x06, 0x0C, 0x18, 0x30, 0x60, 0x40, 0x00),
        "]": (0x1E, 0x18, 0x18, 0x18, 0x18, 0x18, 0x1E, 0x00),
        "^": (0x08, 0x1C, 0x36, 0x63, 0x00, 0x00, 0x00, 0x00),
        "_": (0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0xFF),
        "a": (0x00, 0x00, 0x1E, 0x30, 0x3E, 0x33, 0x6E, 0x00),
        "b": (0x07, 0x06, 0x06, 0x3E, 0x66, 0x66, 0x3B, 0x00),
        "c": (0x00, 0x00, 0x1E, 0x33, 0x03, 0x33, 0x1E, 0x00),
        "d": (0x38, 0x30, 0x30, 0x3E, 0x33, 0x33, 0x6E, 0x00),
        "e": (0x00, 0x00, 0x1E, 0x33, 0x3F, 0x03, 0x1E, 0x00),
        "f": (0x1C, 0x36, 0x06, 0x0F, 0x06, 0x06, 0x0F, 0x00),
        "g": (0x00, 0x00, 0x6E, 0x33, 0x33, 0x3E, 0x30, 0x1F),
        "h": (0x07, 0x06, 0x36, 0x6E, 0x66, 0x66, 0x67, 0x00),
        "i": (0x0C, 0x00, 0x0E, 0x0C, 0x0C, 0x0C, 0x1E, 0x00),
        "j": (0x30, 0x00, 0x30, 0x30, 0x30, 0x33, 0x33, 0x1E),
        "k": (0x07, 0x06, 0x66, 0x36, 0x1E, 0x36, 0x67, 0x00),
        "l": (0x0E, 0x0C, 0x0C, 0x0C, 0x0C, 0x0C, 0x1E, 0x00),
        "m": (0x00, 0x00, 0x33, 0x7F, 0x7F, 0x6B, 0x63, 0x00),
        "n": (0x00, 0x00, 0x1F, 0x33, 0x33, 0x33, 0x33, 0x00),
        "o": (0x00, 0x00, 0x1E, 0x33, 0x33, 0x33, 0x1E, 0x00),
        "p": (0x00, 0x00, 0x3B, 0x66, 0x66, 0x3E, 0x06, 0x0F),
        "q": (0x00, 0x00, 0x6E, 0x33, 0x33, 0x3E, 0x30, 0x78),
        "r": (0x00, 0x00, 0x3B, 0x6E, 0x66, 0x06, 0x0F, 0x00),
        "s": (0x00, 0x00, 0x3E, 0x03, 0x1E, 0x30, 0x1F, 0x00),
        "t": (0x08, 0x0C, 0x3E, 0x0C, 0x0C, 0x2C, 0x18, 0x00),
        "u": (0x00, 0x00, 0x33, 0x33, 0x33, 0x33, 0x6E, 0x00),
        "v": (0x00, 0x00, 0x33, 0x33, 0x33, 0x1E, 0x0C, 0x00),
        "w": (0x00, 0x00, 0x63, 0x6B, 0x7F, 0x7F, 0x36, 0x00),
        "x": (0x00, 0x00, 0x63, 0x36, 0x1C, 0x36, 0x63, 0x00),
        "y": (0x00, 0x00, 0x33, 0x33, 0x33, 0x3E, 0x30, 0x1F),
        "z": (0x00, 0x00, 0x3F, 0x19, 0x0C, 0x26, 0x3F, 0x00),
        "{": (0x38, 0x0C, 0x0C, 0x07, 0x0C, 0x0C, 0x38, 0x00),
        "|": (0x18, 0x18, 0x18, 0x00, 0x18, 0x18, 0x18, 0x00),
        "}": (0x07, 0x0C, 0x0C, 0x38, 0x0C, 0x0C, 0x07, 0x00),
        "~": (0x6E, 0x3B, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00),
    }.items()
}

if sys.implementation.name == "micropython":
    stamp = lambda: time.ticks_us()
    diff = lambda start, end: time.ticks_diff(end, start)
else:
    stamp = lambda: time.time_ns() / 1000
    diff = lambda start, end: end - start


def uuid():
    data = random.getrandbits(32).to_bytes(16, "little")
    data = bytes([data[0] & 0x0F | 0x40]) + data[1:]
    data = data[:8] + bytes([data[8] & 0x3F | 0x80]) + data[9:]
    hex = binascii.hexlify(data).decode()
    return "-".join([hex[:8], hex[8:12], hex[12:16], hex[16:20], hex[20:]])


def isCoroutine(obj):
    return type(obj).__name__ == "coroutine"


def rotateTo(current: float, target: float, step: float) -> float:
    difference = (target - current + pi) % (2 * pi) - pi
    if abs(difference) <= step:
        return target
    if difference > 0:
        return current + step
    if difference < 0:
        return current - step
    return current


class MatrixUtil:
    @staticmethod
    def rectangle(w, h, c):
        return [[c for _ in range(w)] for _ in range(h)]

    @staticmethod
    def modify(mat: list[list[int]], x, y, c):
        mat[y][x] = c
        return mat

    @staticmethod
    def walk(mat: list[list[int]]):
        for y, line in enumerate(mat):
            for x, color in enumerate(line):
                yield color, x, y


class MathUtil:
    @classmethod
    def cbrt(cls, x):
        if x >= 0:
            return x ** (1.0 / 3.0)
        return -((-x) ** (1.0 / 3.0))

    @classmethod
    def get2Roots(cls, a, b, c, d):
        if abs(a) < 1e-12:
            return cls.get3Roots(b, c, d)
        p = b / a
        q = c / a
        r = d / a
        P = q - p * p / 3.0
        Q = r - p * q / 3.0 + 2.0 * p * p * p / 27.0
        disc = Q * Q / 4.0 + P * P * P / 27.0
        roots = []
        if abs(P) < 1e-12 and abs(Q) < 1e-12:
            roots = [-p / 3.0]
        elif disc > 1e-12:
            sqrt_disc = sqrt(disc)
            u = cls.cbrt(-Q / 2.0 + sqrt_disc)
            v = cls.cbrt(-Q / 2.0 - sqrt_disc)
            roots = [u + v - p / 3.0]
        elif disc < -1e-12:
            m = 2.0 * sqrt(-P / 3.0)
            arg = max(-1.0, min(1.0, 3.0 * Q / (P * m)))
            theta = acos(arg) / 3.0
            for k in range(3):
                roots.append(m * cos(theta - 2.0 * pi * k / 3.0) - p / 3.0)
        else:
            u = cls.cbrt(-Q / 2.0)
            roots = [2.0 * u - p / 3.0, -u - p / 3.0]
        return roots

    @classmethod
    def get3Roots(cls, a, b, c):
        if abs(a) < 1e-12:
            if abs(b) < 1e-12:
                return []
            return [-c / b]
        disc = b * b - 4.0 * a * c
        if disc < 0:
            return []
        sq = sqrt(disc)
        return [(-b + sq) / (2.0 * a), (-b - sq) / (2.0 * a)]

    @classmethod
    def sample3(
        cls,
        p1: "Vec2",
        p2: "Vec2",
        c1: "Vec2",
        c2: "Vec2",
        p: float,
        eps=1e-9,
    ) -> "Vec2":
        d = p1.x
        c = 3.0 * c1.x
        b = 3.0 * c2.x
        a = p2.x - p1.x - 3.0 * c1.x - 3.0 * c2.x
        ts = cls.get2Roots(a, b, c, d - p)
        best = None
        for t in ts:
            if -eps <= t <= 1.0 + eps:
                t = min(max(t, 0.0), 1.0)
                mt = 1.0 - t
                y = (
                    p1.y
                    + 3.0 * c1.y * t * mt * mt
                    + 3.0 * c2.y * t * t * mt
                    + (p2.y - p1.y - 3.0 * c1.y - 3.0 * c2.y) * t * t * t
                )
                if best is None or y < best.y:
                    best = Vec2(p, y)
        if best is None:
            raise (
                ValueError(
                    "Unable to resolve curve",
                )
            )
        return best

    @classmethod
    def average(cls, valuesAndWeights: list[tuple[float, float]]):
        totalWeight = 0
        totalSum = 0
        for value, weight in valuesAndWeights:
            totalSum += value * weight
            totalWeight += weight
        if totalWeight == 0:
            raise (
                ValueError(
                    "Invalid weight",
                )
            )
        return totalSum / totalWeight


class Transform:
    @staticmethod
    def matMul(a, b):
        return [
            [sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)]
            for i in range(3)
        ]

    @staticmethod
    def matInv(m):
        det = (
            m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1])
            - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
            + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0])
        )
        if det == 0:
            raise (
                ValueError(
                    "Singular matrix",
                )
            )
        inv = 1.0 / det
        return [
            [
                (m[1][1] * m[2][2] - m[1][2] * m[2][1]) * inv,
                -(m[0][1] * m[2][2] - m[0][2] * m[2][1]) * inv,
                (m[0][1] * m[1][2] - m[0][2] * m[1][1]) * inv,
            ],
            [
                -(m[1][0] * m[2][2] - m[1][2] * m[2][0]) * inv,
                (m[0][0] * m[2][2] - m[0][2] * m[2][0]) * inv,
                -(m[0][0] * m[1][2] - m[0][2] * m[1][0]) * inv,
            ],
            [
                (m[1][0] * m[2][1] - m[1][1] * m[2][0]) * inv,
                -(m[0][0] * m[2][1] - m[0][1] * m[2][0]) * inv,
                (m[0][0] * m[1][1] - m[0][1] * m[1][0]) * inv,
            ],
        ]

    @staticmethod
    def matIdentity():
        return [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]

    @staticmethod
    def translate(tx, ty):
        return [[1.0, 0.0, float(tx)], [0.0, 1.0, float(ty)], [0.0, 0.0, 1.0]]

    @staticmethod
    def rotate(rad):
        c, s = cos(rad), sin(rad)
        return [[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]]

    @staticmethod
    def scale(sx, sy):
        return [[float(sx), 0.0, 0.0], [0.0, float(sy), 0.0], [0.0, 0.0, 1.0]]

    @staticmethod
    def trs(position, rotation, scale):
        return Transform.matMul(
            Transform.translate(position.x, position.y),
            Transform.matMul(
                Transform.rotate(rotation),
                Transform.scale(scale.x, scale.y),
            ),
        )

    @staticmethod
    def rotateAround(rad, cx, cy):
        T1 = Transform.translate(cx, cy)
        R = Transform.rotate(rad)
        T2 = Transform.translate(-cx, -cy)
        return Transform.matMul(T1, Transform.matMul(R, T2))

    @staticmethod
    def compose(M, T):
        return Transform.matMul(M, T)

    @staticmethod
    def decompose(M) -> "tuple[Vec2, float, Vec2]":
        pos = Vec2(M[0][2], M[1][2])
        sx = Vec2(M[0][0], M[1][0]).length()
        sy = Vec2(M[0][1], M[1][1]).length()
        if sx != 0:
            angle = atan2(M[1][0] / sx, M[0][0] / sx)
        elif sy != 0:
            angle = atan2(M[1][1] / sy, -M[0][1] / sy)
        else:
            angle = 0.0
        return pos, angle, Vec2(sx, sy)

    @staticmethod
    def invRigid(M):
        c, s = M[0][0], M[1][0]
        tx, ty = M[0][2], M[1][2]
        return [[c, s, -(c * tx + s * ty)], [-s, c, (s * tx - c * ty)], [0.0, 0.0, 1.0]]

    @staticmethod
    def transformGrid(grid, M, fast_inv=False):
        h = len(grid)
        w = len(grid[0])
        Minv = Transform.invRigid(M) if fast_inv else Transform.matInv(M)
        a00, a01, a02 = Minv[0]
        a10, a11, a12 = Minv[1]
        m00, m01, m02 = M[0]
        m10, m11, m12 = M[1]
        corners = [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)]
        xs = [m00 * x + m01 * y + m02 for x, y in corners]
        ys = [m10 * x + m11 * y + m12 for x, y in corners]
        minX, maxX = floor(min(xs)) - 1, ceil(max(xs)) + 1
        minY, maxY = floor(min(ys)) - 1, ceil(max(ys)) + 1
        newW = maxX - minX + 1
        newH = maxY - minY + 1
        ox, oy = -minX, -minY
        out = [[0] * newW for _ in range(newH)]
        for y in range(newH):
            for x in range(newW):
                sx = a00 * (x - ox) + a01 * (y - oy) + a02
                sy = a10 * (x - ox) + a11 * (y - oy) + a12
                ix = floor(sx + 0.5)
                iy = floor(sy + 0.5)
                if 0 <= ix < w and 0 <= iy < h:
                    out[y][x] = grid[iy][ix]
        return out, (ox, oy)


class Vec2:
    __slots__ = ("x", "y")

    def __init__(self, x: float = 0, y: float = 0) -> None:
        self.x = x
        self.y = y

    @classmethod
    def zero(cls) -> "Vec2":
        return cls(0, 0)

    @classmethod
    def fromAngle(cls, rad: float) -> "Vec2":
        return cls(cos(rad), sin(rad))

    def __add__(self, other: "Vec2") -> "Vec2":
        return Vec2(self.x + other.x, self.y + other.y)

    def __sub__(self, other: "Vec2") -> "Vec2":
        return Vec2(self.x - other.x, self.y - other.y)

    def __mul__(self, other) -> "Vec2":
        if isinstance(other, Vec2):
            return Vec2(self.x * other.x, self.y * other.y)
        return Vec2(self.x * other, self.y * other)

    def __rmul__(self, other) -> "Vec2":
        return self.__mul__(other)

    def __truediv__(self, other) -> "Vec2":
        if isinstance(other, Vec2):
            return Vec2(self.x / other.x, self.y / other.y)
        return Vec2(self.x / other, self.y / other)

    def __floordiv__(self, other) -> "Vec2":
        if isinstance(other, Vec2):
            return Vec2(self.x // other.x, self.y // other.y)
        return Vec2(self.x // other, self.y // other)

    def __neg__(self) -> "Vec2":
        return Vec2(-self.x, -self.y)

    def __abs__(self) -> float:
        return sqrt(self.x**2 + self.y**2)

    def __len__(self) -> int:
        return round(sqrt(self.x**2 + self.y**2))

    def __iadd__(self, other: "Vec2") -> Self:
        self.x += other.x
        self.y += other.y
        return self

    def __isub__(self, other: "Vec2") -> Self:
        self.x -= other.x
        self.y -= other.y
        return self

    def __imul__(self, other) -> Self:
        if isinstance(other, Vec2):
            self.x *= other.x
            self.y *= other.y
        else:
            self.x *= other
            self.y *= other
        return self

    def __getitem__(self, index: int) -> float:
        return (self.x, self.y)[index]

    def __iter__(self):
        yield self.x
        yield self.y

    def __eq__(self, other) -> bool:
        if isinstance(other, Vec2):
            return self.x == other.x and self.y == other.y
        if isinstance(other, tuple) and len(other) == 2:
            return self.x == other[0] and self.y == other[1]
        return NotImplemented

    def __hash__(self) -> int:
        return hash((self.x, self.y))

    def __bool__(self) -> bool:
        return self.x != 0 or self.y != 0

    def __round__(self):
        return Vec2(round(self.x), round(self.y))

    def dot(self, other: "Vec2") -> float:
        return self.x * other.x + self.y * other.y

    def cross(self, other: "Vec2") -> float:
        return self.x * other.y - self.y * other.x

    def length(self) -> float:
        return sqrt(self.x * self.x + self.y * self.y)

    def normalized(self) -> "Vec2":
        m = self.length()
        if m == 0:
            return Vec2(0, 0)
        return Vec2(self.x / m, self.y / m)

    def normalized2(self, length: float) -> "Vec2":
        m = self.length()
        if m == 0:
            return Vec2(0, 0)
        return Vec2(self.x / m * length, self.y / m * length)

    def rotated(self, radians: float) -> "Vec2":
        c, s = cos(radians), sin(radians)
        return Vec2(self.x * c - self.y * s, self.x * s + self.y * c)

    def distance(self, other: "Vec2") -> float:
        return (self - other).length()

    def angle(self) -> float:
        return atan2(self.y, self.x)

    def __repr__(self) -> str:
        return f"({self.x}, {self.y})"


class ClockFlag:
    def __init__(self, cooldown: float) -> None:
        self.cd: float = cooldown
        self.timeScale: float = 1.0
        self.lastTick = stamp()

    def eplased(self) -> float:
        return diff(self.lastTick, stamp()) / 1000000

    def canFlag(self) -> bool:
        return self.eplased() >= self.cd / self.timeScale

    def flag(self) -> bool:
        if self.canFlag():
            self.lastTick = stamp()
            return True
        else:
            return False


class EventSubscriber:
    def __init__(self) -> None:
        self.clients: list[Callable] = []

    def subscribe(self, cb):
        self.clients.append(cb)
        return self

    def unsubscribe(self, cb):
        if cb in self.clients:
            self.clients.remove(cb)

    def emit(self, *data):
        for sub in self.clients:
            result = sub(*data)
            if isCoroutine(result):
                asyncio.create_task(result)

    async def wait(self):
        fu = asyncio.get_running_loop().create_future()

        def cb(*data):
            if not fu.done():
                fu.set_result(data)

        self.subscribe(cb)
        fu.add_done_callback(lambda _: self.unsubscribe(cb))
        return await fu


class BaseTexture:
    def points(self) -> list[list[int]]:
        return []

    def getSize(self) -> Vec2:
        txt = self.points()
        w = max(len(line) for line in txt)
        h = len(txt)
        return Vec2(w, h)

    def __str__(self) -> str:
        img = self.points()
        return "\n".join("".join([" ", "*"][x] for x in line) for line in img)


class MatrixTexture(BaseTexture):
    def __init__(self, matrix: list[list[int]]) -> None:
        self.matrix = matrix

    def points(self) -> list[list[int]]:
        return self.matrix

    @staticmethod
    def loadText(text: str, foreground: str) -> "MatrixTexture":
        return MatrixTexture(
            [[int(x == foreground) for x in line] for line in text.split()]
        )

    @staticmethod
    def loadFile(fp: str, foreground: str) -> "MatrixTexture":
        with open(fp, encoding="utf8") as f:
            return MatrixTexture.loadText(f.read(), foreground)


class TextTexture(BaseTexture):
    ALIGN_LEFT = (0.0, 0.0)
    ALIGN_CENTER = (0.5, 0.5)
    ALIGN_RIGHT = (1.0, 1.0)

    def __init__(
        self,
        text: str,
        aligner: tuple[float, float] = ALIGN_LEFT,
        charlib: dict[str, list[list[int]]] | None = None,
        charSize: tuple[int, int] = (8, 8),
    ) -> None:
        cw, ch = charSize
        self.text = text
        self.aligner = aligner
        self.charlib = charlib or CHARLIB
        self.charSize = (cw, ch)
        self.FILLCHAR = MatrixUtil.rectangle(cw - 2, ch - 2, 1)

    def getLines(self) -> list[str]:
        return self.text.split("\n")

    def getRegion(self) -> tuple[int, int]:
        lines = self.getLines()
        return (max(len(line) for line in lines), len(lines))

    def points(self) -> list[list[int]]:
        anchor, offset = self.aligner
        regionW, regionH = self.getRegion()
        charW, charH = self.charSize
        rectW, rectH = regionW * charW, regionH * charH
        cursorX, cursorY = (0, 0)
        result = MatrixUtil.rectangle(rectW, rectH, 0)
        for line in self.getLines():
            lineW = len(line) * charW
            cursorX = floor(rectW * anchor - lineW * offset)
            for char in line:
                for color, x, y in MatrixUtil.walk(
                    self.charlib.get(char, self.FILLCHAR)
                ):
                    result = MatrixUtil.modify(result, x + cursorX, y + cursorY, color)
                cursorX += charW
            cursorY += charH
        return result


class RectTexture(BaseTexture):
    def __init__(self, w: int, h: int) -> None:
        self.w = w
        self.h = h

    def points(self) -> list[list[int]]:
        topRow: list[int] = [1] * self.w
        bottomRow: list[int] = [1] * self.w
        midRow: list[int] = [1] + [0] * (self.w - 2) + [1]
        return [topRow] + [list(midRow) for _ in range(self.h - 2)] + [bottomRow]


class Node:
    def __init__(self, name: str | None = None, group: list[str] | None = None) -> None:
        self.name: str = name or uuid()
        self.inGroups: list[str] = group or []
        self.children: list[Node] = []
        self.parent: Node | SceneTree | None = None
        self.onAddChild = EventSubscriber()
        self.onRemoveChild = EventSubscriber()
        self.tickMode = TICKMODE_INHERIT
        self.prepared = False
        self.freed = False
        self.components: list[BaseComponent] = []
        self.position = Vec2(0, 0)
        self.rotation: float = 0.0
        self.scale = Vec2(1, 1)
        self.visible = True

        @self.onAddChild.subscribe
        def _(child, _):
            if isinstance(self.parent, Node):
                self.parent.onAddChild.emit(child, True)
            elif isinstance(self.parent, SceneTree):
                self.parent.onNodeEnter.emit(child)

    def findChild(self, path: str | list[str]) -> "Node | None":
        parts = path.split("/") if isinstance(path, str) else path
        for child in self.children:
            if child.name == parts[0]:
                del parts[0]
                if len(parts) > 0:
                    return child.findChild(parts)
                else:
                    return child
        return None

    def findComponent(self, type: type) -> "BaseComponent | None":
        for c in self.components:
            if isinstance(c, type):
                return c
        return None

    def getParent(self) -> "Node|None":
        if isinstance(self.parent, Node):
            return self.parent
        else:
            return None

    @property
    def position(self) -> Vec2:
        return self._position

    @position.setter
    def position(self, value: Vec2):
        if value is getattr(self, "_position", None):
            return
        self._position = Vec2(value.x, value.y)

    @property
    def scale(self) -> Vec2:
        return self._scale

    @scale.setter
    def scale(self, value: Vec2):
        if value is getattr(self, "_scale", None):
            return
        self._scale = Vec2(value.x, value.y)

    def getGlobalTransform(self) -> "tuple[Vec2, float, Vec2]":
        M = Transform.matIdentity()
        node: Node | SceneTree | None = self
        while isinstance(node, Node):
            local = Transform.trs(node.position, node.rotation, node.scale)
            M = Transform.matMul(local, M)
            node = node.parent
        return Transform.decompose(M)

    def isVisible(self) -> bool:
        if isinstance(self.parent, Node):
            return self.visible and self.parent.isVisible()
        else:
            return self.visible

    def addComponent(self, component: "BaseComponent"):
        component.node = self
        self.components.append(component)
        return self

    def addChild(self, child: "Node"):
        if child.parent is not None:
            raise (
                ValueError(
                    "The node already has a parent.",
                )
            )
        child.parent = self
        self.children.append(child)
        self.onAddChild.emit(child, False)
        return self

    def disconnect(self, child: "Node"):
        if child not in self.children:
            return
        child.parent = None
        self.children.remove(child)
        self.onRemoveChild.emit(child)
        return self

    def free(self):
        if self.freed:
            return
        parent = self.getParent()
        if parent is not None:
            parent.disconnect(self)
        self.freed = True

    def assertIsValid(self):
        if self.freed:
            raise (
                ValueError(
                    "The node is already freed.",
                )
            )

    def seekTree(self) -> "SceneTree|None":
        if isinstance(self.parent, SceneTree):
            return self.parent
        elif isinstance(self.parent, Node):
            return self.parent.seekTree()
        else:
            return None

    def walk(self, beforeChildren: bool = False) -> "Generator[Node]":
        if beforeChildren:
            yield self
        for child in self.children:
            yield from child.walk(beforeChildren)
        if not beforeChildren:
            yield self

    def prepare(self, force: bool = False):
        if not force and self.prepared:
            return
        self.prepared = False
        for c in self.children:
            c.prepare(force)
        for c in self.components:
            c.prepare()
        self.prepared = True

    def canTick(self) -> bool:
        if self.tickMode == TICKMODE_NEVER:
            return False
        elif self.tickMode == TICKMODE_ALWAYS or (
            self.tickMode == TICKMODE_INHERIT
            and isinstance(self.parent, Node)
            and self.parent.canTick()
        ):
            return True
        if isinstance(self.parent, Node):
            return self.parent.canTick()
        elif isinstance(self.parent, SceneTree):
            return not self.parent.paused
        else:
            return False

    def tick(self, delta: float):
        for c in self.children:
            c.tick(delta)
        if self.canTick():
            for c in self.components:
                c.tick(delta)

    def render(self, screen: "Screen"):
        if not self.isVisible():
            return
        for c in self.components:
            txt = c.draw(screen)
            yield from txt


class BaseComponent:
    def __init__(self) -> None:
        self.node = Node()

    def prepare(self):
        pass

    def tick(self, delta: float):
        pass

    def draw(self, screen: "Screen") -> "Generator[tuple[BaseTexture, Vec2]|None]":
        yield


class AnimatorComponent(BaseComponent):
    LOOPTYPE_STOP = 0
    LOOPTYPE_HEADLOOP = 1
    LOOPTYPE_TAILLOOP = 2

    class InvalidAnimator(Exception):
        pass

    class Animation:
        class Track:
            def __init__(
                self,
                obj: object,
                attrKey: str,
                points: list[tuple[float, float, Vec2, Vec2]],
                blendWeight: float = 1,
            ) -> None:
                if len(points) < 1:
                    raise (
                        ValueError(
                            "At least one point",
                        )
                    )
                self.obj = obj
                self.attrKey = attrKey
                self.points = sorted(points, key=lambda x: x[0])
                self.weight = blendWeight
                ft, fv, _, _ = self.points[0]
                if ft > 0:
                    self.points.insert(
                        0, AnimatorComponent.Animation.Track.createKey(0, fv)
                    )
                et, ev, _, _ = self.points[-1]
                if et < 1:
                    self.points.append(
                        AnimatorComponent.Animation.Track.createKey(1, ev)
                    )

            def sample(self, progress: float):
                if progress > 1 or progress < 0:
                    raise (
                        ValueError(
                            f"Must sample within 0~1, got {progress}",
                        )
                    )
                region = 0
                while self.points[region][0] < progress:
                    region += 1
                region -= 1
                (lt, lv, _, lcout), (rt, rv, rcin, _) = (
                    self.points[region],
                    self.points[region + 1],
                )
                return MathUtil.sample3(
                    Vec2(lt, lv),
                    Vec2(rt, rv),
                    lcout,
                    rcin,
                    progress,
                ).y

            @staticmethod
            def createKey(
                p: float = 0,
                v: float = 0,
                cin: Vec2 | None = None,
                cout: Vec2 | None = None,
            ) -> tuple[float, float, Vec2, Vec2]:
                return (p, v, cin or Vec2.zero(), cout or Vec2.zero())

        def __init__(
            self,
            duration: float,
            tracks: list[Track],
            loopType: int | None = None,
        ) -> None:
            self.duration = duration
            self.tracks = tracks
            self.loopType = loopType or AnimatorComponent.LOOPTYPE_STOP

        def sample(self, tick: float):
            progress = 0
            if self.loopType == AnimatorComponent.LOOPTYPE_STOP:
                progress = tick / self.duration
            elif self.loopType == AnimatorComponent.LOOPTYPE_HEADLOOP:
                progress = tick - tick % self.duration
            elif self.loopType == AnimatorComponent.LOOPTYPE_TAILLOOP:
                pass
            else:
                raise (
                    AnimatorComponent.InvalidAnimator(
                        "Invalid loop type",
                    )
                )
            # ----------对象,         键,  各个轨道,    值,   权重
            pairs: dict[object, dict[str, list[tuple[float, float]]]] = {}
            for track in self.tracks:
                if track.obj not in pairs:
                    pairs[track.obj] = {}
                if track.attrKey not in pairs[track.obj]:
                    pairs[track.obj][track.attrKey] = []
                pairs[track.obj][track.attrKey].append(
                    (track.sample(progress), track.weight)
                )
                # -------对象,         键,   值
            result: dict[object, dict[str, float]] = {}
            for obj, pair in pairs.items():
                value: dict[str, float] = {}
                for key in pair:
                    value[key] = MathUtil.average(pair[key])
                result[obj] = value
            return result

    def __init__(self, animations: dict[str, Animation]) -> None:
        super().__init__()
        self.animations = animations
        self.playing: str | None = None
        self.startTick = 0
        self.elapsed = 0
        self.timeScale = 1
        self.onAnimationFinished = EventSubscriber()
        self.onAnimationLooped = EventSubscriber()
        self.loopedTimes = 0

    def tick(self, delta: float):
        anim = self.getPlayingAnimation()
        if anim is None:
            return
        self.elapsed = diff(self.startTick, stamp()) * self.timeScale / 1000000
        if anim.loopType == AnimatorComponent.LOOPTYPE_STOP:
            if self.elapsed > anim.duration:
                return self.stop()
        elif (
            anim.loopType == AnimatorComponent.LOOPTYPE_HEADLOOP
            or anim.loopType == AnimatorComponent.LOOPTYPE_TAILLOOP
        ):
            if self.elapsed > anim.duration * self.loopedTimes:
                self.loopedTimes += 1
                self.onAnimationLooped.emit(anim, self.loopedTimes)
        else:
            raise (
                AnimatorComponent.InvalidAnimator(
                    "Invalid loop type",
                )
            )
        self.applyCurrent(self.elapsed)

    def getPlayingAnimation(self) -> Animation | None:
        if self.playing is None:
            return None
        return self.animations[self.playing]

    def applyCurrent(self, tick: float):
        anim = self.getPlayingAnimation()
        if anim is None:
            raise (
                AnimatorComponent.InvalidAnimator(
                    "Not playing animation",
                )
            )
        frame = anim.sample(tick)
        for obj, pair in frame.items():
            for key, value in pair.items():
                parts = key.split(".")
                ir = obj
                while len(parts) > 1:
                    ir = getattr(ir, parts.pop(0))
                setattr(ir, parts[0], value)
        return frame

    async def play(self, anim: str):
        if anim not in self.animations:
            raise (
                ValueError(
                    f"Animation not found '{anim}'",
                )
            )
        self.loopedTimes = 0
        self.playing = anim
        self.startTick = stamp()
        return await self.onAnimationFinished.wait()

    def stop(self):
        anim = self.getPlayingAnimation()
        if anim is None:
            return
        self.applyCurrent(anim.duration)
        self.onAnimationFinished.emit(anim)
        self.playing = None


class SpriteComponent(BaseComponent):
    def __init__(self, texture: BaseTexture) -> None:
        super().__init__()
        self.texture = texture

    def draw(self, screen: "Screen"):
        matrix, origin = Transform.transformGrid(
            self.texture.points(),
            Transform.translate(*(-self.texture.getSize() / 2)),
        )
        yield (MatrixTexture(matrix), Vec2(*origin))


class CameraComponent(BaseComponent):
    def __init__(self) -> None:
        super().__init__()
        self.autoSet = False

    def prepare(self):
        self.setCurrent()

    def setCurrent(self):
        tree = self.node.seekTree()
        if tree is None:
            self.autoSet = True
        else:
            tree.camera = self.node
        return self


class InitComponent(BaseComponent):
    def __init__(
        self,
        position: Vec2 | None = None,
        scale: Vec2 | None = None,
        rotation: float = 0,
        visible: bool = True,
    ) -> None:
        super().__init__()
        self.pos = Vec2(position.x, position.y) if position is not None else Vec2.zero()
        self.rot = rotation
        self.scl = Vec2(scale.x, scale.y) if scale is not None else Vec2(1, 1)
        self.visible = visible

    def prepare(self):
        self.node.position = self.pos
        self.node.rotation = self.rot
        self.node.scale = self.scl
        self.node.visible = self.visible


class ColliderComponent(BaseComponent):
    class Collision:
        node: Node
        component: "ColliderComponent"
        overlapped: MatrixTexture

    def __init__(self, shape: BaseTexture, physical: bool = True) -> None:
        super().__init__()
        self.shape = shape
        self.physical = physical
        self.onCollide = EventSubscriber()
        self.activeCollisions: list[ColliderComponent] = []

    @staticmethod
    def makeWorldMatrix(node: Node):
        pos, rot, scale = node.getGlobalTransform()
        return Transform.trs(pos, rot, scale)

    @staticmethod
    def makeCollision(
        node: Node,
        component: "ColliderComponent",
        overlapped: MatrixTexture,
    ) -> "ColliderComponent.Collision":
        collision = ColliderComponent.Collision()
        collision.node = node
        collision.component = component
        collision.overlapped = overlapped
        return collision

    @staticmethod
    def computeOverlap(
        source: "ColliderComponent",
        target: "ColliderComponent",
    ) -> "list[list[int]] | None":
        sourceRows = source.shape.points()
        targetRows = target.shape.points()
        if not sourceRows or not targetRows:
            return None
        sourceHeight = len(sourceRows)
        sourceWidth = max(len(row) for row in sourceRows)
        targetHeight = len(targetRows)
        targetWidth = max(len(row) for row in targetRows)
        if sourceWidth == 0 or targetWidth == 0:
            return None
        sourceMatrix = ColliderComponent.makeWorldMatrix(source.node)
        targetMatrix = ColliderComponent.makeWorldMatrix(target.node)
        sourceDet = (
            sourceMatrix[0][0] * sourceMatrix[1][1]
            - sourceMatrix[0][1] * sourceMatrix[1][0]
        )
        targetDet = (
            targetMatrix[0][0] * targetMatrix[1][1]
            - targetMatrix[0][1] * targetMatrix[1][0]
        )
        if sourceDet == 0 or targetDet == 0:
            return None
        targetMatrix = Transform.matInv(targetMatrix)
        mask = [[0] * sourceWidth for idx in range(sourceHeight)]
        hit = False
        for rowIndex in range(sourceHeight):
            row = sourceRows[rowIndex]
            for colIndex in range(len(row)):
                if not row[colIndex]:
                    continue
                localX = colIndex + 0.5 - sourceWidth / 2
                localY = sourceHeight / 2 - (rowIndex + 0.5)
                worldX = (
                    sourceMatrix[0][0] * localX
                    + sourceMatrix[0][1] * localY
                    + sourceMatrix[0][2]
                )
                worldY = (
                    sourceMatrix[1][0] * localX
                    + sourceMatrix[1][1] * localY
                    + sourceMatrix[1][2]
                )
                targetX = (
                    targetMatrix[0][0] * worldX
                    + targetMatrix[0][1] * worldY
                    + targetMatrix[0][2]
                )
                targetY = (
                    targetMatrix[1][0] * worldX
                    + targetMatrix[1][1] * worldY
                    + targetMatrix[1][2]
                )
                pixelX = floor(targetX + targetWidth / 2)
                pixelY = floor(-targetY + targetHeight / 2)
                if (
                    0 <= pixelX < targetWidth
                    and 0 <= pixelY < targetHeight
                    and pixelX < len(targetRows[pixelY])
                    and targetRows[pixelY][pixelX]
                ):
                    mask[rowIndex][colIndex] = 1
                    hit = True
        return mask if hit else None

    def getCollisions(self) -> "list[ColliderComponent.Collision]":
        tree = self.node.seekTree()
        if tree is None:
            return []
        collisions = []
        for node in tree.root.walk(True):
            if node is self.node:
                continue
            for component in node.components:
                if not isinstance(component, ColliderComponent):
                    continue
                mask = ColliderComponent.computeOverlap(self, component)
                if mask is not None:
                    collisions.append(
                        ColliderComponent.makeCollision(
                            node, component, MatrixTexture(mask)
                        )
                    )
        return collisions

    def emitCollision(
        self,
        collision: "ColliderComponent.Collision",
        otherCollision: "ColliderComponent.Collision | None" = None,
    ):
        self.onCollide.emit(collision)
        if otherCollision is None:
            other = collision.component
            otherMask = ColliderComponent.computeOverlap(other, self)
            if otherMask is None:
                return
            otherCollision = ColliderComponent.makeCollision(
                self.node, self, MatrixTexture(otherMask)
            )
        collision.component.onCollide.emit(otherCollision)

    def hasActiveCollision(self, component: "ColliderComponent") -> bool:
        for active in self.activeCollisions:
            if active is component:
                return True
        return False

    def addActiveCollision(self, component: "ColliderComponent"):
        if not self.hasActiveCollision(component):
            self.activeCollisions.append(component)
        if not component.hasActiveCollision(self):
            component.activeCollisions.append(self)

    def removeActiveCollision(self, component: "ColliderComponent"):
        for active in self.activeCollisions[:]:
            if active is component:
                self.activeCollisions.remove(active)
        for active in component.activeCollisions[:]:
            if active is self:
                component.activeCollisions.remove(active)

    def updateActiveCollisions(
        self, collisions: "list[ColliderComponent.Collision]"
    ) -> "list[ColliderComponent.Collision]":
        for active in self.activeCollisions[:]:
            stillColliding = False
            for collision in collisions:
                if collision.component is active:
                    stillColliding = True
                    break
            if not stillColliding:
                self.removeActiveCollision(active)
        newlyCollisions = []
        for collision in collisions:
            if not self.hasActiveCollision(collision.component):
                self.addActiveCollision(collision.component)
                newlyCollisions.append(collision)
        return newlyCollisions

    def move(self, offset: Vec2) -> "ColliderComponent.Collision | None":
        oldPosition = Vec2(self.node.position.x, self.node.position.y)
        currentCollisions = self.getCollisions()
        self.node.position = self.node.position + offset
        collisions = self.getCollisions()
        blocked = None
        if self.physical:
            for collision in collisions:
                if not collision.component.physical:
                    continue
                existed = False
                for currentCollision in currentCollisions:
                    if currentCollision.component is collision.component:
                        existed = True
                        break
                if not existed:
                    blocked = collision
                    break
        if blocked is not None:
            otherCollision = None
            otherMask = ColliderComponent.computeOverlap(blocked.component, self)
            if otherMask is not None:
                otherCollision = ColliderComponent.makeCollision(
                    self.node, self, MatrixTexture(otherMask)
                )
            self.node.position = oldPosition
            finalCollisions = currentCollisions
            hasBlocked = False
            for currentCollision in currentCollisions:
                if currentCollision.component is blocked.component:
                    hasBlocked = True
                    break
            if not hasBlocked:
                finalCollisions = currentCollisions + [blocked]
            newlyCollisions = self.updateActiveCollisions(finalCollisions)
            for collision in newlyCollisions:
                if collision is blocked:
                    self.emitCollision(collision, otherCollision)
                else:
                    self.emitCollision(collision)
            return blocked
        newlyCollisions = self.updateActiveCollisions(collisions)
        for collision in newlyCollisions:
            self.emitCollision(collision)
        if collisions:
            return collisions[0]
        return None


class ScreenDriver(FrameBuffer):
    def getFrameHead(self) -> "Any":
        pass

    def redraw(self):
        pass


class Screen:
    def __init__(
        self,
        driver: ScreenDriver,
        screenSize: Vec2 | None = None,
        tickRate: float = 60,
    ) -> None:
        self.driver = driver
        self.screenSize = screenSize or Vec2(128, 64)
        self.tickRate = tickRate

    def drawTexture(self, position: Vec2, txt: BaseTexture):
        image = txt.points()
        w, h = txt.getSize()
        for li in range(int(h)):
            line = image[li]
            for ci in range(int(w)):
                if ci >= len(line):
                    break
                color = line[ci]
                x, y = int(ci - position.x), int(li - position.y)
                self.driver.pixel(x, y, color or self.driver.pixel(x, y))


class InputAction:
    def __init__(self) -> None:
        self.pressed = False
        self.data = None
        self.onPress = EventSubscriber()
        self.onRelease = EventSubscriber()


class InputDriver:
    def parse(self, input: "Input", *data) -> dict[str, tuple[bool, "Any"]]:
        return {}


class Input:
    def __init__(
        self,
        driver: InputDriver,
        actions: list[str],
    ) -> None:
        self.driver = driver
        self.actions = {k: InputAction() for k in actions}
        self.onPress = EventSubscriber()
        self.onRelease = EventSubscriber()

    def call(self, shrimp: "Shrimp8", *data):
        self.shrimp: Shrimp8 = shrimp
        for action, (pressed, extra) in self.driver.parse(self, *data).items():
            self.actions[action].data = extra
            self.actions[action].pressed = pressed
            if pressed:
                self.actions[action].onPress.emit(extra)
                self.onPress.emit(action, extra)
            else:
                self.actions[action].onRelease.emit(extra)
                self.onRelease.emit(action, extra)

    def getVector(self, up: str, down: str, left: str, right: str):
        return Vec2(
            int(self.actions[right].pressed) - int(self.actions[left].pressed),
            int(self.actions[up].pressed) - int(self.actions[down].pressed),
        ).normalized()

    def getAction(self, name: str):
        return self.actions[name]


class SceneTree:
    def __init__(self, root: Node) -> None:
        if root.parent is not None and isinstance(root.parent, Node):
            raise (
                ValueError(
                    "Can only set headless node to scene root.",
                )
            )
        root.parent = self
        self.paused = False
        self.root = root
        self.camera: None | Node = None
        self.timeElapsed: float = 0
        self.onNodeEnter = EventSubscriber()

        @self.onNodeEnter.subscribe
        def _(child: Node):
            child.prepare()

        for c in root.walk():
            c.prepare()

    def getNodesInGroup(self, group: str):
        for c in self.root.walk():
            if group in c.inGroups:
                yield c


class Shrimp8:
    def __init__(
        self,
        screen: Screen,
        input: Input,
        scene: SceneTree | None = None,
    ) -> None:
        self.scene = scene
        self.screen = screen
        self.input = input
        self.running = False
        self.paused = True
        self.onTick = EventSubscriber()
        self.onFrameHead = EventSubscriber()
        self.onExit = EventSubscriber()
        self.lastFrameTick = 0
        self.frameIndex = 0

    async def run(self):
        self.running = True
        self.paused = False
        self.lastFrameTick = stamp()
        if self.scene is None:
            print("Scene not found, nothing will be rendered.")
        if self.scene is not None and self.scene.camera is None:
            raise (
                ValueError(
                    "Camera not found",
                )
            )
        while self.running:
            self.redraw()
            drawDelta: float = diff(self.lastFrameTick, stamp()) / 1000000
            await asyncio.sleep(max(0, 1.0 / self.screen.tickRate - drawDelta))
            self.onFrameHead.emit(self, self.screen.driver.getFrameHead())
            delta: float = diff(self.lastFrameTick, stamp()) / 1000000
            if not self.paused:
                self.tick(delta)
                if self.scene is not None:
                    self.scene.timeElapsed += delta
                self.lastFrameTick = stamp()
            self.frameIndex += 1
            self.onTick.emit(delta)
        self.onExit.emit()

    def stop(self):
        self.running = False

    def pause(self):
        self.paused = True

    def tick(self, delta: float):
        if self.scene is None:
            return
        self.scene.root.tick(delta)

    def redraw(self):
        self.screen.driver.fill(0)
        if self.running:
            if self.scene is None or self.scene.camera is None:
                return
            camPos, camRot, camScale = self.scene.camera.getGlobalTransform()
            if camScale.x == 0 or camScale.y == 0:
                self.screen.driver.redraw()
                return
            flip = [[1.0, 0.0, 0.0], [0.0, -1.0, 0.0], [0.0, 0.0, 1.0]]
            view = Transform.matMul(
                Transform.translate(
                    self.screen.screenSize.x / 2,
                    self.screen.screenSize.y / 2,
                ),
                Transform.matMul(
                    flip,
                    Transform.matMul(
                        Transform.scale(camScale.x, camScale.y),
                        Transform.matMul(
                            Transform.rotate(-camRot),
                            Transform.translate(-camPos.x, -camPos.y),
                        ),
                    ),
                ),
            )
            for node in self.scene.root.walk(True):
                pos, rot, scale = node.getGlobalTransform()
                if scale.x == 0 or scale.y == 0:
                    continue
                world = Transform.trs(pos, rot, scale)
                for drawCall in node.render(self.screen):
                    if drawCall is None:
                        continue
                    texture, origin = drawCall
                    M = Transform.matMul(
                        view,
                        Transform.matMul(
                            world,
                            Transform.matMul(
                                flip,
                                Transform.translate(-origin.x, -origin.y),
                            ),
                        ),
                    )
                    matrix, offset = Transform.transformGrid(texture.points(), M)
                    self.screen.drawTexture(Vec2(*offset), MatrixTexture(matrix))
        self.screen.driver.redraw()
