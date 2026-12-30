import os
import sys

sys.path.append(os.getcwd().rstrip("/") + "/example")

import asyncio
import random
from math import floor, pi, radians

from platforms.mcu import inputDriver, onExit, rendererDriver
from shrimp8 import (
    AnimatorComponent,
    BaseComponent,
    CameraComponent,
    ClockFlag,
    ColliderComponent,
    EventSubscriber,
    InitComponent,
    Input,
    Node,
    RectTexture,
    SceneTree,
    Screen,
    Shrimp8,
    SpriteComponent,
    TextTexture,
    Vec2,
    rotateTo,
)
from textures import (
    TEXTURE_DROPLET,
    TEXTURE_ENEMY,
    TEXTURE_FLOWER,
    TEXTURE_GRASS,
    TEXTURE_PLAYER,
    ProgressBarTexture,
)

STANCE_PLAYER = 0
STANCE_ENEMY = 1


class PlayerComponent(BaseComponent):
    def prepare(self):
        self.attackClock = ClockFlag(0.5)
        self.targetDirection = 0

    def tick(self, delta: float):
        self.attackClock.timeScale = 1.0 + atkSpeed
        direct = engine.input.getVector("mu", "md", "ml", "mr")
        self.node.position += direct * delta * (25 + speed)
        texture = self.node.findChild("texture")
        if texture is None:
            return
        if len(direct) > 0:
            self.targetDirection = direct.angle()
        texture.rotation = rotateTo(
            texture.rotation,
            self.targetDirection,
            step=20 * delta,
        )
        if engine.input.actions["atk"].pressed and self.attackClock.flag():
            count = floor(multiShot) + int(
                random.random() < multiShot - floor(multiShot)
            )
            for i in range(count):
                self.shoot(texture.rotation)

    def shoot(self, rot: float):
        launcherHp = self.node.findComponent(HealthComponent)
        if isinstance(launcherHp, HealthComponent):
            coll = ColliderComponent(TEXTURE_DROPLET, False)
            droplet = DropletComponent(launcherHp, 10 + atk)
            world.addChild(
                Node()
                .addComponent(SpriteComponent(TEXTURE_DROPLET))
                .addComponent(
                    InitComponent(
                        position=player.position,
                        rotation=rot + random.uniform(-1, 1) * radians(offset),
                        scale=Vec2(1, 1),
                    )
                )
                .addComponent(droplet)
                .addComponent(coll)
            )

            @coll.onCollide.subscribe
            def _(collision: ColliderComponent.Collision):
                targetHp = collision.node.findComponent(HealthComponent)
                if (
                    isinstance(targetHp, HealthComponent)
                    and targetHp.stance != launcherHp.stance
                ):
                    dmg = droplet.dmg * random.uniform(0.8, 1.2)
                    damageLabel(dmg, droplet.node.position)
                    targetHp.current -= dmg
                    if targetHp.current <= 0:
                        collision.node.free()
                        onEnemyDie.emit(collision.node, self.node)
                    droplet.penetrate -= 1
                    if droplet.penetrate < 0:
                        droplet.node.free()


class DropletComponent(BaseComponent):
    def __init__(self, launcher: "HealthComponent", dmg: float = 10) -> None:
        super().__init__()
        self.launcher = launcher
        self.dmg = dmg
        self.penetrate = penetrate
        self.target: Node | None = None
        self.lifeClock = ClockFlag(3)
        if engine.scene:
            enemies = list(engine.scene.getNodesInGroup("enemy"))
            if len(enemies) > 0:
                self.target = random.choice(enemies)  # type: ignore

    def tick(self, delta: float):
        self.node.position += Vec2.fromAngle(self.node.rotation) * delta * 50
        if self.node.position.distance(player.position) > 100:
            self.node.free()
        if isinstance(self.target, Node) and not self.target.freed:
            self.node.rotation = rotateTo(
                self.node.rotation,
                (self.target.position - self.node.position).angle(),
                radians(trace) * delta,
            )
        if self.lifeClock.flag():
            self.node.free()


