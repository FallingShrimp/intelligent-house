import asyncio

import command
import rpc


async def main():
    client = rpc.RpcClient()
    await client.connect(("192.168.43.251", 25565))
    await client.call(command.lightloop(s=False))
    # await client.call(command.lightswitch())


asyncio.run(main())
