import asyncio

import server
import state
import wifi
from command import ALLIN, led

wifi.load()
print(ALLIN)


async def lightLoop():
    while True:
        if state.lightloop:
            led[0] = (255, 255, 0)
            led.write()
            await asyncio.sleep(5)
            led[0] = (255, 0, 255)
            led.write()
            await asyncio.sleep(5)
            print("led heartbeat")


async def main():
    asyncio.create_task(lightLoop())
    asyncio.create_task(server.run())
    while True:
        await asyncio.sleep(5)
        print("mainloop heartbeat", wifi.wlan.ifconfig())


asyncio.run(main())
