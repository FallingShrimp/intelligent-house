mainLight = None
curtain = None
door = None
try:
    from devices import isDevicesConnected, led, servo, stepper

    mainLight = led.LightLED(48)
    if isDevicesConnected():
        curtain = stepper.Stepper(13, 12, 14, 27)
        door = servo.Servo(25)
except ImportError:
    pass
