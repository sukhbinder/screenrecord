from contextlib import nullcontext
from io import StringIO
from unittest.mock import Mock

import pytest

from screenrecord import srecord


def test_interactive_option(monkeypatch):
    parser = srecord.create_parser()
    assert not parser.parse_args(["demo.gif"]).interactive
    args = parser.parse_args(["demo.gif", "--interactive"])
    capture = Mock()
    monkeypatch.setattr(srecord, "record", capture)
    srecord.mainrun(args)
    assert capture.call_args.kwargs["interactive"]
    monkeypatch.setattr(srecord, "get_win_size", lambda: [0, 0, 50, 50])
    srecord.main_active(args)
    assert capture.call_args.kwargs["interactive"]


def test_pause_skips_frames_and_preserves_active_duration(monkeypatch):
    now = 0
    frames = []

    def sleep(seconds):
        nonlocal now
        now += seconds

    def grab():
        frames.append(now)
        return object()

    keys = iter([False, True, False, False, True])
    monkeypatch.setattr(
        srecord, "_pause_key", lambda: nullcontext(lambda: next(keys, False))
    )
    monkeypatch.setattr(srecord, "time", Mock(monotonic=lambda: now, sleep=sleep))
    monkeypatch.setattr(srecord.ImageGrab, "grab", grab)
    save = Mock()
    monkeypatch.setattr(srecord.imageio, "mimsave", save)

    srecord.record("demo.gif", initdelay=0, duration=0.25, delay=0.1, interactive=True)

    assert frames[0] == 0
    assert frames[1] > 0.1
    assert len(frames) == 3
    save.assert_called_once()
    assert len(save.call_args.args[1]) == 3


def test_interactive_requires_a_terminal(monkeypatch):
    monkeypatch.setattr(srecord.sys, "stdin", StringIO("p"))
    with pytest.raises(ValueError, match="requires a terminal"):
        with srecord._pause_key():
            pytest.fail("should not read redirected input")


@pytest.mark.skipif(srecord.sys.platform != "win32", reason="Windows console")
def test_windows_pause_key(monkeypatch):
    import msvcrt

    terminal = Mock()
    terminal.isatty.return_value = True
    monkeypatch.setattr(srecord.sys, "stdin", terminal)
    monkeypatch.setattr(msvcrt, "kbhit", Mock(side_effect=[False, True, True, True]))
    monkeypatch.setattr(msvcrt, "getwch", Mock(side_effect=["\xe0", "P", "p", "P"]))
    with srecord._pause_key() as pressed:
        assert not pressed()
        assert not pressed()  # extended key with scan code P
        assert pressed()
        assert pressed()
