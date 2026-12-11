import time

from network import WLAN

wlan = WLAN()
wlan.active(True)
wlan.disconnect()
wlan.config(hostname="intellihouse1145")


def load():
    wlan.connect("A" * 5, "B" * 8)
    while not wlan.isconnected():
        time.sleep(1)
        print("wait wifi")
    print("wifi loaded")
