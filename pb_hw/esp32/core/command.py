import asyncio

from device import bed, curtain, indicatorLight, mainLight, patientMonitor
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


@remote
async def autoTest():
    print("device auto testing")
    patientMonitor.screen.clear()
    patientMonitor.screen.centerText("AUTO TEST", True)
    for color in [
        (255, 0, 0),
        (255, 127, 0),
        (255, 255, 0),
        (0, 255, 0),
        (0, 191, 255),
        (0, 0, 255),
        (139, 0, 255),
    ]:
        indicatorLight.color(*color)
        await asyncio.sleep(0.5)
    indicatorLight.color(0, 0, 0)
    await bed.goto(160)
    await asyncio.sleep(2)
    await bed.goto(140)
    mainLight.state(True)
    await asyncio.sleep(2)
    mainLight.state(False)
    await curtain.rotate(45)
    await curtain.rotate(-45)
    print("test done")
    patientMonitor.screen.clear()
    patientMonitor.screen.centerText("TEST DONE", True)
    await asyncio.sleep(1)


STATE = "rpc loaded"
