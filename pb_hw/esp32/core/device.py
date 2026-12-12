import json

from wifi import WifiManager

CONFIGFILE = "configs.json"
INITIALCONFIG = {
    "ssid": "A" * 5,
    "password": "B" * 8,
}

mainLight = None
curtain = None
door = None
configs = INITIALCONFIG
wifiManager = WifiManager()

try:
    from devices import isDevicesConnected, led, servo, stepper

    mainLight = led.LightLED(48)
    if isDevicesConnected():
        curtain = stepper.Stepper(13, 12, 14, 27)
        door = servo.Servo(25)
except ImportError:
    pass


def loadConfig():
    global configs
    try:
        with open(CONFIGFILE, encoding="utf8") as f:
            configs = json.load(f)
    except OSError:
        configs = INITIALCONFIG


def mergeConfig(delta: dict):
    global configs
    configs |= delta
    with open(CONFIGFILE, "w", encoding="utf8") as f:
        json.dump(configs, f)
