@echo off
for /d /r "%CD%" %%d in (.ruff_cache) do @rd /s /q "%%d"
for /d /r "%CD%" %%d in (__pycache__) do @rd /s /q "%%d"
mpremote connect COM%1 cp -r . :
@echo on