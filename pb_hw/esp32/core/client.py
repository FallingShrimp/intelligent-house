import asyncio

import command


async def ainput(prompt) -> str:
    return await asyncio.get_running_loop().run_in_executor(None, input, prompt)


async def main():
    r, w = await asyncio.open_connection("192.168.43.251", 25565)
    w.write(command.light(r=255, g=255, b=0))
    await w.drain()


asyncio.run(main())
