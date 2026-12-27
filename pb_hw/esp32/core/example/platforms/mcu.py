from drivers.renderer.ssd1306 import SSD1306_I2C
from machine import I2C, Pin
from shrimp8 import InputDriver

rendererDriver = SSD1306_I2C(128, 64, I2C(0, scl=Pin(9), sda=Pin(8), freq=400000))
inputDriver = InputDriver()


def onExit():
    pass
