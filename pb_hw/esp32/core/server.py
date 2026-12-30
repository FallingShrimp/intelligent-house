import asyncio
import json

from rpc import methods

try:
    from asyncio.streams import StreamReader, StreamWriter
except ImportError:
    pass


class RpcServer:
    async def run(self):
        await asyncio.start_server(self.clientHandler, "0.0.0.0", 25565)

    async def clientHandler(self, r: "StreamReader", w: "StreamWriter"):
        while True:
            data = await r.readline()
            if data:
                result = await self.call(data)
                w.write(f"{json.dumps(result)}\n".encode())
                await w.drain()

    async def call(self, data: bytes):
        message = json.loads(data.decode())
        command = message["cmd"]
        args = message["args"]
        func = methods.get(command)
        if func is not None:
            print(f"command {command} with {args}")
            try:
                result = await func(**args)
                if result is not None:
                    print(f"result={result}")
                    return f"{json.dumps(result)}\n"
                else:
                    print("No result")
            except Exception as e:  # noqa: BLE001
                print(f"err {command} with {args}", e)
