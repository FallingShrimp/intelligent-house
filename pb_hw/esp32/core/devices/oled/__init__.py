from machine import I2C, Pin

from devices.oled import ssd1306


class Screen:
    def __init__(self, scl, sda) -> None:
        self.i2c = I2C(0, scl=Pin(scl), sda=Pin(sda), freq=400000)
        self.oled = ssd1306.SSD1306_I2C(128, 64, self.i2c)

    def clear(self):
        self.oled.fill(0)

    def centerText(self, text: str, flush: bool = False):
        self.alignText([text], (0.5, 0.5), (0.5, 0.5))
        if flush:
            self.oled.show()

    def alignText(
        self,
        lines: list[str],
        anchor: tuple[float, float],
        offset: tuple[float, float],
        flush: bool = False,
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
        if flush:
            self.oled.show()
