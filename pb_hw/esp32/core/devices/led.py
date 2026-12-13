from machine import Pin
from neopixel import NeoPixel


class LightLED:
    def __init__(self, pin: int, rgb: bool = True) -> None:
        self.pin = Pin(pin, Pin.OUT)
        if rgb:
            self.np = NeoPixel(self.pin, 1)

    def color(self, r: float, g: float, b: float):
        self.np[0] = (r, g, b)
        self.np.write()

    def state(self, s: bool | None = None):
        if s is None:
            return self.pin.value()
        else:
            self.pin.value(int(s))
