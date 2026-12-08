import os
import shutil
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw

W, H = 1080, 1920
FPS = 24
DURATION = 6
IMAGE_NAME = "bg_scene.jpg"
OUT_VIDEO = "test_cinematic.mp4"

IMAGE_URL = (
    "https://image.pollinations.ai/prompt/"
    "dark%20moody%20cinematic%20lonely%20silhouette%20looking%20at%20horizon%20"
    "soft%20blue%20and%20amber%20lighting%20atmospheric%20minimalist"
    f"?width={W}&height={H}&nologo=true"
)


def prepare_fallback_image(path: str):
    img = Image.new("RGB", (W, H), (10, 13, 24))
    draw = ImageDraw.Draw(img)
    for y in range(H):
        ratio = y / H
        r = int(10 + ratio * 16)
        g = int(13 + ratio * 22)
        b = int(24 + ratio * 42)
        draw.line([(0, y), (W, y)], fill=(r, g, b))

    cx, cy = W // 2, 760
    for rad in range(360, 40, -20):
        alpha_factor = 1.0 - (rad / 380.0)
        c = (
            min(255, int(25 + 45 * alpha_factor)),
            min(255, int(40 + 75 * alpha_factor)),
            min(255, int(75 + 140 * alpha_factor)),
        )
        draw.ellipse((cx - rad, cy - rad, cx + rad, cy + rad), fill=c)

    img.save(path, format="JPEG", quality=92)


def is_valid_image(path: str) -> bool:
    p = Path(path)
    if not p.exists() or p.stat().st_size < 4000:
        return False
    try:
        with Image.open(p) as im:
            im.verify()
        with Image.open(p) as im2:
            im2.load()
            return im2.width > 100 and im2.height > 100
    except Exception:
        return False


def get_background():
    if is_valid_image(IMAGE_NAME):
        return
    if Path(IMAGE_NAME).exists():
        os.remove(IMAGE_NAME)

    print("Downloading background image...")
    res = subprocess.run(
        ["curl", "-fsSL", "--max-time", "30", IMAGE_URL, "-o", IMAGE_NAME],
        capture_output=True,
    )
    if res.returncode != 0 or not is_valid_image(IMAGE_NAME):
        if Path(IMAGE_NAME).exists():
            os.remove(IMAGE_NAME)
        print("Using built-in dark atmospheric backdrop...")
        prepare_fallback_image(IMAGE_NAME)


def main():
    get_background()

    vf_chain = (
        f"scale=1280:2276:force_original_aspect_ratio=increase,"
        f"crop={W}:{H},"
        f"zoompan=z='min(zoom+0.0018,1.12)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={FPS*DURATION}:s={W}x{H}:fps={FPS},"
        f"drawbox=x=0:y=0:w={W}:h={H}:color=black@0.28:t=fill,"
        f"ass=subs.ass"
    )

    ass_content = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {W}\n"
        f"PlayResY: {H}\n\n"
        "[V4+ Styles]\n"
        "Style: Default,Arial,84,&H00FFFFFF,&H000000FF,&H80000000,&H80000000,-1,0,0,0,100,100,0,0,1,3,2,2,48,48,48,1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        "Dialogue: 0,0:00:00.00,0:00:03.00,Default,,0,0,660,,{\\c&H0054D4FF&}Why{\\c&H00FFFFFF&} do {\\c&H0054D4FF&}quiet minds{\\c&H00FFFFFF&} carry\\Nthe {\\c&H0054D4FF&}heaviest{\\c&H00FFFFFF&} weight?\n"
        "Dialogue: 0,0:00:03.00,0:00:06.00,Default,,0,0,660,,{\\c&H0054D4FF&}Silence{\\c&H00FFFFFF&} isn't peace\\Nwhen it's {\\c&H0054D4FF&}self-protection.{\\c&H00FFFFFF&}\n"
    )

    with open("subs.ass", "w", encoding="utf-8") as f:
        f.write(ass_content)

    cmd = [
        "ffmpeg",
        "-y",
        "-loop", "1",
        "-t", str(DURATION),
        "-i", IMAGE_NAME,
        "-vf", vf_chain,
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-preset", "fast",
        "-crf", "23",
        OUT_VIDEO,
    ]

    print("Rendering cinematic sample...")
    subprocess.run(cmd, check=True)

    for tmp in ("subs.ass", IMAGE_NAME):
        if os.path.exists(tmp):
            os.remove(tmp)

    dl_dir = Path.home() / "storage" / "downloads"
    if dl_dir.exists():
        shutil.copy2(OUT_VIDEO, dl_dir / OUT_VIDEO)
        print(f"Copied to {dl_dir / OUT_VIDEO}")

    print(f"Done! Saved {OUT_VIDEO}")


if __name__ == "__main__":
    main()
