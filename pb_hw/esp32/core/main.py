import asyncio

import server
import state
import wifi
from command import STATE, mainLight

wifi.load()
print(STATE)


async def lightLoop():
    while True:
        if state.lightloop:
            mainLight.color(255, 255, 0)
            await asyncio.sleep(5)
            mainLight.color(255, 0, 255)
            await asyncio.sleep(5)
            print("led heartbeat")
        await asyncio.sleep(1)


async def main():
    asyncio.create_task(lightLoop())
    asyncio.create_task(server.run())
    while True:
        await asyncio.sleep(5)
        print("mainloop heartbeat", wifi.wlan.ifconfig())


asyncio.run(main())
