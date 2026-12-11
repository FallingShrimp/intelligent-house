import utime
from machine import PWM, Pin

DUTY_MIN = 26
DUTY_MAX = 128


class Servo:
    def __init__(self, pin_num):
        self.pwm = PWM(Pin(pin_num), freq=50)
        self.current_angle = -1

    def goto(self, angle):
        angle = max(0, min(180, angle))
        duty = int(DUTY_MIN + (angle / 180) * (DUTY_MAX - DUTY_MIN))
        self.pwm.duty(duty)
        self.current_angle = angle
        utime.sleep_ms(15)

    def sweep(self, start=0, end=180, step=2, delay_ms=20):
        for a in range(start, end + 1, step):
            self.goto(a)
            utime.sleep_ms(delay_ms)
        for a in range(end, start - 1, -step):
            self.goto(a)
            utime.sleep_ms(delay_ms)

    def goCenter(self):
        self.goto(90)

    def free(self):
        self.pwm.deinit()
