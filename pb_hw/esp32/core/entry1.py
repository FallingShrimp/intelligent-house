print("initializing")
import asyncio

import device
import state
from command import STATE, autoTest


async def lightLoop():
    while True:
        if state.indicateLoop:
            device.indicatorLight.color(255, 0, 0)
            await asyncio.sleep(1)
            device.indicatorLight.color(0, 0, 255)
            await asyncio.sleep(1)
            print("led heartbeat")
        await asyncio.sleep(2)


async def main():
    device.loadConfig()
    await device.server.call(autoTest())
    await device.wifiManager.reload()
    print("creating threads")
    asyncio.create_task(device.wifiManager.stateGuard())
    asyncio.create_task(lightLoop())
    asyncio.create_task(device.patientMonitor.heartrate())
    asyncio.create_task(device.server.run())
    print(STATE)
    while True:
        await asyncio.sleep(5)
        print("mainloop heartbeat", device.wifiManager.wlan.ifconfig())
