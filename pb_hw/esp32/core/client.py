import asyncio

import command
import rpc

开 = True
关 = False


async def main():
    client = rpc.RpcClient()
    await client.connect(("192.168.43.251", 25565))
    await client.call(command.bedAngle(angle=140))
    await client.call(command.curtainRotate(angle=1440))
    await client.call(command.lightState(s=False))


asyncio.run(main())
