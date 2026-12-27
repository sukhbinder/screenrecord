import imageio
import time
from PIL import ImageGrab
import argparse
import numpy as np

from contextlib import contextmanager, nullcontext
from threading import Timer
import sys

if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    shcore = ctypes.windll.shcore

    # Define necessary constants and functions
    PROCESS_PER_MONITOR_DPI_AWARE = 2
    shcore.SetProcessDpiAwareness(PROCESS_PER_MONITOR_DPI_AWARE)

    def get_dpi_for_window(hwnd):
        """Get the DPI scaling factor for the given window."""
        try:
            return shcore.GetDpiForWindow(hwnd)
        except Exception:
            # Fallback to 96 DPI (100% scaling) if GetDpiForWindow fails
            return 96

    def get_active_window_info():
        hwnd = user32.GetForegroundWindow()

        if not hwnd:
            return None

        # Get the DPI scaling factor for the window
        dpi = get_dpi_for_window(hwnd)
        scaling_factor = dpi / 96.0  # 96 DPI is 100% scaling

        # Get the client area dimensions
        client_rect = wintypes.RECT()
        user32.GetClientRect(hwnd, ctypes.byref(client_rect))

        # Convert client coordinates to screen coordinates
        client_point = wintypes.POINT()
        client_point.x = client_rect.left
        client_point.y = client_rect.top
        user32.ClientToScreen(hwnd, ctypes.byref(client_point))

        # Get the window dimensions and adjust for DPI scaling
        x = int(client_point.x / scaling_factor)
        y = int(client_point.y / scaling_factor)
        width = int((client_rect.right - client_rect.left) / scaling_factor)
        height = int((client_rect.bottom - client_rect.top) / scaling_factor)

        return x, y, width, height

    def screensize():
        """Returns the width and height of the screen as a two-integer tuple."""
        # Get the screen dimensions and adjust for DPI scaling
        hwnd = user32.GetDesktopWindow()
        dpi = get_dpi_for_window(hwnd)
        scaling_factor = dpi / 96.0

        width = int(user32.GetSystemMetrics(0) / scaling_factor)
        height = int(user32.GetSystemMetrics(1) / scaling_factor)

        return width, height


if sys.platform == "darwin":
    from Quartz import (
        CGWindowListCopyWindowInfo,
        kCGWindowListOptionOnScreenOnly,
        kCGNullWindowID,
    )
    from AppKit import NSWorkspace
    import Quartz

    def get_active_window_info():
        # Get the currently active application
        active_app = NSWorkspace.sharedWorkspace().frontmostApplication()
        active_pid = active_app.processIdentifier()

        # Get the list of all on-screen windows
        window_list = CGWindowListCopyWindowInfo(
            kCGWindowListOptionOnScreenOnly, kCGNullWindowID
        )

        # Filter windows belonging to the active application
        for window in window_list:
            if window.get("kCGWindowOwnerPID") == active_pid:
                window_title = window.get("kCGWindowName", "Unknown")
                window_bounds = window.get("kCGWindowBounds", {})
                returndict = {
                    "application": active_app.localizedName(),
                    "pid": active_pid,
                    "title": window_title,
                    "bounds": window_bounds,
                }
                return (
                    window_bounds["X"],
                    window_bounds["Y"],
                    window_bounds["Width"],
                    window_bounds["Height"],
                )

        return None

    def screensize():
        return (
            Quartz.CGDisplayPixelsWide(Quartz.CGMainDisplayID()),
            Quartz.CGDisplayPixelsHigh(Quartz.CGMainDisplayID()),
        )


def get_win_size():
    if sys.platform == "darwin":
        screen_width, screen_height = screensize()
    else:
        screen_width, screen_height = ImageGrab.grab().size

    window = get_active_window_info()
    # Get window geometry
    win_x, win_y, win_width, win_height = window

    # Calculate as a percentage of screen size
    width = round((win_width / screen_width) * 100, 2)
    height = round((win_height / screen_height) * 100, 2)
    left = round((win_x / screen_width) * 100, 2)
    top = round((win_y / screen_height) * 100, 2)
    return left, top, width, height


def get_window(args):
    print("Starting in 5 secs....")

    def wrapper():
        main_active(args)

    t = Timer(5.0, wrapper)
    t.start()

EXAMPLE = """
 Examples:

  # Record the active window (you select it with mouse) as a GIF
  record demo.gif -aw

  # Record fullscreen for 10 seconds at 15 FPS
  record fullscreen.mp4 -f -dur 10 --fps 15

  # Record a specific region as a GIF with infinite loop
  record region.gif --bbox 0 0 50 50 -l 0

  # Record active window, save individual frames to temp folder
  record clip.gif -aw -s

"""


