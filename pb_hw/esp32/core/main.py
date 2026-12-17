import asyncio
import random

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


async def heartrate():
    t = 0
    d = 0.25
    w = 20
    h = 50
    points = [0 for _ in range(w)]
    while True:
        t += d
        await asyncio.sleep(d)
        device.screen.oled.fill(0)
        if t % 3 == 0:
            del points[0]
            points.append(random.randint(35, 50))
            del points[0]
            points.append(random.randint(-20, -10))
        else:
            del points[0]
            points.append(random.randint(-5, 5))
        last: list[int] = [0, 31]
        for x in range(len(points)):
            y = points[x]
            current: list[int] = [int(x * (128 / len(points))), int(32 - y / h * 32)]
            device.screen.oled.line(last[0], last[1], current[0], current[1], 1)
            last = current
        device.screen.centerText(str(points[-1] + 70))
        device.screen.oled.show()


async def main():
    device.loadConfig()
    await device.wifiManager.reload()
    print(STATE)
    asyncio.create_task(device.wifiManager.stateGuard())
    asyncio.create_task(lightLoop())
    asyncio.create_task(heartrate())
    asyncio.create_task(server.run())
    while True:
        await asyncio.sleep(5)
        print("mainloop heartbeat", device.wifiManager.wlan.ifconfig())


asyncio.run(main())
