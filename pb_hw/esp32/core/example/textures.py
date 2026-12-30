from math import ceil

from shrimp8 import BaseTexture, MatrixTexture

TEXTURE_PLAYER = MatrixTexture.loadFile("example/assets/shrimp.txt", "*")
TEXTURE_ENEMY = MatrixTexture.loadFile("example/assets/enemy.txt", "*")
TEXTURE_DROPLET = MatrixTexture.loadFile("example/assets/droplet.txt", "*")
TEXTURE_GRASS = MatrixTexture.loadFile("example/assets/grass.txt", "*")
TEXTURE_FLOWER = MatrixTexture.loadFile("example/assets/flower.txt", "*")


class ProgressBarTexture(BaseTexture):
    def __init__(self, progress: float = 1, width: int = 10) -> None:
        self.width = width
        self.progress = progress
        self._key = None
        self._mat = []

    def points(self) -> list[list[int]]:
        key = (self.width, self.progress)
        if key == self._key:
            return self._mat
        fg = ceil(self.width * self.progress)
        bg = self.width - fg
        mat = [
            [0] + [1 for _ in range(self.width)] + [0],
            [1] + [1] * fg + [0] * bg + [1],
            [0] + [1 for _ in range(self.width)] + [0],
        ]
        self._key = key
        self._mat = mat
        return mat
