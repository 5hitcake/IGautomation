"""Gemeinsames Rendern: Pixel-Leinwand 180x320 -> 1080x1920 MP4 mit Ton."""
import os
import subprocess
import tempfile
import wave

from PIL import Image

W, H = 180, 320
SCALE = 6
FPS = 30


def write_video(frames, audio, out, fps=FPS, scale=SCALE):
    """frames: Iterator von RGBA/RGB-Bildern in W x H; audio: int16-Array (mono, 44,1 kHz)."""
    from audio import SR
    with tempfile.TemporaryDirectory() as tmp:
        wav = os.path.join(tmp, "a.wav")
        with wave.open(wav, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes(audio.tobytes())
        cmd = ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", f"{W * scale}x{H * scale}", "-r", str(fps), "-i", "-", "-i", wav,
               "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
               "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", out]
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        n = 0
        for img in frames:
            big = img.convert("RGB").resize((W * scale, H * scale), Image.NEAREST)
            p.stdin.write(big.tobytes())
            n += 1
        p.stdin.close()
        if p.wait() != 0:
            raise RuntimeError("ffmpeg fehlgeschlagen")
    return n
