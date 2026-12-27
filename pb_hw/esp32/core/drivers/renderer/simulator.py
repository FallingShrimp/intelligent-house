import math

import pygame
from shrimp8 import ScreenDriver

RGB565 = 1
MONO_HLSB = 3


class SimulatorRenderer(ScreenDriver):
    def __init__(self, width: int, height: int, format: int, screen: pygame.Surface):
        self.width = width
        self.height = height
        self.format = format
        self.surface = pygame.Surface((width, height), pygame.SRCALPHA)
        self.surface.fill((0, 0, 0))
        self.screen = screen

    def toPygameColor(self, c: int) -> tuple[int, int, int, int]:
        if self.format == RGB565:
            r = ((c >> 11) & 0x1F) << 3
            g = ((c >> 5) & 0x3F) << 2
            b = (c & 0x1F) << 3
            return (r, g, b, 255)
        v = 255 if c else 0
        return (v, v, v, 255)

    def pixel(self, x, y, c=None):  # type: ignore
        if x < 0 or x >= self.width or y < 0 or y >= self.height:
            return 0
        if c is None:
            color = self.surface.get_at((x, y))
            if self.format == RGB565:
                r, g, b, _ = color
                return ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3)
            return 1 if color[0] > 127 else 0
        self.surface.set_at((x, y), self.toPygameColor(c))
        return None

    def rect(self, x: int, y: int, w: int, h: int, c: int, f: int = 0) -> None:
        color = self.toPygameColor(c)
        rect = pygame.Rect(x, y, w, h)
        if f:
            self.surface.fill(color, rect)
        else:
            pygame.draw.rect(self.surface, color, rect, 1)

    def fill_rect(self, x: int, y: int, w: int, h: int, c: int) -> None:
        self.surface.fill(self.toPygameColor(c), pygame.Rect(x, y, w, h))

    def fill(self, c: int) -> None:
        self.surface.fill(self.toPygameColor(c))

    def line(self, x1: int, y1: int, x2: int, y2: int, c: int) -> None:
        pygame.draw.line(self.surface, self.toPygameColor(c), (x1, y1), (x2, y2))

    def hline(self, x: int, y: int, w: int, c: int) -> None:
        pygame.draw.line(self.surface, self.toPygameColor(c), (x, y), (x + w - 1, y))

    def vline(self, x: int, y: int, h: int, c: int) -> None:
        pygame.draw.line(self.surface, self.toPygameColor(c), (x, y), (x, y + h - 1))

    def ellipse(
        self,
        x,
        y,
        xr,
        yr,
        c,
        f: bool | int = False,
        m: int | None = None,
    ) -> None:
        color = self.toPygameColor(c)
        rect = pygame.Rect(x, y, xr, yr)
        if m == 0xF:
            if f:
                pygame.draw.ellipse(self.surface, color, rect)
            else:
                pygame.draw.ellipse(self.surface, color, rect, 1)
            return
        quadrant_angles = {
            0x1: (270, 360),
            0x2: (180, 270),
            0x4: (90, 180),
            0x8: (0, 90),
        }
        for bit, (start, end) in quadrant_angles.items():
            if m is not None and m & bit:
                pygame.draw.arc(
                    self.surface,
                    color,
                    rect,
                    math.radians(start),
                    math.radians(end),
                    1 if not f else 0,
                )

    def polygon(self, c: int, pts: list, fill: int = 0) -> None:
        color = self.toPygameColor(c)
        if fill:
            pygame.draw.polygon(self.surface, color, pts)
        else:
            pygame.draw.polygon(self.surface, color, pts, 1)

    def blit(self, fbuf, x: int, y: int, key: int = -1, palette=None) -> None:
        if isinstance(fbuf, SimulatorRenderer):
            if key == -1:
                self.surface.blit(fbuf.surface, (x, y))
            else:
                key_color = fbuf.toPygameColor(key)
                masked = fbuf.surface.copy()
                masked.set_colorkey(key_color)
                self.surface.blit(masked, (x, y))
        else:
            for dy in range(fbuf.height):
                for dx in range(fbuf.width):
                    px = fbuf.pixel(dx, dy)
                    if key == -1 or px != key:
                        if palette is not None:
                            px = palette.pixel(px, 0)
                        self.surface.set_at((x + dx, y + dy), self.toPygameColor(px))

    def scroll(self, x: int, y: int) -> None:
        self.surface.scroll(x, y)

    def get_blit_size(self) -> tuple[int, int]:
        return (self.width, self.height)

    def getFrameHead(self):
        return pygame.event.get()

    def redraw(self):
        pygame.transform.scale(self.surface, (self.width, self.height), self.screen)
        pygame.display.flip()
