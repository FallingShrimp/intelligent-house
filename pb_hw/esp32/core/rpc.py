import asyncio
import json

try:
    from collections.abc import Callable
    from typing import Any, TypeVar

    T = TypeVar("T", list, Any)
except ImportError:
    pass


methods = {}


def remote(func: "Callable[...,Any]") -> "Callable[..., bytes]":
    methods[func.__name__] = func

    def wrapper(**kwargs):
        return f"{json.dumps({'cmd': func.__name__, 'args': kwargs})}\n".encode()

    return wrapper


class RpcClient:
    async def connect(self, address: tuple[str, int]) -> None:
        self.r, self.w = await asyncio.open_connection(*address)

    async def call(self, data):
        self.w.write(data)
        await self.w.drain()
