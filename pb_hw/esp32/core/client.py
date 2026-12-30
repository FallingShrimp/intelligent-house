import asyncio

import command
import rpc


async def main():
    client = rpc.RpcClient()
    await client.connect(("192.168.43.251", 25565))
    # await client.call(command.bedAngle(angle=140))
    # await client.call(command.curtainRotate(angle=0))
    # await client.call(command.lightState(s=False))
    await client.call(command.autoTest())


asyncio.run(main())
