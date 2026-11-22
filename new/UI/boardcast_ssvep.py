import sys

import ble_receiver
import asyncio


def callback():
    pass


rec = ble_receiver.BleEegReceiver(callback)
rec.start_thread()
rec.enable_capture()


async def main():
    while True:
        try:
            await asyncio.sleep(1)
        except BaseException:
            sys.exit()
        stats = rec.snapshot_stats()
        print(stats)


asyncio.run(main())
