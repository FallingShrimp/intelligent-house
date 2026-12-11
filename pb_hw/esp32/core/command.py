import state
from device import curtain, door, mainLight
from rpc import remote


@remote
async def light(r, g, b):
    if state.lightloop:
        return
    mainLight.color(r, g, b)


@remote
async def lightloop(s):
    state.lightloop = s


@remote
async def doorState(s):
    door.goto(90 if s else 0)


@remote
async def curtainState(s):
    curtain.rotate(360 if s else -360)


STATE = "rpc loaded"
