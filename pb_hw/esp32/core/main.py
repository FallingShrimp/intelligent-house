import asyncio

import device
import server
import state
from command import STATE


async def lightLoop():
    while True:
        if state.indicateLoop:
            device.indicatorLight.color(255, 0, 0)
            await asyncio.sleep(1)
            device.indicatorLight.color(0, 0, 255)
            await asyncio.sleep(1)
            print("led heartbeat")
        await asyncio.sleep(2)


async def autoTest():
    print("device auto testing")
    device.patientMonitor.screen.clear()
    device.patientMonitor.screen.centerText("AUTO TEST", True)
    for color in [
        (255, 0, 0),
        (255, 127, 0),
        (255, 255, 0),
        (0, 255, 0),
        (0, 191, 255),
        (0, 0, 255),
        (139, 0, 255),
    ]:
        device.indicatorLight.color(*color)
        await asyncio.sleep(0.5)
    device.indicatorLight.color(0, 0, 0)
    await device.bed.goto(160)
    await asyncio.sleep(2)
    await device.bed.goto(140)
    device.mainLight.state(True)
    await asyncio.sleep(2)
    device.mainLight.state(False)
    await device.curtain.rotate(45)
    await device.curtain.rotate(-45)
    print("test done")
    device.patientMonitor.screen.clear()
    device.patientMonitor.screen.centerText("TEST DONE", True)
    await asyncio.sleep(1)


async def main():
    device.loadConfig()
    await autoTest()
    asyncio.create_task(device.wifiManager.stateGuard())
    asyncio.create_task(lightLoop())
    asyncio.create_task(device.patientMonitor.heartrate())
    asyncio.create_task(server.run())
    print(STATE)
    while True:
        await asyncio.sleep(5)
        print("mainloop heartbeat", device.wifiManager.wlan.ifconfig())


asyncio.run(main())
