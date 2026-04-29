# instaposer

Post a photo to Instagram from your computer via ADB, with no browser or API token required.

## Requirements

- Python 3.10+
- [ADB](https://developer.android.com/tools/adb) installed and on your `PATH`
- An Android phone with **USB debugging** enabled (Settings → Developer Options → USB Debugging)
- Instagram installed and logged in on the phone

## Setup

```bash
pip install uiautomator2
python -m uiautomator2 init   # installs the ATX helper APK on the phone (once)
```

The `init` step requires the phone to be connected. It only needs to run once per device.

## Usage

```bash
python instapost.py <photo> <caption> [options]
```

### Arguments

| Argument | Description |
|---|---|
| `photo` | Path to the image file on your computer (JPEG, PNG, WEBP, HEIC) |
| `caption` | Post caption. Supports Unicode, emoji, and hashtags |

### Options

| Option | Description |
|---|---|
| `--ai-label` | Check the "AI-generated content" toggle before sharing |
| `--device`, `-d` `SERIAL` | ADB device serial to use (default: first connected device) |
| `--list-devices` | Print connected ADB devices and exit |

### Examples

```bash
# Basic post
python instapost.py photo.jpg "Hello world!"

# With hashtags and emoji
python instapost.py photo.jpg "Мидии 🦪 #seafood #mussels #foodie"

# Mark as AI-generated
python instapost.py photo.jpg "My caption" --ai-label

# Target a specific device
python instapost.py photo.jpg "caption" --device 192.168.1.10:5555

# List connected devices
python instapost.py --list-devices
```

## How it works

1. Pushes the photo to `/sdcard/DCIM/Camera/` on the device and triggers a media scan so it appears at the top of the gallery
2. Launches Instagram (killing any existing session)
3. Taps the **+** button in the top-left action bar
4. Selects the most recent photo from the gallery picker
5. Taps **Next** twice (through crop and filter screens)
6. Sets the caption directly (bypassing the on-screen keyboard to avoid autocorrect)
7. Optionally enables the AI-generated content toggle
8. Taps **Share**
9. Verifies the post appeared in the feed before exiting

## Notes

- The script selects the **most recent photo** in the gallery, which is the one just pushed. Do not push other photos between running the script.
- UI selectors use Instagram resource IDs and fall back to coordinates when needed. If Instagram releases a major redesign, some selectors may need updating.
- Tested on Instagram for Android with a Russian locale device. Button labels are matched by resource ID so locale should not matter.