class EnemyComponent(BaseComponent):
    def prepare(self):
        self.speed = random.uniform(5, 15)

    def tick(self, delta: float):
        for component in self.node.components:
            if isinstance(component, ColliderComponent):
                component.move(
                    (player.position - self.node.position).normalized()
                    * delta
                    * self.speed
                )
                break


class HealthComponent(BaseComponent):
    def __init__(self, max: float, stance: int, oy: int = 10, width: int = 10) -> None:
        super().__init__()
        self.oy = oy
        self.width = width
        self.max = max
        self.stance = stance
        self.current = max

    def prepare(self):
        self.hp = ProgressBarTexture(1, self.width)
        self.node.addChild(
            Node()
            .addComponent(
                InitComponent(
                    position=Vec2(0, self.oy),
                    rotation=0,
                    scale=Vec2(1, 1),
                )
            )
            .addComponent(SpriteComponent(self.hp))
        )

    def tick(self, delta: float):
        self.hp.width = self.width
        self.hp.progress = self.current / self.max


onEnemyDie = EventSubscriber()


@onEnemyDie.subscribe
async def _(enemy: Node, killer: Node):
    global atk, atkSpeed, speed, multiShot, trace, level, offset, penetrate
    if engine.scene and len(list(engine.scene.getNodesInGroup("enemy"))) == 0:
        print("leveled")
        level += 1
        rewardIndexes = []
        while len(rewardIndexes) < 3:
            i = random.randint(0, 6)
            if i not in rewardIndexes:
                rewardIndexes += [i]
        rewardTexts = []
        for rewardIndex in rewardIndexes:
            rewardText = ""
            if rewardIndex == 0:
                rewardText = "damage +4"
            elif rewardIndex == 1:
                rewardText = "shot speed +15%"
            elif rewardIndex == 2:
                rewardText = "move speed +6"
            elif rewardIndex == 3:
                rewardText = "multi shot +3"
            elif rewardIndex == 4:
                rewardText = "trace +10/s"
            elif rewardIndex == 5:
                rewardText = "max hp +5"
            elif rewardIndex == 6:
                rewardText = "penetrate +1"
            rewardTexts += [f"{rewardText}"]
        rogueText.text = "\n".join(rewardTexts)
        choiceIndex = 0
        rogueBox.visible = True
        rewardIndex = 0
        while rogueBox.visible:
            w, h = rogueText.getSize()
            rogueRect.w = round(w)
            rogueBox.position.y = h / 2 - choiceIndex * 8 - 4
            cmd = (await engine.input.actions["choose"].onPress.wait())[0]
            if cmd == 0:
                rogueBox.visible = False
                rewardIndex = rewardIndexes[choiceIndex]
            else:
                choiceIndex = (choiceIndex + cmd) % 3
        if rewardIndex == 0:
            atk += 4
        elif rewardIndex == 1:
            atkSpeed += 0.15
        elif rewardIndex == 2:
            speed += 6
        elif rewardIndex == 3:
            multiShot += 0.3
            offset += 1
        elif rewardIndex == 4:
            trace += 10
        elif rewardIndex == 5:
            playerHp.max += 5
            playerHp.current += 5
        elif rewardIndex == 6:
            penetrate += 1
        # next
        rogueText.text = ""
        spawn(1)


atk = 0
atkSpeed = 0
speed = 0
offset = 5
multiShot = 1
trace = 0
penetrate = 0
level = 0

rogueText = TextTexture("", TextTexture.ALIGN_CENTER)
world = Node()
rogueRect = RectTexture(50, 8)
rogueBox = (
    Node()
    .addComponent(InitComponent(visible=False))
    .addComponent(SpriteComponent(rogueRect))
)


