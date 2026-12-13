import asyncio
import time

import device
from network import WLAN


class WifiManager:
    def __init__(self) -> None:
        self.wlan = WLAN()
        self.wlan.active(True)
        self.wlan.config(hostname="intellihouse1145")
        self.loading = False

    def reload(self):
        self.loading = True
        lightState = False
        print("wifi loading")
        self.wlan.disconnect()
        self.wlan.connect(device.configs["ssid"], device.configs["password"])
        while not self.wlan.isconnected():
            if lightState:
                device.indicatorLight.color(255, 0, 255)
                lightState = False
            else:
                device.indicatorLight.color(0, 0, 255)
                lightState = True
            time.sleep(0.5)
            print("wait wifi")
        print("wifi loaded")
        device.indicatorLight.color(0, 255, 0)
        time.sleep(3)
        device.indicatorLight.color(0, 0, 0)
        self.loading = False

    async def stateGuard(self):
        while True:
            while not self.loading:
                if not self.wlan.isconnected():
                    self.reload()
                await asyncio.sleep(1)
            await asyncio.sleep(1)
