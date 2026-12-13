from rpc import remote

inMCU = False
try:
    import network

    network.country()
    inMCU = True
except ImportError:
    print("out of mcu")
if inMCU:
    from device import curtain, door, mainLight
else:
    from typing import Any

    curtain: Any = None
    mainLight: Any = None
    door: Any = None


@remote
async def lightState(s: bool):
    mainLight.state(s)


@remote
async def doorState(s):
    door.goto(90 if s else 0)


@remote
async def curtainState(s):
    curtain.rotate(360 if s else -360)


STATE = "rpc loaded"
