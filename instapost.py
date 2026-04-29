#!/usr/bin/env python3
"""Post a single photo to Instagram via ADB + uiautomator2."""

import argparse
import subprocess
import sys
import time
from pathlib import Path

try:
    import uiautomator2 as u2
except ImportError:
    sys.exit("Run: pip install uiautomator2  then: python -m uiautomator2 init")

INSTAGRAM_PKG = "com.instagram.android"
REMOTE_PHOTO_DIR = "/sdcard/DCIM/Camera"


# ---------------------------------------------------------------------------
# Device helpers
# ---------------------------------------------------------------------------

def list_devices() -> list[str]:
    result = subprocess.run(["adb", "devices"], capture_output=True, text=True)
    serials = []
    for line in result.stdout.splitlines()[1:]:
        if "\tdevice" in line:
            serials.append(line.split("\t")[0])
    return serials


def connect(serial: str | None = None) -> u2.Device:
    devices = list_devices()
    if not devices:
        sys.exit("No ADB devices found. Enable USB debugging and connect your phone.")
    if serial is None:
        serial = devices[0]
        if len(devices) > 1:
            print(f"Multiple devices found, using first: {serial}")
            print("Use --device <serial> to choose one.")
    device = u2.connect(serial)
    info = device.info
    print(f"Connected: {info['productName']}  "
          f"{info['displayWidth']}x{info['displayHeight']}  "
          f"Android {device.serial}")
    return device


# ---------------------------------------------------------------------------
# Photo push
# ---------------------------------------------------------------------------

def push_photo(device: u2.Device, local_path: str) -> str:
    """Copy photo to device gallery and trigger a media scan."""
    name = Path(local_path).name
    remote = f"{REMOTE_PHOTO_DIR}/{name}"
    print(f"Pushing {local_path} → {remote}")
    device.push(local_path, remote)
    # tell MediaStore about the new file
    device.shell(
        f"am broadcast -a android.intent.action.MEDIA_SCANNER_SCAN_FILE "
        f"-d file://{remote}"
    )
    time.sleep(2)
    return remote


# ---------------------------------------------------------------------------
# UI helpers
# ---------------------------------------------------------------------------

def wait_click(device: u2.Device, timeout: int = 12, **selector) -> None:
    el = device(**selector)
    if not el.wait(timeout=timeout):
        raise TimeoutError(f"Element not found after {timeout}s: {selector}")
    el.click()
    time.sleep(1)


def dismiss_dialogs(device: u2.Device) -> None:
    """Tap away common permission / notification prompts."""
    for label in ("Not Now", "Cancel", "Skip", "Allow", "OK"):
        el = device(text=label)
        if el.exists(timeout=1):
            el.click()
            time.sleep(0.5)


# ---------------------------------------------------------------------------
# Instagram post flow
# ---------------------------------------------------------------------------

def open_new_post(device: u2.Device) -> None:
    """Tap the '+' button (top-left action bar) or swipe right to open new post."""
    # Named selectors first
    for sel in [
        dict(resourceId=f"{INSTAGRAM_PKG}:id/action_bar_new_post"),
        dict(description="New post"),
        dict(descriptionContains="New post"),
    ]:
        el = device(**sel)
        if el.exists(timeout=2):
            el.click()
            time.sleep(1.5)
            return

    # Tap top-left '+' button (confirmed at [0,126][127,273] via UI dump)
    info = device.info
    device.click(63, int(info["displayHeight"] * 0.083))
    time.sleep(1.5)


