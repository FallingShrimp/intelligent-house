import pygame
from pygame.event import Event
from shrimp8 import Input, InputDriver

try:
    from typing import Any
except ImportError:
    pass

EMITTYPE_SIGNAL = 0
EMITTYPE_STATE = 1

Trigger = tuple[str, int, int, int, "Any"]


def trigger(
    action: str,
    emitType: int,
    key: int = 0,
    eventType: int = 0,
    data=None,
) -> Trigger:
    return (action, emitType, key, eventType, data)


class SimulatorInput(InputDriver):
    def __init__(self, triggers: list[Trigger]) -> None:
        self.triggers = triggers

    def parse(self, input: Input, *data) -> dict[str, tuple[bool, "Any"]]:
        result: dict[str, tuple[bool, "Any"]] = {}  # noqa: UP037
        keys = pygame.key.get_pressed()
        for action, type, key, eventType, extra in self.triggers:
            for event in data[0]:
                event: Event
                if event.type == pygame.QUIT:
                    input.shrimp.running = False
                    break
                else:
                    closeAction = action.startswith("!")
                    if closeAction:
                        action = action[1:]
                    if type == EMITTYPE_STATE:
                        result[action] = (keys[key], extra)
                    elif (
                        type == EMITTYPE_SIGNAL
                        and event.type == eventType
                        and keys[key]
                    ):
                        result[action] = (not closeAction, extra)
        return result
