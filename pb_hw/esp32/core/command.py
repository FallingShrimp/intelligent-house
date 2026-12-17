from device import bed, curtain, mainLight
from rpc import remote


@remote
async def lightState(s: bool):
    mainLight.state(s)


@remote
async def bedAngle(angle: float):
    await bed.goto(angle)


@remote
async def curtainRotate(angle: float):
    await curtain.rotate(angle)


STATE = "rpc loaded"
