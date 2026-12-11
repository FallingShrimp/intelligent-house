from machine import Pin
from neopixel import NeoPixel


class LightLED:
    def __init__(self, pin: int) -> None:
        self.pin = Pin(pin, Pin.OUT)
        self.np = NeoPixel(self.pin, 1)

    def color(self, r: float, g: float, b: float):
        self.np[0] = (r, g, b)
        self.np.write()
