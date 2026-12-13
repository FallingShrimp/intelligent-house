@echo off
rmdir /s /q *\__pycache__
rmdir /s /q __pycache__
mpremote connect COM%1 cp -r . :
@echo on