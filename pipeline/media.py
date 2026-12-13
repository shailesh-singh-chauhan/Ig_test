"""ffmpeg + WAV helpers. ffmpeg comes from the imageio-ffmpeg wheel, so nothing
needs installing on Windows or on the GitHub Actions runner."""
from __future__ import annotations

import subprocess
import wave
from pathlib import Path


def ffmpeg_exe() -> str:
    from imageio_ffmpeg import get_ffmpeg_exe
    return get_ffmpeg_exe()


def run_ffmpeg(args: list[str]) -> None:
    cmd = [ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y", *args]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg failed:\n" + r.stderr[-3000:])


def wav_duration(p: Path) -> float:
    with wave.open(str(p)) as w:
        return w.getnframes() / w.getframerate()


def write_silence(p: Path, seconds: float, rate: int = 44100) -> None:
    with wave.open(str(p), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * int(seconds * rate))


def concat_wavs(parts: list[Path], pads: list[float], out: Path) -> None:
    """Concatenate mono 16-bit WAVs, appending `pad` seconds of silence after each."""
    params = None
    chunks: list[bytes] = []
    for p, pad in zip(parts, pads):
        with wave.open(str(p)) as w:
            if params is None:
                params = w.getparams()
            elif (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (params.framerate, params.nchannels, params.sampwidth):
                raise RuntimeError(f"{p.name}: WAV format differs from the first scene")
            chunks.append(w.readframes(w.getnframes()))
        chunks.append(b"\x00" * int(round(pad * params.framerate)) * params.sampwidth * params.nchannels)
    with wave.open(str(out), "wb") as o:
        o.setparams(params)
        for c in chunks:
            o.writeframes(c)


def media_duration(p: Path) -> float:
    """Duration of any media file, parsed from ffmpeg's banner (no ffprobe in the wheel)."""
    import re
    r = subprocess.run([ffmpeg_exe(), "-hide_banner", "-i", str(p)], capture_output=True, text=True)
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr)
    if not m:
        raise RuntimeError(f"could not read duration of {p}")
    h, mnt, s = m.groups()
    return int(h) * 3600 + int(mnt) * 60 + float(s)
