# MacroPad Manager

**English** · [Русский](README.ru.md) · [中文](README.zh.md)

A clean replacement for the stock *MINI KeyBoard* tool that ships with cheap AliExpress macro pads (6 keys + knob).

![Device tab](docs/device.png)

## Features

- **Keys and knob:** key combinations, media keys, mouse clicks and scrolling
- **Knob mixer:** hold the knob, turn to pick an app, release, then turn to change only that app's volume
- **Audio mixer:** volume and mute for every app, the microphone and the whole PC
- **3 layers and profiles**, with import and export
- **Extras:** launch programs and links, mute the microphone, switch resolution or refresh rate, close a frozen program, Discord shortcuts
- **Backlight modes** and a custom interface color
- English, Russian and Chinese

| Audio mixer | Extras |
|---|---|
| ![Audio mixer](docs/mixer.png) | ![Extras](docs/extras.png) |

## Supported device

Tested on one model only: **6KV1**, 6 keys + 1 knob, USB ID `1189:8890`.

To check yours, open Device Manager → your keyboard → Properties → Details → Hardware Ids and look for `VID_1189&PID_8890`. Other pads with the same ID may have a different layout and are untested.

## Install

1. Download `MacroPadManager-windows.zip` from **Releases**.
2. Unpack it to a normal folder, for example in Documents (not Program Files).
3. Run `MacroPadManager.exe`.

The app is not code-signed, so Windows SmartScreen may show a warning. All the code is in this repository, and the zip is built from it by GitHub Actions. If the window does not open, install [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/).

### Run from source

Windows, Python 3.12:

```
py -m pip install -r requirements.txt
py MacroPad.pyw
```

## Good to know

- The knob mixer, layers and most Extras need the background part (the icon near the clock). Turn on **Settings → Start with Windows** to keep them working after a restart.
- To catch macro pad buttons, the background part uses a system-wide keyboard hook. It reacts only to F13–F17, F21–F24 and your layer shortcuts, and does not record what you type.
- The app sends no data about you. It goes online only to fetch the icon of a website you added as a link.
- Settings are stored in `.macropad_manager.json` in your user folder.

<!-- DONATE
## Support

If the app is useful to you: [Ko-fi](https://ko-fi.com/YOUR_NAME)
-->

## License

[GPL-3.0](LICENSE): use, change and share it freely, but if you distribute your own version, its source code must be open under the same license.

## Credits

Font: [Inter](https://github.com/rsms/inter), SIL Open Font License 1.1 ([text](fonts/OFL.txt)).

This is an unofficial project, not affiliated with the maker of the macro pad.
