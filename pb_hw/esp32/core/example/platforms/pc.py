import pygame
from drivers.renderer.simulator import MONO_HLSB, SimulatorRenderer

from core.drivers.input.simulator import (
    EMITTYPE_SIGNAL,
    EMITTYPE_STATE,
    SimulatorInput,
    trigger,
)

pygame.init()
screen = pygame.display.set_mode((128, 64))
pygame.display.set_caption("test")

rendererDriver = SimulatorRenderer(128, 64, MONO_HLSB, screen)
inputDriver = SimulatorInput(
    triggers=[
        trigger(action="mu", emitType=EMITTYPE_STATE, key=pygame.K_w),
        trigger(action="md", emitType=EMITTYPE_STATE, key=pygame.K_s),
        trigger(action="ml", emitType=EMITTYPE_STATE, key=pygame.K_a),
        trigger(action="mr", emitType=EMITTYPE_STATE, key=pygame.K_d),
        trigger(action="atk", emitType=EMITTYPE_STATE, key=pygame.K_SPACE),
        trigger(
            action="choose",
            emitType=EMITTYPE_SIGNAL,
            key=pygame.K_s,
            eventType=pygame.KEYDOWN,
            data=1,
        ),
        trigger(
            action="choose",
            emitType=EMITTYPE_SIGNAL,
            key=pygame.K_w,
            eventType=pygame.KEYDOWN,
            data=-1,
        ),
        trigger(
            action="choose",
            emitType=EMITTYPE_SIGNAL,
            key=pygame.K_SPACE,
            eventType=pygame.KEYDOWN,
            data=0,
        ),
        trigger(
            action="exit",
            emitType=EMITTYPE_SIGNAL,
            key=pygame.K_ESCAPE,
            eventType=pygame.KEYDOWN,
        ),
    ]
)


def onExit():
    pygame.quit()
