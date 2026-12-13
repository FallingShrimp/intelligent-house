import asyncio

import command
import rpc

开 = True
关 = False


async def main():
    client = rpc.RpcClient()
    await client.connect(("192.168.43.251", 25565))
    await client.call(
        # command.doorState(s=True),  # 大门
        command.curtainState(s=关),  # 窗帘
        # command.lightState(s=False),  # 主灯
    )


asyncio.run(main())
