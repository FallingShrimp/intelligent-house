import asyncio

import ujson
from rpc import methods


async def tcpHandle(r, w):
    while True:
        data = await r.readline()
        if data:
            message = ujson.loads(data)
            command = message["cmd"]
            args = message["args"]
            func = methods.get(command)
            if func is not None:
                print(f"command {command} with {args}")
                try:
                    result = await func(**args)
                    if result is not None:
                        print(f"result={result}")
                        w.write(f"{ujson.dumps(result)}\n")
                        await w.drain()
                    else:
                        print("No result")
                except Exception as e:  # noqa: BLE001
                    print(f"err {command} with {args}", e)


async def run():
    await asyncio.start_server(tcpHandle, "0.0.0.0", 25565)
