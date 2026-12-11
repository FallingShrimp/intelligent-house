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
    def __init__(self, in1, in2, in3, in4, half_step=True):
        self.coils = [
            Pin(in1, Pin.OUT),
            Pin(in2, Pin.OUT),
            Pin(in3, Pin.OUT),
            Pin(in4, Pin.OUT),
        ]
        self.sequence = HALF_STEP_SEQUENCE if half_step else FULL_STEP_SEQUENCE
        self.step_index = 0
        self.steps_per_rev = FULL_REV_STEPS * 2 if half_step else FULL_REV_STEPS

    def writeSequence(self, idx):
        for coil, val in zip(self.coils, self.sequence[idx % len(self.sequence)]):
            coil.value(val)

    def step(self, steps, delay_ms=2):
        n = len(self.sequence)
        direction = 1 if steps >= 0 else -1
        for _ in range(abs(steps)):
            self.step_index = (self.step_index + direction) % n
            self.writeSequence(self.step_index)
            utime.sleep_ms(delay_ms)

    def rotate(self, angle, delay_ms=2):
        self.step(int(self.steps_per_rev * angle / 360), delay_ms)

    def release(self):
        for coil in self.coils:
            coil.value(0)
