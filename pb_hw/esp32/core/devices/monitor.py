import asyncio
import random

from devices.oled import Screen


class PatientMonitor:
    def __init__(self, screen: Screen) -> None:
        self.screen = screen
        self.temprature = 36
        self.ph = 7.35
        self.tachycardia = False

    async def heartrate(self):
        asyncio.create_task(self.diseaser())
        self.tick = 0
        self.delta = 0.1
        self.hrWidth = 20
        self.hrHeight = 50
        self.lastHeartbeat = 0
        points = [0 for _ in range(self.hrWidth)]
        while True:
            self.tick += self.delta
            await asyncio.sleep(self.delta)
            self.temprature = random.uniform(36, 37)
            self.ph = random.uniform(7.35, 7.45)
            self.screen.oled.fill(0)
            if self.tick - self.lastHeartbeat >= 2 / (2 if self.tachycardia else 1):
                del points[0]
                points.append(random.randint(35, 50))
                del points[0]
                points.append(random.randint(-50, -35))
                self.lastHeartbeat = self.tick
            else:
                del points[0]
                points.append(random.randint(-5, 5))
            last: list[int] = [0, 31]
            for x in range(len(points)):
                y = points[x]
                current: list[int] = [
                    int(x * (128 / len(points))),
                    int(32 - y / self.hrHeight * 32),
                ]
                self.screen.oled.line(last[0], last[1], current[0], current[1], 1)
                last = current
            self.screen.oled.text(
                f"{(points[-1] + 70) * (2 if self.tachycardia else 1)} BPM", 0, 0
            )
            self.screen.alignText(
                [
                    f"TR: {self.temprature + 273.15:.1f}K",
                    f"PH~= {self.ph:.2f}",
                ],
                (0, 1),
                (0, 1),
            )
            if self.tachycardia:
                self.screen.centerText("<Tachycardia>")
            self.screen.oled.show()

    async def diseaser(self):
        while True:
            self.tachycardia = False
            await asyncio.sleep(30)
            self.tachycardia = True
            await asyncio.sleep(15)
