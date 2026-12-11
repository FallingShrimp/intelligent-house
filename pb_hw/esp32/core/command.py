import state
from device import cmd, led

ALLIN = "COMMAND STORE ALL-IN"


@cmd
async def light(r, g, b):
    led[0] = (r, g, b)
    led.write()


@cmd
async def lightloop(s):
    state.lightloop = s
