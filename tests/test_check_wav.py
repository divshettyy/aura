import json
import wave

import numpy as np
import pytest

from aura.voice.check_wav import FRAME, MAX_SAMPLES, RATE, demo, main, read_wav, replay


def write(path, data, channels=1, width=2, rate=RATE):
    with wave.open(str(path), "wb") as out:
        out.setparams((channels, width, rate, 0, "NONE", ""))
        out.writeframes(data.tobytes())


def test_roundtrip(tmp_path, capsys):
    sample = tmp_path / "private.wav"
    write(sample, demo())
    expected = {
        "input_ms": 2720,
        "threshold_rms": 150,
        "detected": True,
        "first_loud_ms": 640,
        "kept_from_ms": 400,
        "stopped_ms": 2080,
        "first_loud_after_stop_ms": None,
        "full_scale_samples": 0,
    }
    for source in (["--demo"], [str(sample)]):
        main(source)
        assert json.loads(capsys.readouterr().out) == expected
    assert list(tmp_path.iterdir()) == [sample]


def test_late_audio_after_start_timeout():
    data = np.pad(demo(), (4 * RATE, 0))
    result = replay(data, 0)
    assert not result["detected"]
    assert result["kept_from_ms"] is None
    assert result["stopped_ms"] == 4000
    assert result["first_loud_after_stop_ms"] == 4640


def test_gap_and_high_noise_floor():
    result = replay(np.tile(demo(), 2), 0)
    assert result["first_loud_after_stop_ms"] == 3360
    assert not replay(demo(), 900)["detected"]


def test_partial_frame_and_short_burst():
    data = np.zeros(16 * FRAME + 1, dtype=np.int16)
    data[:2] = [-32768, 32767]
    result = replay(data, 0)
    assert result["full_scale_samples"] == 2
    assert result["stopped_ms"] == 960
    assert replay(data[:2], 0)["stopped_ms"] == 0.125


def test_max_duration():
    result = replay(np.full(13 * RATE, 500, np.int16), 0)
    assert result["stopped_ms"] == result["first_loud_after_stop_ms"] == 12000


@pytest.mark.parametrize("noise", ["nan", "inf", "-1", "32769"])
def test_noise_bounds(noise, capsys):
    with pytest.raises(SystemExit) as err:
        main(["--demo", "--noise-floor", noise])
    assert err.value.code == 2
    assert "noise floor" in capsys.readouterr().err


@pytest.mark.parametrize("options", [{"channels": 2}, {"width": 1}, {"rate": 44100}])
def test_format(tmp_path, options):
    path = tmp_path / "bad.wav"
    write(path, demo(), **options)
    with pytest.raises(ValueError, match="mono"):
        read_wav(path)


@pytest.mark.parametrize("length", [0, MAX_SAMPLES + 1])
def test_duration(tmp_path, length):
    path = tmp_path / "length.wav"
    write(path, np.zeros(length, dtype=np.int16))
    with pytest.raises(ValueError, match="60"):
        read_wav(path)


def test_truncated(tmp_path):
    path = tmp_path / "truncated.wav"
    write(path, demo())
    path.write_bytes(path.read_bytes()[:-1])
    with pytest.raises(ValueError, match="incomplete"):
        read_wav(path)


def test_bad_header(tmp_path, capsys):
    path = tmp_path / "invalid.wav"
    path.write_bytes(b"broken")
    with pytest.raises(SystemExit) as err:
        main([str(path)])
    assert err.value.code == 2
    assert "Traceback" not in capsys.readouterr().err
