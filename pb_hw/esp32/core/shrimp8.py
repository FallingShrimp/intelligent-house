import asyncio
import binascii
import random
import sys
import time

try:
    from framebuf import FrameBuffer as _FrameBuffer
except ImportError:

    class _FallbackFrameBuffer:
        def __init__(self, buffer=None, width=0, height=0, format=0, stride=1):
            pass

    _framebufStub = type(sys)("framebuf")
    _framebufStub.FrameBuffer = _FallbackFrameBuffer
    sys.modules["framebuf"] = _framebufStub

    from framebuf import FrameBuffer as _FrameBuffer


from math import acos, atan2, ceil, cos, floor, pi, sin, sqrt

TICKMODE_TICKABLE = 0
TICKMODE_INHERIT = 1
TICKMODE_ALWAYS = 2
TICKMODE_NEVER = 3

CHARLIB = {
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
    return type(obj).__name__ in ("coroutine", "generator")


def rotateTo(current, target, step):
    difference = (target - current + pi) % (2 * pi) - pi
    if abs(difference) <= step:
        return target
    if difference > 0:
        return current + step
    if difference < 0:
        return current - step
    return current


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
    def sample3(cls, p1, p2, c1, c2, p, eps=1e-9):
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
            raise ValueError("Unable to resolve curve")
        return best


class Vec2:
    __slots__ = ("x", "y")

    def __init__(self, x: float = 0, y: float = 0):
        self.x: float = x
        self.y: float = y

    @classmethod
    def zero(cls):
        return cls(0, 0)

    @classmethod
    def fromAngle(cls, rad):
        return cls(cos(rad), sin(rad))

    def __add__(self, other):
        return Vec2(self.x + other.x, self.y + other.y)

    def __sub__(self, other):
        return Vec2(self.x - other.x, self.y - other.y)

    def __mul__(self, other):
        if isinstance(other, Vec2):
            return Vec2(self.x * other.x, self.y * other.y)
        return Vec2(self.x * other, self.y * other)

    def __rmul__(self, other):
        return self.__mul__(other)

    def __truediv__(self, other):
        if isinstance(other, Vec2):
            return Vec2(self.x / other.x, self.y / other.y)
        return Vec2(self.x / other, self.y / other)

    def __floordiv__(self, other):
        if isinstance(other, Vec2):
            return Vec2(self.x // other.x, self.y // other.y)
        return Vec2(self.x // other, self.y // other)

    def __neg__(self):
        return Vec2(-self.x, -self.y)

    def __abs__(self):
        return sqrt(self.x * self.x + self.y * self.y)

    def __len__(self):
        return round(sqrt(self.x * self.x + self.y * self.y))

    def __iadd__(self, other):
        self.x += other.x
        self.y += other.y
        return self

    def __isub__(self, other):
        self.x -= other.x
        self.y -= other.y
        return self

    def __imul__(self, other):
        if isinstance(other, Vec2):
            self.x *= other.x
            self.y *= other.y
        else:
            self.x *= other
            self.y *= other
        return self

    def __getitem__(self, index):
        return (self.x, self.y)[index]

    def __iter__(self):
        yield self.x
        yield self.y

    def __eq__(self, other):
        if isinstance(other, Vec2):
            return self.x == other.x and self.y == other.y
        if isinstance(other, tuple) and len(other) == 2:
            return self.x == other[0] and self.y == other[1]
        return NotImplemented

    def __hash__(self):
        return hash((self.x, self.y))

    def __bool__(self):
        return self.x != 0 or self.y != 0

    def __round__(self):
        return Vec2(round(self.x), round(self.y))

    def dot(self, other):
        return self.x * other.x + self.y * other.y

    def cross(self, other):
        return self.x * other.y - self.y * other.x

    def length(self):
        return sqrt(self.x * self.x + self.y * self.y)

    def normalized(self):
        m = sqrt(self.x * self.x + self.y * self.y)
        if m == 0:
            return Vec2(0, 0)
        return Vec2(self.x / m, self.y / m)

    def normalized2(self, length):
        m = sqrt(self.x * self.x + self.y * self.y)
        if m == 0:
            return Vec2(0, 0)
        return Vec2(self.x / m * length, self.y / m * length)

    def rotated(self, radians):
        c = cos(radians)
        s = sin(radians)
        return Vec2(self.x * c - self.y * s, self.x * s + self.y * c)

    def distance(self, other):
        dx = self.x - other.x
        dy = self.y - other.y
        return sqrt(dx * dx + dy * dy)

    def angle(self):
        return atan2(self.y, self.x)

    def __repr__(self):
        return f"({self.x}, {self.y})"


class ClockFlag:
    def __init__(self, cooldown):
        self.cd = cooldown
        self.timeScale = 1.0
        self.lastTick = stamp()

    def eplased(self):
        return diff(self.lastTick, stamp()) / 1000000

    def canFlag(self):
        return self.eplased() >= self.cd / self.timeScale

    def flag(self):
        if self.canFlag():
            self.lastTick = stamp()
            return True
        return False


class EventSubscriber:
    def __init__(self):
        self.clients = []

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
        flag = asyncio.Event()
        box = []

        def cb(*data):
            if not flag.is_set():
                box.append(data)
                flag.set()

        self.subscribe(cb)
        await flag.wait()
        self.unsubscribe(cb)
        return box[0]


class Raster:
    __slots__ = ("bits", "h", "vars", "ver", "w")

    def __init__(self):
        self.w = 0
        self.h = 0
        self.bits: bytearray = bytearray()
        self.ver = 0
        self.vars = None

    def update(self, grid):
        h = len(grid)
        w = 0
        for row in grid:
            w = max(w, len(row))
        if w != self.w or h != self.h:
            self.w = w
            self.h = h
            self.bits = bytearray(w * h)
        bits = self.bits
        i = 0
        for row in grid:
            n = len(row)
            j = 0
            while j < n:
                bits[i] = 1 if row[j] else 0
                i += 1
                j += 1
            while j < w:
                bits[i] = 0
                i += 1
                j += 1
        self.ver += 1
        self.vars = None
        return self

    def variant(self, flipH, flipV):
        if not flipH and not flipV:
            return self
        vs = self.vars
        if vs is None:
            vs = self.vars = {}
        key = (flipH, flipV)
        r = vs.get(key)
        if r is None:
            r = Raster()
            w = r.w = self.w
            h = r.h = self.h
            sb = self.bits
            db = r.bits = bytearray(len(sb))
            for y in range(h):
                s = (h - 1 - y if flipV else y) * w
                d = y * w
                if flipH:
                    e = s + w
                    for x in range(w):
                        e -= 1
                        db[d + x] = sb[e]
                else:
                    db[d:d + w] = sb[s:s + w]
            r.ver = self.ver
            vs[key] = r
        return r


class BaseTexture:
    def points(self):
        return []

    def raster(self):
        pts = self.points()
        r = getattr(self, "_raster", None)
        if r is not None and pts is getattr(self, "_rasterPts", None):
            return r
        if r is None:
            r = Raster()
            self._raster = r
        r.update(pts)
        self._rasterPts = pts
        return r

    def getSize(self):
        r = self.raster()
        return Vec2(r.w, r.h)

    def __str__(self):
        return "\n".join("".join([" ", "*"][x] for x in line) for line in self.points())


class MatrixTexture(BaseTexture):
    def __init__(self, matrix):
        self.matrix = matrix

    def points(self):
        return self.matrix

    @staticmethod
    def loadText(text, foreground):
        return MatrixTexture(
            [[int(x == foreground) for x in line] for line in text.split()]
        )

    @staticmethod
    def loadFile(fp, foreground):
        with open(fp, encoding="utf8") as f:
            return MatrixTexture.loadText(f.read(), foreground)


class TextTexture(BaseTexture):
    ALIGN_LEFT = (0.0, 0.0)
    ALIGN_CENTER = (0.5, 0.5)
    ALIGN_RIGHT = (1.0, 1.0)

    def __init__(self, text, aligner=ALIGN_LEFT, charlib=None, charSize=(8, 8)):
        self.text = text
        self.aligner = aligner
        self.charlib = CHARLIB if charlib is None else charlib
        self.charSize = charSize
        self._key = None
        self._mat = []

    def getLines(self):
        return self.text.split("\n")

    def getRegion(self):
        lines = self.getLines()
        w = 0
        for line in lines:
            w = max(w, len(line))
        return (w, len(lines))

    def points(self):
        key = (self.text, self.aligner, self.charSize)
        if key == self._key:
            return self._mat
        anchor, offset = self.aligner
        regionW, regionH = self.getRegion()
        charW, charH = self.charSize
        rectW = regionW * charW
        rectH = regionH * charH
        mat = []
        for _ in range(rectH):
            mat.append([0] * rectW)
        chars = self.charlib
        glyphH = min(8, charH)
        glyphW = min(8, charW)
        cursorY = 0
        for line in self.getLines():
            cursorX = floor(rectW * anchor - len(line) * charW * offset)
            for char in line:
                glyph = chars.get(char)
                if glyph is None:
                    for y in range(1, charH - 1):
                        row = mat[cursorY + y]
                        for x in range(1, charW - 1):
                            row[cursorX + x] = 1
                else:
                    for y in range(glyphH):
                        bits = glyph[y]
                        if not bits:
                            continue
                        row = mat[cursorY + y]
                        for x in range(glyphW):
                            if (bits >> x) & 1:
                                row[cursorX + x] = 1
                cursorX += charW
            cursorY += charH
        self._key = key
        self._mat = mat
        return mat


class RectTexture(BaseTexture):
    def __init__(self, w, h):
        self.w = w
        self.h = h
        self._key = None
        self._mat = []

    def points(self):
        key = (self.w, self.h)
        if key == self._key:
            return self._mat
        topRow = [1] * self.w
        midRow = [1] + [0] * (self.w - 2) + [1]
        mat = [topRow] + [list(midRow) for _ in range(self.h - 2)] + [list(topRow)]
        self._key = key
        self._mat = mat
        return mat


class Node:
    def __init__(self, name=None, group=None):
        self.name = name or uuid()
        self.inGroups = group or []
        self.children = []
        self.parent = None
        self.onAddChild = EventSubscriber()
        self.onRemoveChild = EventSubscriber()
        self.tickMode = TICKMODE_INHERIT
        self.prepared = False
        self.freed = False
        self.components = []
        self._treeCache = None
        self._position = Vec2(0, 0)
        self.rotation = 0.0
        self._scale = Vec2(1, 1)
        self.visible = True
        self._cos = 1.0
        self._sin = 0.0
        self._rotCached = 0.0
        self._wt = [1.0, 0.0, 0.0, 0.0, 1.0, 0.0]
        self._wvalid = False
        self._wv = 0
        self._wpv = -1
        self._wpx = 0.0
        self._wpy = 0.0
        self._wrot = 0.0
        self._wsx = 1.0
        self._wsy = 1.0

        @self.onAddChild.subscribe
        def _(child, _):
            if isinstance(self.parent, Node):
                self.parent.onAddChild.emit(child, True)
            elif isinstance(self.parent, SceneTree):
                self.parent.onNodeEnter.emit(child)

    def world(self):
        parent = self.parent
        if isinstance(parent, Node):
            pw = parent.world()
            p0 = pw[0]
            p1 = pw[1]
            p2 = pw[2]
            p3 = pw[3]
            p4 = pw[4]
            p5 = pw[5]
            pv = parent._wv
        else:
            p0 = 1.0
            p1 = 0.0
            p2 = 0.0
            p3 = 0.0
            p4 = 1.0
            p5 = 0.0
            pv = -1
        pos = self._position
        scl = self._scale
        rot = self.rotation
        px = pos.x
        py = pos.y
        sx = scl.x
        sy = scl.y
        if (
            self._wvalid
            and pv == self._wpv
            and px == self._wpx
            and py == self._wpy
            and rot == self._wrot
            and sx == self._wsx
            and sy == self._wsy
        ):
            return self._wt
        if rot != self._rotCached:
            self._rotCached = rot
            self._cos = cos(rot)
            self._sin = sin(rot)
        c = self._cos
        s = self._sin
        la = c * sx
        lb = -s * sy
        ld = s * sx
        le = c * sy
        wt = self._wt
        wt[0] = p0 * la + p1 * ld
        wt[1] = p0 * lb + p1 * le
        wt[2] = p0 * px + p1 * py + p2
        wt[3] = p3 * la + p4 * ld
        wt[4] = p3 * lb + p4 * le
        wt[5] = p3 * px + p4 * py + p5
        self._wpx = px
        self._wpy = py
        self._wrot = rot
        self._wsx = sx
        self._wsy = sy
        self._wpv = pv
        self._wvalid = True
        self._wv += 1
        return wt

    @property
    def position(self):
        return self._position

    @position.setter
    def position(self, value):
        if value is self._position:
            return
        self._position = Vec2(value.x, value.y)

    @property
    def scale(self):
        return self._scale

    @scale.setter
    def scale(self, value):
        if value is self._scale:
            return
        self._scale = Vec2(value.x, value.y)

    def findChild(self, path):
        parts = path.split("/") if isinstance(path, str) else path
        for child in self.children:
            if child.name == parts[0]:
                del parts[0]
                if len(parts) > 0:
                    return child.findChild(parts)
                return child
        return None

    def findComponent(self, type):
        for c in self.components:
            if isinstance(c, type):
                return c
        return None

    def getParent(self):
        if isinstance(self.parent, Node):
            return self.parent
        return None

    def getGlobalTransform(self):
        w = self.world()
        sx = sqrt(w[0] * w[0] + w[3] * w[3])
        sy = sqrt(w[1] * w[1] + w[4] * w[4])
        if sx != 0:
            angle = atan2(w[3] / sx, w[0] / sx)
        elif sy != 0:
            angle = atan2(w[4] / sy, -w[1] / sy)
        else:
            angle = 0.0
        return Vec2(w[2], w[5]), angle, Vec2(sx, sy)

    def isVisible(self):
        if isinstance(self.parent, Node):
            return self.visible and self.parent.isVisible()
        return self.visible

    def addComponent(self, component):
        component.node = self
        self.components.append(component)
        return self

    def addChild(self, child):
        if child.parent is not None:
            raise ValueError("The node already has a parent.")
        child.parent = self
        child._treeCache = None
        self.children.append(child)
        self.onAddChild.emit(child, False)
        return self

    def disconnect(self, child):
        if child not in self.children:
            return self
        child.parent = None
        child._treeCache = None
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
        for c in self.components:
            c.detach()

    def assertIsValid(self):
        if self.freed:
            raise ValueError("The node is already freed.")

    def seekTree(self):
        tree = self._treeCache
        if tree is not None:
            return tree
        parent = self.parent
        if isinstance(parent, SceneTree):
            tree = parent
        elif isinstance(parent, Node):
            tree = parent.seekTree()
            if tree is None:
                return None
        else:
            return None
        self._treeCache = tree
        return tree

    def walk(self, beforeChildren=False):
        if beforeChildren:
            yield self
        for child in self.children:
            yield from child.walk(beforeChildren)
        if not beforeChildren:
            yield self

    def prepare(self, force=False):
        if not force and self.prepared:
            return
        for c in self.children[:]:
            c.prepare(force)
        for c in self.components:
            c.prepare()
        self.prepared = True

    def canTick(self):
        if self.tickMode == TICKMODE_NEVER:
            return False
        if self.tickMode == TICKMODE_ALWAYS:
            return True
        if isinstance(self.parent, Node):
            return self.parent.canTick()
        if isinstance(self.parent, SceneTree):
            return not self.parent.paused
        return False

    def tick(self, delta):
        for c in self.children[:]:
            c.tick(delta)
        if self.canTick():
            for c in self.components:
                c.tick(delta)


_DETACHED_NODE = Node()


class BaseComponent:
    def __init__(self):
        self.node: Node = _DETACHED_NODE

    def prepare(self):
        pass

    def tick(self, delta):
        pass

    def detach(self):
        pass

    def draw(self, screen, a, b, c, d, e, f):
        pass


class AnimatorComponent(BaseComponent):
    LOOPTYPE_STOP = 0
    LOOPTYPE_HEADLOOP = 1
    LOOPTYPE_TAILLOOP = 2

    class InvalidAnimator(Exception):
        pass

    class Animation:
        class Track:
            def __init__(self, obj, attrKey, points: list, blendWeight=1):
                if len(points) < 1:
                    raise ValueError("At least one point")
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

            def sample(self, progress):
                if progress > 1 or progress < 0:
                    raise ValueError(f"Must sample within 0~1, got {progress}")
                region = 0
                points = self.points
                while points[region][0] < progress:
                    region += 1
                region -= 1
                lt, lv, _, lcout = points[region]
                rt, rv, rcin, _ = points[region + 1]
                return MathUtil.sample3(
                    Vec2(lt, lv), Vec2(rt, rv), lcout, rcin, progress
                ).y

            @staticmethod
            def createKey(p=0, v=0, cin=None, cout=None):
                return (p, v, cin or Vec2.zero(), cout or Vec2.zero())

        def __init__(self, duration, tracks, loopType=None):
            self.duration = duration
            self.tracks = tracks
            self.loopType = (
                AnimatorComponent.LOOPTYPE_STOP if loopType is None else loopType
            )
            groups = {}
            for track in tracks:
                byKey = groups.get(track.obj)
                if byKey is None:
                    byKey = groups[track.obj] = {}
                lst = byKey.get(track.attrKey)
                if lst is None:
                    lst = byKey[track.attrKey] = []
                lst.append(track)
            self.groups = groups

        def sample(self, tick):
            if self.loopType == AnimatorComponent.LOOPTYPE_STOP:
                progress = tick / self.duration
            elif self.loopType == AnimatorComponent.LOOPTYPE_HEADLOOP:
                progress = tick - tick % self.duration
            elif self.loopType == AnimatorComponent.LOOPTYPE_TAILLOOP:
                progress = 0
            else:
                raise AnimatorComponent.InvalidAnimator("Invalid loop type")
            out = []
            for obj, byKey in self.groups.items():
                for key, tracks in byKey.items():
                    n = len(tracks)
                    if n == 1:
                        out.append((obj, key, tracks[0].sample(progress)))
                        continue
                    totalSum = 0.0
                    totalWeight = 0.0
                    for track in tracks:
                        totalSum += track.sample(progress) * track.weight
                        totalWeight += track.weight
                    if totalWeight == 0:
                        raise ValueError("Invalid weight")
                    out.append((obj, key, totalSum / totalWeight))
            return out

    def __init__(self, animations):
        self.node: Node = _DETACHED_NODE
        self.animations = animations
        self.playing = None
        self.startTick = 0
        self.elapsed = 0
        self.timeScale = 1
        self.onAnimationFinished = EventSubscriber()
        self.onAnimationLooped = EventSubscriber()
        self.loopedTimes = 0

    def tick(self, delta):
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
            raise AnimatorComponent.InvalidAnimator("Invalid loop type")
        self.applyCurrent(self.elapsed)

    def getPlayingAnimation(self):
        if self.playing is None:
            return None
        return self.animations[self.playing]

    def applyCurrent(self, tick):
        anim = self.getPlayingAnimation()
        if anim is None:
            raise AnimatorComponent.InvalidAnimator("Not playing animation")
        frame = anim.sample(tick)
        for obj, key, value in frame:
            parts = key.split(".")
            ir = obj
            i = 0
            n = len(parts) - 1
            while i < n:
                ir = getattr(ir, parts[i])
                i += 1
            setattr(ir, parts[n], value)
        return frame

    async def play(self, anim):
        if anim not in self.animations:
            raise ValueError(f"Animation not found '{anim}'")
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
    def __init__(self, texture):
        self.node: Node = _DETACHED_NODE
        self.texture = texture

    def draw(self, screen, a, b, c, d, e, f):
        screen.draw(self.texture, a, b, c, d, e, f)


class CameraComponent(BaseComponent):
    def __init__(self):
        self.node: Node = _DETACHED_NODE
        self.autoSet = False

    def prepare(self):
        self.setCurrent()

    def setCurrent(self):
        node = self.node
        tree = node.seekTree()
        if tree is None:
            self.autoSet = True
        else:
            tree.camera = node
        return self


class InitComponent(BaseComponent):
    def __init__(self, position=None, scale=None, rotation: float = 0, visible=True):
        self.node: Node = _DETACHED_NODE
        self.pos = Vec2(position.x, position.y) if position is not None else Vec2.zero()
        self.rot = rotation
        self.scl = Vec2(scale.x, scale.y) if scale is not None else Vec2(1, 1)
        self.visible = visible

    def prepare(self):
        node = self.node
        node.position = self.pos
        node.rotation = self.rot
        node.scale = self.scl
        node.visible = self.visible


class ColliderComponent(BaseComponent):
    class Collision:
        __slots__ = ("_mask", "_src", "_tgt", "component", "node")

        def __init__(self, node, component, src, tgt, mask=None):
            self.node = node
            self.component = component
            self._src = src
            self._tgt = tgt
            self._mask = mask

        @property
        def overlapped(self):
            if self._mask is None:
                mask = ColliderComponent.computeOverlap(self._src, self._tgt)
                self._mask = MatrixTexture(mask if mask is not None else [])
            return self._mask

    def __init__(self, shape, physical=True):
        self.node: Node = _DETACHED_NODE
        self.shape = shape
        self.physical = physical
        self.onCollide = EventSubscriber()
        self.activeCollisions = []
        self.tree = None
        self._pixRaster = None
        self._pixVer = -1
        self._pix = None
        self._masksRaster = None
        self._masksVer = -1
        self._masks = None
        self._sr = None
        self._srRef = None
        self._bounds = None
        self._boundsWv = -1
        self._boundsRv = -1

    def prepare(self):
        node = self.node
        tree = node.seekTree()
        self.tree = tree
        if tree is not None:
            tree.registerCollider(self)

    def detach(self):
        active = self.activeCollisions
        while len(active) > 0:
            active[0].removeActiveCollision(self)
        tree = self.tree
        self.tree = None
        if tree is None:
            return
        colliders = tree.colliders
        i = 0
        while i < len(colliders):
            if colliders[i] is self:
                del colliders[i]
                break
            i += 1

    def rasterOf(self):
        r = self._sr
        if r is None or self._srRef is not self.shape:
            r = self.shape.raster()
            self._sr = r
            self._srRef = self.shape
        return r

    def pixels(self):
        r = self.rasterOf()
        if self._pix is not None and self._pixRaster is r and self._pixVer == r.ver:
            return self._pix
        bits = r.bits
        w = r.w
        h = r.h
        out = []
        hw = w * 0.5
        hh = h * 0.5
        i = 0
        for y in range(h):
            ly = hh - (y + 0.5)
            for x in range(w):
                if bits[i]:
                    out.append(x + 0.5 - hw)
                    out.append(ly)
                i += 1
        self._pixRaster = r
        self._pixVer = r.ver
        self._pix = out
        return out

    def rowMasks(self):
        r = self.rasterOf()
        if self._masks is not None and self._masksRaster is r and self._masksVer == r.ver:
            return self._masks
        bits = r.bits
        w = r.w
        h = r.h
        rows = [0] * h
        rowsRev = [0] * h
        i = 0
        for y in range(h):
            m = 0
            mr = 0
            for x in range(w):
                if bits[i]:
                    m |= 1 << x
                    mr |= 1 << (w - 1 - x)
                i += 1
            rows[y] = m
            rowsRev[y] = mr
        masks = (rows, rowsRev)
        self._masks = masks
        self._masksRaster = r
        self._masksVer = r.ver
        return masks

    def boundsOf(self, w, r):
        hw = r.w * 0.5
        hh = r.h * 0.5
        ex = abs(w[0]) * hw + abs(w[1]) * hh
        ey = abs(w[3]) * hw + abs(w[4]) * hh
        cx = w[2]
        cy = w[5]
        return cx - ex, cy - ey, cx + ex, cy + ey

    def bounds(self):
        return self.boundsOf(self.node.world(), self.rasterOf())

    def cachedBounds(self, w) -> "tuple[int, int, int, int]":
        r = self.rasterOf()
        node = self.node
        wv = node._wv
        rv = r.ver
        b = self._bounds
        if b is not None and self._boundsWv == wv and self._boundsRv == rv:
            return b
        b = self.boundsOf(w, r)
        self._bounds = b
        self._boundsWv = wv
        self._boundsRv = rv
        return b

    @staticmethod
    def hasOverlap(src, tgt):
        return ColliderComponent.overlapsWith(
            src, src.node.world(), tgt, tgt.node.world()
        )

    @staticmethod
    def overlapsWith(src, sw, tgt, tw):
        sr = src.rasterOf()
        tr = tgt.rasterOf()
        if sr.w == 0 or sr.h == 0 or tr.w == 0 or tr.h == 0:
            return False
        s0, s1, s2, s3 = src.boundsOf(sw, sr)
        t0, t1, t2, t3 = tgt.boundsOf(tw, tr)
        if s2 < t0 or t2 < s0 or s3 < t1 or t3 < s1:
            return False
        sa = sw[0]
        sb = sw[1]
        sd = sw[3]
        se = sw[4]
        ta = tw[0]
        tb = tw[1]
        td = tw[3]
        te = tw[4]
        if (
            sb == 0
            and sd == 0
            and tb == 0
            and td == 0
            and (sa == 1 or sa == -1)
            and (se == 1 or se == -1)
            and (ta == 1 or ta == -1)
            and (te == 1 or te == -1)
        ):
            swi = sr.w
            shi = sr.h
            twi = tr.w
            thi = tr.h
            ax = 1 if sa * ta > 0 else -1
            ey = 1 if se * te > 0 else -1
            if ax > 0:
                dx = floor(
                    (sa * (0.5 - swi * 0.5) + sw[2] - tw[2]) / ta + twi * 0.5
                )
            else:
                dx = floor(
                    (sa * (0.5 - swi * 0.5) + sw[2] - tw[2]) / ta
                    + twi * 0.5
                    - swi
                    + 1
                )
            dy = floor(
                (se / te) * (0.5 - shi * 0.5)
                + (tw[5] - sw[5]) / te
                + thi * 0.5
            )
            rows, rowsRev = src.rowMasks()
            trows = tgt.rowMasks()[0]
            masks = rowsRev if ax < 0 else rows
            for y in range(shi):
                ty = ey * y + dy
                if ty < 0 or ty >= thi:
                    continue
                m = masks[y]
                if not m:
                    continue
                if dx >= 0:
                    m = m << dx
                else:
                    m = m >> -dx
                if m & trows[ty]:
                    return True
            return False
        pixels = src.pixels()
        if not pixels:
            return False
        det = tw[0] * tw[4] - tw[1] * tw[3]
        if det == 0:
            return False
        inv = 1.0 / det
        ia = tw[4] * inv
        ib = -tw[1] * inv
        ic = (tw[1] * tw[5] - tw[4] * tw[2]) * inv
        id = -tw[3] * inv
        ie = tw[0] * inv
        ig = (tw[3] * tw[2] - tw[0] * tw[5]) * inv
        tw2 = tr.w * 0.5
        th2 = tr.h * 0.5
        trw = tr.w
        trh = tr.h
        bits = tr.bits
        sc = sw[2]
        sf = sw[5]
        for i in range(0, len(pixels), 2):
            lx = pixels[i]
            ly = pixels[i + 1]
            wx = sa * lx + sb * ly + sc
            wy = sd * lx + se * ly + sf
            px = floor(ia * wx + ib * wy + ic + tw2)
            py = floor(-(id * wx + ie * wy + ig) + th2)
            if 0 <= px < trw and 0 <= py < trh and bits[py * trw + px]:
                return True
        return False

    @staticmethod
    def computeOverlap(source, target):
        sr = source.rasterOf()
        tr = target.rasterOf()
        sourceWidth = sr.w
        sourceHeight = sr.h
        targetWidth = tr.w
        targetHeight = tr.h
        if sourceWidth == 0 or sourceHeight == 0 or targetWidth == 0 or targetHeight == 0:
            return None
        sbits = sr.bits
        tbits = tr.bits
        sw = source.node.world()
        tw = target.node.world()
        if sw[0] * sw[4] - sw[1] * sw[3] == 0:
            return None
        det = tw[0] * tw[4] - tw[1] * tw[3]
        if det == 0:
            return None
        inv = 1.0 / det
        ia = tw[4] * inv
        ib = -tw[1] * inv
        ic = (tw[1] * tw[5] - tw[4] * tw[2]) * inv
        id = -tw[3] * inv
        ie = tw[0] * inv
        ig = (tw[3] * tw[2] - tw[0] * tw[5]) * inv
        sw0 = sw[0]
        sw1 = sw[1]
        sw2 = sw[2]
        sw3 = sw[3]
        sw4 = sw[4]
        sw5 = sw[5]
        tw2 = targetWidth * 0.5
        th2 = targetHeight * 0.5
        mask = [[0] * sourceWidth for _ in range(sourceHeight)]
        hit = False
        i = 0
        for rowIndex in range(sourceHeight):
            localY = sourceHeight / 2 - (rowIndex + 0.5)
            for colIndex in range(sourceWidth):
                if not sbits[i]:
                    i += 1
                    continue
                i += 1
                localX = colIndex + 0.5 - sourceWidth / 2
                worldX = sw0 * localX + sw1 * localY + sw2
                worldY = sw3 * localX + sw4 * localY + sw5
                pixelX = floor(ia * worldX + ib * worldY + ic + tw2)
                pixelY = floor(-(id * worldX + ie * worldY + ig) + th2)
                if (
                    0 <= pixelX < targetWidth
                    and 0 <= pixelY < targetHeight
                    and tbits[pixelY * targetWidth + pixelX]
                ):
                    mask[rowIndex][colIndex] = 1
                    hit = True
        return mask if hit else None

    def getCollisions(self, cache=None):
        node = self.node
        tree = self.tree
        if tree is None:
            tree = node.seekTree()
            self.tree = tree
        if tree is None:
            return []
        colliders = tree.colliders
        sw = node.world()
        s0, s1, s2, s3 = self.cachedBounds(sw)
        if cache is not None:
            missing = len(colliders) - len(cache)
            if missing > 0:
                cache.extend([None] * missing)
        collisions = []
        i = 0
        n = len(colliders)
        while i < n:
            component = colliders[i]
            other = component.node
            if other is None or other is node or other.freed:
                i += 1
                continue
            if cache is None:
                tw = other.world()
            else:
                tw = cache[i]
                if tw is None:
                    tw = cache[i] = other.world()
            tb = component.cachedBounds(tw)
            if s2 < tb[0] or tb[2] < s0 or s3 < tb[1] or tb[3] < s1:
                i += 1
                continue
            if ColliderComponent.overlapsWith(self, sw, component, tw):
                collisions.append(
                    ColliderComponent.Collision(other, component, self, component)
                )
            i += 1
        return collisions

    def emitCollision(self, collision, otherCollision=None):
        self.onCollide.emit(collision)
        if otherCollision is None:
            other = collision.component
            otherMask = ColliderComponent.computeOverlap(other, self)
            if otherMask is None:
                return
            otherCollision = ColliderComponent.Collision(
                self.node, self, other, self, MatrixTexture(otherMask)
            )
        collision.component.onCollide.emit(otherCollision)

    def hasActiveCollision(self, component):
        for active in self.activeCollisions:
            if active is component:
                return True
        return False

    def addActiveCollision(self, component):
        if not self.hasActiveCollision(component):
            self.activeCollisions.append(component)
        if not component.hasActiveCollision(self):
            component.activeCollisions.append(self)

    def removeActiveCollision(self, component):
        active = self.activeCollisions
        i = 0
        while i < len(active):
            if active[i] is component:
                del active[i]
            else:
                i += 1
        active = component.activeCollisions
        i = 0
        while i < len(active):
            if active[i] is self:
                del active[i]
            else:
                i += 1

    def updateActiveCollisions(self, collisions):
        active = self.activeCollisions
        i = 0
        while i < len(active):
            component = active[i]
            stillColliding = False
            for collision in collisions:
                if collision.component is component:
                    stillColliding = True
                    break
            if stillColliding:
                i += 1
            else:
                self.removeActiveCollision(component)
        newlyCollisions = []
        for collision in collisions:
            component = collision.component
            if not self.hasActiveCollision(component):
                self.addActiveCollision(component)
                newlyCollisions.append(collision)
        return newlyCollisions

    def move(self, offset):
        node = self.node
        pos = node._position
        oldX = pos.x
        oldY = pos.y
        cache = []
        currentCollisions = self.getCollisions(cache)
        pos.x = oldX + offset.x
        pos.y = oldY + offset.y
        collisions = self.getCollisions(cache)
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
                otherCollision = ColliderComponent.Collision(
                    node, self, blocked.component, self, MatrixTexture(otherMask)
                )
            pos.x = oldX
            pos.y = oldY
            finalCollisions = currentCollisions
            hasBlocked = False
            for currentCollision in currentCollisions:
                if currentCollision.component is blocked.component:
                    hasBlocked = True
                    break
            if not hasBlocked:
                finalCollisions = currentCollisions + [blocked]
            for collision in self.updateActiveCollisions(finalCollisions):
                if collision is blocked:
                    self.emitCollision(collision, otherCollision)
                else:
                    self.emitCollision(collision)
            return blocked
        for collision in self.updateActiveCollisions(collisions):
            self.emitCollision(collision)
        if collisions:
            return collisions[0]
        return None


class ScreenDriver(_FrameBuffer):
    def getFrameHead(self) -> "list | None":
        return None

    def redraw(self):
        pass


class Screen:
    def __init__(self, driver, screenSize=None, tickRate=60):
        self.driver = driver
        if screenSize is None:
            screenSize = Vec2(128, 64)
        self.screenSize = screenSize
        self.width = int(screenSize.x)
        self.height = int(screenSize.y)
        self.tickRate = tickRate
        self.buffer = None
        self.pagesWidth = 0
        buffer = getattr(driver, "buffer", None)
        if buffer is not None and getattr(driver, "pages", None) is not None:
            self.buffer = buffer
            self.pagesWidth = int(screenSize.x)
        self.v0 = 1.0
        self.v1 = 0.0
        self.v2 = 0.0
        self.v3 = 0.0
        self.v4 = 1.0
        self.v5 = 0.0

    def setView(self, a, b, c, d, e, f):
        self.v0 = a
        self.v1 = b
        self.v2 = c
        self.v3 = d
        self.v4 = e
        self.v5 = f

    def draw(self, texture, wa, wb, wc, wd, we, wf):
        raster = texture.raster()
        if raster.w == 0 or raster.h == 0:
            return
        ox = raster.w * 0.5
        oy = raster.h * 0.5
        xa = wa
        xb = -wb
        xc = wa * -ox + wb * oy + wc
        xd = wd
        xe = -we
        xf = wd * -ox + we * oy + wf
        v0 = self.v0
        v1 = self.v1
        v2 = self.v2
        v3 = self.v3
        v4 = self.v4
        v5 = self.v5
        self.blit(
            raster,
            v0 * xa + v1 * xd,
            v0 * xb + v1 * xe,
            v0 * xc + v1 * xf + v2,
            v3 * xa + v4 * xd,
            v3 * xb + v4 * xe,
            v3 * xc + v4 * xf + v5,
        )

    def blit(self, raster, a, b, c, d, e, f):
        w = raster.w
        h = raster.h
        if w == 0 or h == 0:
            return
        driver = self.driver
        W = self.width
        H = self.height
        if b == 0 and d == 0 and (a == 1 or a == -1) and (e == 1 or e == -1):
            x0 = c if a > 0 else c - (w - 1)
            y0 = f if e > 0 else f - (h - 1)
            x0 = floor(x0)
            y0 = floor(y0)
            if x0 >= W or y0 >= H or x0 + w <= 0 or y0 + h <= 0:
                return
            r = raster.variant(a < 0, e < 0)
            bits = r.bits
            if x0 >= 0 and y0 >= 0 and x0 + w <= W and y0 + h <= H:
                buf = self.buffer
                if buf is not None:
                    W2 = self.pagesWidth
                    i = 0
                    for y in range(h):
                        dy = y0 + y
                        base = (dy >> 3) * W2
                        m = 1 << (dy & 7)
                        dx = x0
                        for x in range(w):
                            if bits[i]:
                                idx = base + dx
                                buf[idx] = buf[idx] | m
                            i += 1
                            dx += 1
                    return
                px = driver.pixel
                i = 0
                for y in range(h):
                    yy = y0 + y
                    for x in range(w):
                        if bits[i]:
                            px(x0 + x, yy, 1)
                        i += 1
                return
            px = driver.pixel
            i = 0
            for y in range(h):
                yy = y0 + y
                if 0 <= yy < H:
                    for x in range(w):
                        if bits[i]:
                            xx = x0 + x
                            if 0 <= xx < W:
                                px(xx, yy, 1)
                        i += 1
                else:
                    i += w
            return
        c1x = a * (w - 1) + c
        c1y = d * (w - 1) + f
        c3x = c1x + b * (h - 1)
        c3y = c1y + e * (h - 1)
        c2x = b * (h - 1) + c
        c2y = e * (h - 1) + f
        minX = min(c, c1x, c2x, c3x)
        maxX = max(c, c1x, c2x, c3x)
        minY = min(f, c1y, c2y, c3y)
        maxY = max(f, c1y, c2y, c3y)
        startX: int = max(floor(minX), 0)
        endX: int = min(ceil(maxX) + 1, W)
        startY: int = max(floor(minY), 0)
        endY: int = min(ceil(maxY) + 1, H)
        if startX >= endX or startY >= endY:
            return
        det = a * e - b * d
        if det == 0:
            return
        inv = 1.0 / det
        ia = e * inv
        ib = -b * inv
        ic = (b * f - e * c) * inv
        id = -d * inv
        ie = a * inv
        ig = (d * c - a * f) * inv
        bits = raster.bits
        px = driver.pixel
        for y in range(startY, endY):
            sx = ia * startX + ib * y + ic
            sy = id * startX + ie * y + ig
            for x in range(startX, endX):
                ix = ceil(sx - 1e-9)
                iy = ceil(sy - 1e-9)
                if 0 <= ix < w and 0 <= iy < h and bits[iy * w + ix]:
                    px(x, y, 1)
                sx += ia
                sy += id


class InputAction:
    def __init__(self):
        self.pressed = False
        self.data = None
        self.onPress = EventSubscriber()
        self.onRelease = EventSubscriber()


class InputDriver:
    def parse(self, input, *data):
        return {}


class Input:
    def __init__(self, driver, actions):
        self.driver = driver
        self.actions = {k: InputAction() for k in actions}
        self.onPress = EventSubscriber()
        self.onRelease = EventSubscriber()

    def call(self, shrimp, *data):
        self.shrimp = shrimp
        for action, state in self.driver.parse(self, *data).items():
            pressed, extra = state
            target = self.actions[action]
            target.data = extra
            target.pressed = pressed
            if pressed:
                target.onPress.emit(extra)
                self.onPress.emit(action, extra)
            else:
                target.onRelease.emit(extra)
                self.onRelease.emit(action, extra)

    def getVector(self, up, down, left, right):
        actions = self.actions
        x = int(actions[right].pressed) - int(actions[left].pressed)
        y = int(actions[up].pressed) - int(actions[down].pressed)
        if x == 0 and y == 0:
            return Vec2(0, 0)
        m = sqrt(x * x + y * y)
        return Vec2(x / m, y / m)

    def getAction(self, name):
        return self.actions[name]


class SceneTree:
    def __init__(self, root):
        if root.parent is not None and isinstance(root.parent, Node):
            raise ValueError("Can only set headless node to scene root.")
        root.parent = self
        self.paused = False
        self.root = root
        self.camera = None
        self.timeElapsed = 0
        self.colliders: list[ColliderComponent] = []
        self.onNodeEnter = EventSubscriber()

        @self.onNodeEnter.subscribe
        def _(child):
            child.prepare()

        for c in root.walk():
            c.prepare()

    def registerCollider(self, component):
        colliders = self.colliders
        for c in colliders:
            if c is component:
                return
        colliders.append(component)

    def getNodesInGroup(self, group):
        for c in self.root.walk():
            if group in c.inGroups:
                yield c


class Shrimp8:
    def __init__(self, screen, input, scene=None):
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
            raise ValueError("Camera not found")
        while self.running:
            self.redraw()
            drawDelta = diff(self.lastFrameTick, stamp()) / 1000000
            await asyncio.sleep(max(0, 1.0 / self.screen.tickRate - drawDelta))
            self.onFrameHead.emit(self, self.screen.driver.getFrameHead())
            delta = diff(self.lastFrameTick, stamp()) / 1000000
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

    def tick(self, delta):
        scene = self.scene
        if scene is None:
            return
        self.tickNode(scene.root, not scene.paused, delta)

    def tickNode(self, node, parentCanTick, delta):
        mode = node.tickMode
        if mode == TICKMODE_NEVER:
            can = False
        elif mode == TICKMODE_ALWAYS:
            can = True
        else:
            can = parentCanTick
        if can:
            for c in node.components:
                c.tick(delta)
        for child in node.children:
            self.tickNode(child, can, delta)

    def redraw(self):
        screen = self.screen
        driver = screen.driver
        driver.fill(0)
        scene = self.scene
        if not self.running or scene is None or scene.camera is None:
            driver.redraw()
            return
        camera = scene.camera
        cw = camera.world()
        sx = sqrt(cw[0] * cw[0] + cw[3] * cw[3])
        sy = sqrt(cw[1] * cw[1] + cw[4] * cw[4])
        if sx == 0 or sy == 0:
            driver.redraw()
            return
        if sx != 0:
            angle = atan2(cw[3] / sx, cw[0] / sx)
        else:
            angle = 0.0
        c = cos(angle)
        s = sin(angle)
        px = cw[2]
        py = cw[5]
        screen.setView(
            c * sx,
            s * sx,
            -(c * px + s * py) * sx + screen.width * 0.5,
            s * sy,
            -c * sy,
            -(s * px - c * py) * sy + screen.height * 0.5,
        )
        self.drawNode(scene.root, 1.0, 0.0, 0.0, 0.0, 1.0, 0.0, True)
        driver.redraw()

    def drawNode(self, node, pa, pb, pc, pd, pe, pf, inheritVisible):
        pos = node._position
        scl = node._scale
        rot = node.rotation
        if rot != node._rotCached:
            node._rotCached = rot
            node._cos = cos(rot)
            node._sin = sin(rot)
        px = pos.x
        py = pos.y
        sx = scl.x
        sy = scl.y
        c = node._cos
        s = node._sin
        la = c * sx
        lb = -s * sy
        ld = s * sx
        le = c * sy
        a = pa * la + pb * ld
        b = pa * lb + pb * le
        cc = pa * px + pb * py + pc
        d = pd * la + pe * ld
        e = pd * lb + pe * le
        f = pd * px + pe * py + pf
        visible = inheritVisible and node.visible
        if visible and sx != 0 and sy != 0:
            screen = self.screen
            for comp in node.components:
                comp.draw(screen, a, b, cc, d, e, f)
        for child in node.children:
            self.drawNode(child, a, b, cc, d, e, f, visible)
