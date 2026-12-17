from machine import I2C, Pin

from devices.oled import ssd1306


class Screen:
    def __init__(self, scl, sda) -> None:
        self.i2c = I2C(0, scl=Pin(scl), sda=Pin(sda), freq=400000)
        self.oled = ssd1306.SSD1306_I2C(128, 64, self.i2c)

    def centerText(self, text: str):
        self.oled.text(text, (128 - len(text) * 8) // 2, (64 - len(text) * 8) // 2)
