try:
    from typing import Any
except ImportError:
    pass

from drivers.renderer.ssd1306 import SSD1306_I2C
from machine import I2C, Pin
from shrimp8 import Input, InputDriver


class Joystick:
    def __init__(self, up, down, left, right) -> None:
        self.up = Pin(up, Pin.IN, Pin.PULL_UP)
        self.down = Pin(down, Pin.IN, Pin.PULL_UP)
        self.left = Pin(left, Pin.IN, Pin.PULL_UP)
        self.right = Pin(right, Pin.IN, Pin.PULL_UP)

    def slots(self):
        return [
            int(not bool(x))
            for x in [
                self.right.value(),
                self.left.value(),
                self.up.value(),
                self.down.value(),
            ]
        ]

    def getDirection(self):
        r, l, u, d = self.slots()
        return (l - r, d - u)


class MCUInput(InputDriver):
    def __init__(self) -> None:
        self.joystick = Joystick(16, 15, 17, 18)
        self.button = Pin(4, Pin.IN, Pin.PULL_UP)

    def parse(self, input: Input, *data) -> dict[str, tuple[bool, "Any"]]:
        u, d, l, r = self.joystick.slots()
        coose = None
        if u:
            coose = -1
        elif d:
            coose = 1
        elif not self.button.value():
            coose = 0
        return {
            "mu": (bool(u), None),
            "md": (bool(d), None),
            "ml": (bool(l), None),
            "mr": (bool(r), None),
            "atk": (not self.button.value(), None),
            "choose": (coose is not None, coose),
        }


rendererDriver = SSD1306_I2C(128, 64, I2C(0, scl=Pin(9), sda=Pin(8), freq=400000))
inputDriver = MCUInput()


def onExit():
    pass
