import json

try:
    from machine import Pin
    from neopixel import NeoPixel

    led = NeoPixel(Pin(48, Pin.OUT), n=1)
except ImportError:
    from collections.abc import Callable
    from typing import Any, TypeVar

    T = TypeVar("T", list, Any)

    led = None
commands = {}


def cmd(func: "Callable[...,Any]") -> "Callable[..., bytes]":
    commands[func.__name__] = func

    def wrapper(**kwargs):
        return f"{json.dumps({'cmd': func.__name__, 'args': kwargs})}\n".encode()

    return wrapper
