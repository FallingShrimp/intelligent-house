from machine import I2C, Pin

from devices.oled import ssd1306


class Screen:
    def __init__(self, scl, sda) -> None:
        self.i2c = I2C(0, scl=Pin(scl), sda=Pin(sda), freq=400000)
        self.oled = ssd1306.SSD1306_I2C(128, 64, self.i2c)

    def centerText(self, text: str):
        self.oled.text(text, (128 - len(text) * 8) // 2, (64 - len(text) * 8) // 2)

    def alignText(
        self,
        lines: list[str],
        anchor: tuple[float, float],
        offset: tuple[float, float],
    ):
        h = len(lines)
        for i in range(len(lines)):
            text = lines[i]
            w = len(text) * 8
            self.oled.text(
                text,
                int(128 * anchor[0] - w * offset[0]),
                int(64 * anchor[1] - (h - i) * 8 * offset[1]),
            )
