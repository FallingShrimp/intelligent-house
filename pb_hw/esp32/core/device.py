import json

from wifi import WifiManager

CONFIGFILE = "configs.json"
INITIALCONFIG = {
    "ssid": "A" * 5,
    "password": "B" * 8,
}

indicatorLight = None
mainLight = None
curtain = None
door = None
configs = INITIALCONFIG
wifiManager = WifiManager()

try:
    from devices import isDevicesConnected, led, servo, stepper

    indicatorLight = led.LightLED(48)
    if isDevicesConnected():
        mainLight = led.LightLED(2, False)
        curtain = stepper.Stepper(13, 12, 14, 21)
        door = servo.Servo(15)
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