def damageLabel(dmg: float, pos: Vec2):
    result = Node().addComponent(InitComponent(position=pos))
    text = Node().addComponent(SpriteComponent(TextTexture(f"{dmg:.0f}")))
    animator = AnimatorComponent(
        {
            "show": AnimatorComponent.Animation(
                1,
                [
                    AnimatorComponent.Animation.Track(
                        text,
                        "position.y",
                        [
                            (0, 0, Vec2.zero(), Vec2.zero()),
                            (0.3, 20, Vec2.zero(), Vec2.zero()),
                            (0.7, 20, Vec2.zero(), Vec2.zero()),
                        ],
                    ),
                    AnimatorComponent.Animation.Track(
                        text,
                        "scale.x",
                        [
                            (0.7, 1, Vec2.zero(), Vec2.zero()),
                            (1, 0, Vec2.zero(), Vec2.zero()),
                        ],
                    ),
                ],
                AnimatorComponent.LOOPTYPE_STOP,
            )
        }
    )
    text.addComponent(animator)
    result.addChild(text)

    @animator.onAnimationFinished.subscribe
    def _(*args):
        result.free()

    asyncio.create_task(animator.play("show"))
    world.addChild(result)
    return result, animator


playerHp = HealthComponent(100, STANCE_PLAYER, 9)
player = (
    Node()
    .addChild(Node("texture").addComponent(SpriteComponent(TEXTURE_PLAYER)))
    .addComponent(PlayerComponent())
    .addComponent(playerHp)
    .addComponent(ColliderComponent(TEXTURE_PLAYER, False))
    .addChild(
        Node()
        .addChild(Node("showTip").addComponent(SpriteComponent(rogueText)))
        .addChild(rogueBox)
        .addComponent(CameraComponent().setCurrent())
    )
)

world.addChild(player)
for i in range(40):
    world.addChild(
        Node()
        .addComponent(
            InitComponent(
                position=Vec2.fromAngle(random.random() * 2 * pi)
                * random.uniform(0, 500),
                rotation=0,
                scale=Vec2(1, 1),
            )
        )
        .addComponent(
            SpriteComponent(texture=random.choice([TEXTURE_FLOWER, TEXTURE_GRASS]))  # type: ignore
        )
    )

enemySize = TEXTURE_ENEMY.getSize()
minEnemyDistance = max(enemySize.x, enemySize.y) + 1


async def gameover():
    rogueText.text = "GAME OVER"
    await engine.onTick.wait()
    engine.pause()


def spawn(count: int):
    spawnPositions: list[Vec2] = []
    while len(spawnPositions) < count:
        candidate = (
            player.position + Vec2.fromAngle(random.uniform(-1, 1) * 2 * pi) * 50
        )
        valid = True
        for otherPosition in spawnPositions:
            if (candidate - otherPosition).length() < minEnemyDistance:
                valid = False
                break
        if valid:
            spawnPositions.append(candidate)
    for startPos in spawnPositions:
        colli = ColliderComponent(TEXTURE_ENEMY)
        world.addChild(
            Node(None, ["enemy"])
            .addComponent(
                InitComponent(
                    position=startPos,
                    rotation=0,
                    scale=Vec2(1, 1),
                )
            )
            .addComponent(SpriteComponent(TEXTURE_ENEMY))
            .addComponent(EnemyComponent())
            .addComponent(colli)
            .addComponent(HealthComponent(40 + 20 * level, STANCE_ENEMY, 8, 30))
        )

        @colli.onCollide.subscribe
        def _(collision: ColliderComponent.Collision):
            targetHp = collision.node.findComponent(HealthComponent)
            if (
                isinstance(targetHp, HealthComponent)
                and targetHp.stance == STANCE_PLAYER
            ):
                targetHp.current -= 10
                if targetHp.current <= 0:
                    asyncio.create_task(gameover())


spawn(1)

engine = Shrimp8(
    screen=Screen(driver=rendererDriver),
    input=Input(
        driver=inputDriver,
        actions=["mu", "md", "ml", "mr", "atk", "choose", "exit"],
    ),
    scene=SceneTree(world),
)


@engine.input.onPress.subscribe
def _(act, *data):
    if act == "exit":
        engine.stop()


@engine.onFrameHead.subscribe
def _(_, *data) -> None:
    engine.input.call(engine, *data)


@engine.onExit.subscribe
def _():
    onExit()


async def main():
    await engine.run()
