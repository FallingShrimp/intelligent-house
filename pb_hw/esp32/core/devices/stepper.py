import utime
from machine import Pin

HALF_STEP_SEQUENCE = [
    [1, 0, 0, 0],
    [1, 1, 0, 0],
    [0, 1, 0, 0],
    [0, 1, 1, 0],
    [0, 0, 1, 0],
    [0, 0, 1, 1],
    [0, 0, 0, 1],
    [1, 0, 0, 1],
]
FULL_STEP_SEQUENCE = [
    [1, 1, 0, 0],
    [0, 1, 1, 0],
    [0, 0, 1, 1],
    [1, 0, 0, 1],
]
FULL_REV_STEPS = 2048


class Stepper:
    def __init__(self, in1, in2, in3, in4):
        self.coils = [
            Pin(in1, Pin.OUT),
            Pin(in2, Pin.OUT),
            Pin(in3, Pin.OUT),
            Pin(in4, Pin.OUT),
        ]
        self.sequence = HALF_STEP_SEQUENCE
        self.stepIndex = 0
        self.stepsPerRev = FULL_REV_STEPS * 2

    def writeSequence(self, idx):
        for coil, val in zip(self.coils, self.sequence[idx % len(self.sequence)]):
            coil.value(val)

    def step(self, steps, delaying=2):
        n = len(self.sequence)
        direction = 1 if steps >= 0 else -1
        for _ in range(abs(steps)):
            self.stepIndex = (self.stepIndex + direction) % n
            self.writeSequence(self.stepIndex)
            utime.sleep_ms(delaying)

    def rotate(self, angle, delaying=2):
        self.step(int(self.stepsPerRev * angle / 360), delaying)

    def release(self):
        for coil in self.coils:
            coil.value(0)
