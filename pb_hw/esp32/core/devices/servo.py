import asyncio

from machine import PWM, Pin

DUTY_MIN = 26
DUTY_MAX = 128


class Servo:
    def __init__(self, pin_num):
        self.pwm = PWM(Pin(pin_num), freq=50)
        self.currentAngle = -1

    async def goto(self, angle):
        angle = max(0, min(180, angle))
        duty = int(DUTY_MIN + (angle / 180) * (DUTY_MAX - DUTY_MIN))
        self.pwm.duty(duty)
        self.currentAngle = angle
        await asyncio.sleep(15 / 1000)

    def free(self):
        self.pwm.deinit()