def select_first_gallery_photo(device: u2.Device) -> None:
    """Tap the most-recent photo in the gallery picker."""
    grid_ids = [
        f"{INSTAGRAM_PKG}:id/gallery_grid_item_thumbnail",
        f"{INSTAGRAM_PKG}:id/image_thumbnail",
        f"{INSTAGRAM_PKG}:id/media_thumbnail",
    ]
    for rid in grid_ids:
        items = device(resourceId=rid)
        if items.wait(timeout=5):
            items[0].click()
            time.sleep(1)
            return

    # Fallback: the gallery grid is roughly in the upper-middle of the screen
    info = device.info
    w, h = info["displayWidth"], info["displayHeight"]
    device.click(w // 4, int(h * 0.38))
    time.sleep(1)


def click_next(device: u2.Device) -> None:
    """Tap the Next / Далее button (language-independent via resource-id)."""
    for sel in [
        dict(resourceId=f"{INSTAGRAM_PKG}:id/next_button_textview"),
        dict(resourceId=f"{INSTAGRAM_PKG}:id/next_button"),
        dict(text="Next"),
        dict(text="Далее"),
    ]:
        el = device(**sel)
        if el.wait(timeout=10):
            el.click()
            time.sleep(1.5)
            return
    raise TimeoutError("Next button not found")


def click_share(device: u2.Device) -> None:
    """Tap the Share / Поделиться button."""
    # Wait for hashtag/mention suggestion dropdown to disappear
    suggestion_rid = f"{INSTAGRAM_PKG}:id/hashtag_row_container"
    if device(resourceId=suggestion_rid).exists(timeout=2):
        device(resourceId=suggestion_rid).wait_gone(timeout=6)
    time.sleep(0.5)

    for sel in [
        dict(resourceId=f"{INSTAGRAM_PKG}:id/share_footer_button"),
        dict(resourceId=f"{INSTAGRAM_PKG}:id/share_button"),
        dict(description="Поделиться"),
        dict(text="Share"),
        dict(text="Поделиться"),
    ]:
        el = device(**sel)
        if el.wait(timeout=10):
            el.click()
            time.sleep(3)
            return
    raise TimeoutError("Share button not found")


def enter_caption(device: u2.Device, caption: str) -> None:
    for sel in [
        dict(resourceId=f"{INSTAGRAM_PKG}:id/caption_input_text_view"),
        dict(resourceId=f"{INSTAGRAM_PKG}:id/caption_input_text"),
        dict(className="android.widget.AutoCompleteTextView"),
        dict(className="android.widget.EditText"),
    ]:
        el = device(**sel)
        if el.wait(timeout=8):
            # set_text bypasses the on-screen keyboard, avoiding autocorrect
            el.set_text(caption)
            time.sleep(1.5)  # let hashtag suggestion dropdown appear and settle
            # dismiss keyboard + any suggestion overlay
            device.press("back")
            time.sleep(1.2)
            return
    raise RuntimeError("Caption field not found — Instagram UI may have changed.")


def enable_ai_label(device: u2.Device) -> None:
    """Enable the 'AI-generated content' toggle on the share screen."""
    toggle = device(resourceId=f"{INSTAGRAM_PKG}:id/toggle")
    if not toggle.wait(timeout=5):
        print("  AI label toggle not found, skipping.")
        return
    # Only tap if it's not already checked
    if toggle.info.get("checked") is False:
        toggle.click()
        time.sleep(0.5)


def verify_post(device: u2.Device, caption: str) -> None:
    """Confirm the post landed: we must be on the feed and the caption must be visible."""
    # Must have left the caption/share screen
    caption_gone = device(
        resourceId=f"{INSTAGRAM_PKG}:id/caption_input_text_view"
    ).wait_gone(timeout=15)
    if not caption_gone:
        raise RuntimeError("Still on the caption screen — Share may not have fired.")

    # Must be back on the main feed
    on_feed = device(
        resourceId=f"{INSTAGRAM_PKG}:id/main_feed_action_bar"
    ).wait(timeout=10)
    if not on_feed:
        raise RuntimeError("Did not return to main feed after sharing.")

    # Caption text must appear somewhere in the feed
    # Use the first meaningful word (skip leading emoji/spaces)
    words = [w for w in caption.split() if w and not all(
        ord(c) > 0x1F000 for c in w  # skip pure-emoji tokens
    )]
    snippet = words[0] if words else caption[:15]
    found = device(textContains=snippet).wait(timeout=8)
    if not found:
        raise RuntimeError(
            f"Post may not have appeared in feed — caption snippet {snippet!r} not found."
        )

    print(f"Post verified in feed.")


def post_photo(device: u2.Device, local_photo: str, caption: str, ai_label: bool = False) -> None:
    push_photo(device, local_photo)

    print("Launching Instagram …")
    device.app_start(INSTAGRAM_PKG, stop=True)
    time.sleep(4)
    dismiss_dialogs(device)

    print("Opening new post …")
    open_new_post(device)
    dismiss_dialogs(device)
    time.sleep(1)

    print("Selecting photo …")
    select_first_gallery_photo(device)
    time.sleep(1)

    print("Next (1/2) …")
    click_next(device)

    print("Next (2/2) …")
    click_next(device)

    print("Entering caption …")
    enter_caption(device, caption)

    if ai_label:
        print("Marking as AI-generated …")
        enable_ai_label(device)

    print("Sharing …")
    click_share(device)

    print("Verifying …")
    verify_post(device, caption)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Post a photo to Instagram via ADB",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python instapost.py photo.jpg "Hello world!"
  python instapost.py /path/to/pic.png "My caption #tag" --device emulator-5554
  python instapost.py --list-devices
""",
    )
    parser.add_argument("photo", nargs="?", help="Local path to the photo (JPEG/PNG)")
    parser.add_argument("caption", nargs="?", default="", help="Post caption")
    parser.add_argument("--device", "-d", metavar="SERIAL",
                        help="ADB device serial (default: first connected device)")
    parser.add_argument("--ai-label", action="store_true",
                        help="Check the 'AI-generated content' toggle before sharing")
    parser.add_argument("--list-devices", action="store_true",
                        help="Print connected ADB devices and exit")
    args = parser.parse_args()

    if args.list_devices:
        devices = list_devices()
        if devices:
            print("\n".join(devices))
        else:
            print("No devices connected.")
        return

    if not args.photo:
        parser.error("photo argument is required")

    photo_path = Path(args.photo)
    if not photo_path.exists():
        sys.exit(f"File not found: {photo_path}")
    if photo_path.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp", ".heic"}:
        sys.exit("Unsupported file type. Use JPEG, PNG, WEBP, or HEIC.")

    device = connect(args.device)
    post_photo(device, str(photo_path), args.caption, ai_label=args.ai_label)


if __name__ == "__main__":
    main()