def create_parser():
    parser = argparse.ArgumentParser(
         prog="record", description="Screen Recording with python",
         epilog=EXAMPLE,
         formatter_class=argparse.RawDescriptionHelpFormatter,
       )
    parser.add_argument(
        "filename",
        type=str,
        default="test.gif",
        help="filename can be mp4 or gif or mov",
    )
    parser.add_argument(
        "-i",
        "--initdelay",
        type=int,
        default=5,
        help="Initial delay in seconds, default 5 s",
    )
    parser.add_argument(
        "-l",
        "--loop",
        type=int,
        default=5,
        help="No of loops for GIF, default 5 (0 = infinite loop)",
    )
    parser.add_argument(
        "--fps",
        type=int,
        default=10,
        help="FPS, default is 10",
    )
    parser.add_argument(
        "-d",
        "--delay",
        type=float,
        default=0.1,
        help="Delay between frames in seconds, default 0.1 s",
    )
    parser.add_argument(
        "-dur",
        "--duration",
        type=int,
        default=20,
        help="Duration of capture, default 20s",
    )
    parser.add_argument(
        "--bbox",
        type=float,
        nargs="+",
        default=[0, 0, 50, 50],
        help="Bounding box, default (0, 0, 50, 50)",
    )
    parser.add_argument(
        "-f", "--fullscreen", action="store_true", help="Record fullscreen"
    )
    parser.add_argument(
        "-aw",
        "--activewindow",
        action="store_true",
        help="Allows user to select an active window to record.",
    )
    parser.add_argument(
        "-s",
        "--save",
        action="store_true",
        help="Save frames used for creating the gif/mp4",
    )
    parser.add_argument(
        "--interactive",
        action="store_true",
        help="Press P in the recording terminal to pause or resume",
    )
    return parser


@contextmanager
def _pause_key():
    """Poll only the recording terminal, without installing a global hotkey."""
    if not sys.stdin or not sys.stdin.isatty():
        raise ValueError("--interactive requires a terminal")

    if sys.platform == "win32":
        import msvcrt

        def pressed():
            if not msvcrt.kbhit():
                return False
            key = msvcrt.getwch()
            if key in ("\x00", "\xe0"):
                msvcrt.getwch()  # consume the scan code of a special key
                return False
            return key.lower() == "p"

        yield pressed
    else:
        import os
        import select
        import termios
        import tty

        fd = sys.stdin.fileno()
        original = termios.tcgetattr(fd)

        def pressed():
            ready, _, _ = select.select([fd], [], [], 0)
            return bool(ready) and os.read(fd, 1).lower() == b"p"

        try:
            tty.setcbreak(fd)
            yield pressed
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, original)


def record(
    outfilename,
    initdelay=5,
    delay=0.1,
    duration=5,
    area=None,
    save=False,
    fps=10,
    loop=5,
    interactive=False,
):
    area_pix = area
    if area:
        screen_width, screen_height = ImageGrab.grab().size
        left_percent, top_percent, width_percent, height_percent = area
        # Convert percentages to pixel values
        left = int(screen_width * (left_percent / 100))
        top = int(screen_height * (top_percent / 100))
        right = int(screen_width * ((left_percent + width_percent) / 100))
        bottom = int(screen_height * ((top_percent + height_percent) / 100))
        area_pix = (left, top, right, bottom)

    img = []
    time.sleep(initdelay)
    print("Started..\a")
    with _pause_key() if interactive else nullcontext() as pressed:
        if interactive:
            print("Press P in this terminal to pause or resume.")
        end = time.monotonic() + duration
        while not img or time.monotonic() < end:
            if pressed and pressed():
                paused_at = time.monotonic()
                print("Paused. Press P to resume.")
                while not pressed():
                    time.sleep(0.05)
                end += time.monotonic() - paused_at
                print("Resumed.")

            start = time.monotonic()
            still = ImageGrab.grab()
            if area:
                still = still.crop(area_pix)
            img.append(still)
            now = time.monotonic()
            time.sleep(max(0, min(start + delay, end) - now))
    print("Ended..\a\a")
    imageio.mimsave(outfilename, img, fps=fps, loop=loop)

    if save:
        import tempfile
        import os

        temp_dir = tempfile.mkdtemp()
        print(f"Saving frames to temporaru folder: {temp_dir}")
        # Save all frames to temp directory
        for i, frame in enumerate(img):
            frame_filename = os.path.join(temp_dir, f"frame_{i}.png")
            frame.save(frame_filename)
        print(f"All frames saved to: {temp_dir}")


def main_active(args):
    active_window_info = get_win_size()
    record(
        args.filename,
        initdelay=0,
        duration=args.duration,
        delay=args.delay,
        area=active_window_info,
        save=args.save,
        fps=args.fps,
        loop=args.loop,
        interactive=args.interactive,
    )


def main():
    parser = create_parser()
    args = parser.parse_args()
    mainrun(args)


def mainrun(args):
    if args.activewindow:
        print("Please select active window")
        get_window(args)
    else:
        area = args.bbox
        if args.fullscreen:
            area = None

        record(
            args.filename,
            initdelay=args.initdelay,
            duration=args.duration,
            delay=args.delay,
            area=area,
            interactive=args.interactive,
        )


if __name__ == "__main__":
    main()
