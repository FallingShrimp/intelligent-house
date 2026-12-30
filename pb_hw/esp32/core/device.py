import json

from server import RpcServer
from wifi import WifiManager

CONFIGFILE = "configs.json"
INITIALCONFIG = {
    "ssid": "A" * 5,
    "password": "B" * 8,
}

configs = INITIALCONFIG
indicatorLight = None
mainLight = None
curtain = None
bed = None
patientMonitor = None
wifiManager = WifiManager()
server = RpcServer()

try:
    from devices import isDevicesConnected, led, monitor, oled, servo, stepper

    indicatorLight = led.LightLED(48)
    if isDevicesConnected():
        mainLight = led.LightLED(2, False)
        curtain = stepper.Stepper(14, 13, 12, 11)
        bed = servo.Servo(21)
        patientMonitor = monitor.PatientMonitor(oled.Screen(9, 8))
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
