import state
from device import curtain, door, mainLight
from rpc import remote


@remote
async def light(s: bool):
    if state.lightloop:
        return
    mainLight.color(255 * s, 255 * s, 255 * s)
    state.lighton = s


@remote
async def lightswitch():
    if state.lightloop:
        return
    state.lighton = not state.lighton
    s = state.lighton
    mainLight.color(255 * s, 255 * s, 255 * s)


@remote
async def lightloop(s):
    state.lightloop = s
    mainLight.color(0, 0, 0)


@remote
async def doorState(s):
    door.goto(90 if s else 0)


@remote
async def curtainState(s):
    curtain.rotate(360 if s else -360)


STATE = "rpc loaded"
