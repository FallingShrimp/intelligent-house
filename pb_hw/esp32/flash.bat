@echo off
esptool --port COM%1 erase-flash
esptool --port COM%1 write-flash 0x0 software-%2.bin
@echo on
