# Сборка: pyinstaller MacroPadManager.spec
# Две программы в одной папке: окно и фоновая часть (значок у часов).
DATA = [("ui.html", "."), ("icon.ico", "."), ("*.png", "."), ("fonts", "fonts")]


def program(script, name, data):
    a = Analysis([script], pathex=["."], datas=data,
                 hiddenimports=["audio_api", "icons", "pycaw.pycaw", "comtypes.stream"])
    exe = EXE(PYZ(a.pure), a.scripts, [], exclude_binaries=True, name=name,
              console=False, icon="icon.ico", upx=False)
    return exe, a


window, a1 = program("MacroPad.pyw", "MacroPadManager", DATA)
knob, a2 = program("mixer.pyw", "MacroPadKnob", [])
COLLECT(window, a1.binaries, a1.datas, knob, a2.binaries, a2.datas, name="MacroPadManager", upx=False)
