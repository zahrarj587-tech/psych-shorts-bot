import json
import math
import re
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

IDEAS_FILE = Path("data/ideas.json")
OUTPUT_DIR = Path("output")
ASSETS_DIR = OUTPUT_DIR / "assets"
CAPTIONS_DIR = OUTPUT_DIR / "captions"

WIDTH, HEIGHT = 1080, 1920
FPS = 24


def get_audio_duration(audio_path: Path) -> float:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(audio_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return float(result.stdout.strip())


def parse_srt_time(time_str: str) -> float:
    h, m, rest = time_str.strip().split(":")
    s, ms = rest.replace(",", ".").split(".")
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0


def parse_srt(srt_path: Path) -> list[tuple[float, float, str]]:
    if not srt_path.exists():
        return []
    content = srt_path.read_text(encoding="utf-8").strip()
    if not content:
        return []
    blocks = re.split(r"\n\s*\n", content)
    items: list[tuple[float, float, str]] = []
    for block in blocks:
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if len(lines) >= 3 and "-->" in lines[1]:
            start_s, end_s = [p.strip() for p in lines[1].split("-->")]
            items.append((parse_srt_time(start_s), parse_srt_time(end_s), " ".join(lines[2:])))
    return items


def get_font(size: int) -> ImageFont.ImageFont:
    for path in [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/system/fonts/Roboto-Bold.ttf",
        "font.ttf",
    ]:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def get_active_cue(cues: list[tuple[float, float, str]], t: float):
    for idx, (s, e, txt) in enumerate(cues):
        if s <= t <= e:
            prog = max(0.0, min(1.0, (t - s) / max(0.2, e - s)))
            return idx, txt, prog
    return -1, "", 0.0


def speech_pulse(text: str, prog: float) -> float:
    if not text.strip():
        return 0.0
    syllables = max(4, len(re.findall(r"[aeiouyAEIOUY]+", text)) + int(len(text.split()) * 0.4))
    wave = abs(math.sin(prog * syllables * math.pi))
    edge = min(1.0, prog / 0.08) * min(1.0, (1.0 - prog) / 0.1)
    return (wave ** 1.3) * edge


def draw_stickman_frame(t: float, progress_ratio: float, cues: list[tuple[float, float, str]], fonts: dict) -> Image.Image:
    img = Image.new("RGB", (WIDTH, HEIGHT), (13, 21, 38))
    draw = ImageDraw.Draw(img, "RGBA")

    for x in range(0, WIDTH, 80):
        draw.line([(x, 0), (x, HEIGHT)], fill=(143, 176, 220, 18), width=1)
    for y in range(0, HEIGHT, 80):
        draw.line([(0, y), (WIDTH, y)], fill=(143, 176, 220, 18), width=1)

    r1_y = int(260 + math.sin(t * 1.8) * 18)
    r2_y = int(340 + math.cos(t * 1.5) * 16)
    draw.ellipse([(90, r1_y - 60), (210, r1_y + 60)], outline=(255, 134, 31, 70), width=4)
    draw.ellipse([(860, r2_y - 45), (950, r2_y + 45)], outline=(122, 176, 255, 70), width=4)

    cue_idx, cue_text, cue_prog = get_active_cue(cues, t)
    talk = speech_pulse(cue_text, cue_prog)

    tag_label = f"MINDSET · SCENE {cue_idx + 1}" if cue_idx >= 0 else "MINDSET · FOCUS"
    draw.rounded_rectangle([(70, 140), (1010, 305)], radius=24, fill=(18, 29, 50, 235), outline=(255, 134, 31, 150), width=3)
    draw.text((110, 168), tag_label, fill=(255, 168, 92, 255), font=fonts["tag"])
    bar_w = int(160 + max(0.0, min(1.0, progress_ratio)) * 740)
    draw.rounded_rectangle([(110, 245), (1010 - 110, 267)], radius=11, fill=(36, 52, 79, 255))
    draw.rounded_rectangle([(110, 245), (110 + bar_w, 267)], radius=11, fill=(255, 134, 31, 255))

    bob = math.sin(t * 2.5) * 7
    cx = int(540 + math.sin(t * 0.9) * 28)
    hip_y = int(1120 + bob)
    shoulder_y = int(850 + bob)
    head_y = int(620 + bob + math.sin(t * 3.1) * 6)

    draw.line([(120, 1490), (960, 1490)], fill=(135, 155, 185, 110), width=5)
    draw.ellipse([(cx - 130, 1474), (cx + 130, 1506)], fill=(4, 8, 16, 140))

    leg_swing = math.sin(t * 2.2) * 18 if cue_idx % 2 == 1 else 0
    draw.line([(cx - 24, hip_y), (cx - 65 - leg_swing, 1485)], fill=(244, 247, 251, 255), width=20)
    draw.line([(cx + 24, hip_y), (cx + 65 + leg_swing, 1485)], fill=(244, 247, 251, 255), width=20)

    draw.line([(cx, shoulder_y), (cx, hip_y)], fill=(244, 247, 251, 255), width=20)
    draw.rounded_rectangle([(cx - 62, shoulder_y - 26), (cx + 62, shoulder_y + 24)], radius=12, fill=(255, 134, 31, 255))
    tail_dx = int(math.sin(t * 3.5) * 14)
    draw.polygon(
        [
            (cx - 32, shoulder_y + 12),
            (cx + 8, shoulder_y + 12),
            (cx - 26 + tail_dx, shoulder_y + 175),
            (cx - 62 + tail_dx, shoulder_y + 168),
        ],
        fill=(255, 134, 31, 255),
    )

    gesture = math.sin(t * 4.4) * (35 if talk > 0.08 else 10)
    arm_l_x = int(cx - 145 + gesture)
    arm_l_y = int(shoulder_y + 95 - abs(gesture) * 0.6)
    arm_r_x = int(cx + 145 - gesture)
    arm_r_y = int(shoulder_y + 85 - (45 if cue_idx % 2 == 0 else 15))
    draw.line([(cx - 30, shoulder_y + 10), (arm_l_x, arm_l_y)], fill=(244, 247, 251, 255), width=18)
    draw.line([(cx + 30, shoulder_y + 10), (arm_r_x, arm_r_y)], fill=(244, 247, 251, 255), width=18)

    r_head = 112
    draw.ellipse([(cx - r_head, head_y - r_head), (cx + r_head, head_y + r_head)], fill=(244, 247, 251, 255), outline=(15, 23, 38, 255), width=5)
    draw.ellipse([(cx - 42, head_y - 16), (cx - 24, head_y + 12)], fill=(19, 29, 48, 255))
    draw.ellipse([(cx + 24, head_y - 16), (cx + 42, head_y + 12)], fill=(19, 29, 48, 255))
    draw.line([(cx - 52, head_y - 38), (cx - 18, head_y - 42)], fill=(19, 29, 48, 255), width=7)
    draw.line([(cx + 18, head_y - 42), (cx + 52, head_y - 38)], fill=(19, 29, 48, 255), width=7)

    mouth_y = head_y + 44
    if talk > 0.06:
        ry = max(5, int(6 + talk * 20))
        rx = max(14, int(24 - talk * 6))
        draw.ellipse([(cx - rx, mouth_y - ry), (cx + rx, mouth_y + ry)], fill=(19, 29, 48, 255))
        if talk > 0.45:
            draw.ellipse([(cx - rx + 6, mouth_y + 2), (cx + rx - 6, mouth_y + ry - 2)], fill=(255, 123, 123, 255))
    else:
        draw.arc([(cx - 28, mouth_y - 12), (cx + 28, mouth_y + 14)], start=15, end=165, fill=(19, 29, 48, 255), width=7)

    return img


def render_stickman_base_video(audio_path: Path, srt_path: Path, out_base: Path, duration: float) -> Path:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    cues = parse_srt(srt_path)
    fonts = {"tag": get_font(34)}
    total_frames = max(1, int(math.ceil(duration * FPS)))

    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "rawvideo",
        "-vcodec",
        "rawvideo",
        "-s",
        f"{WIDTH}x{HEIGHT}",
        "-pix_fmt",
        "rgb24",
        "-r",
        str(FPS),
        "-i",
        "-",
        "-an",
        "-c:v",
        "libx264",
        "-preset",
        "fast",
        "-crf",
        "22",
        "-pix_fmt",
        "yuv420p",
        str(out_base),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for f_idx in range(total_frames):
            t = f_idx / FPS
            frame = draw_stickman_frame(t, t / max(0.1, duration), cues, fonts)
            proc.stdin.write(frame.tobytes())
    finally:
        proc.stdin.close()
        ret = proc.wait()
        if ret != 0:
            raise RuntimeError(f"FFmpeg stickman render failed with code {ret}")
    return out_base


def ass_escape(text: str) -> str:
    return text.replace("\\", "").replace("{", "").replace("}", "")


def seconds_to_ass_time(t: float) -> str:
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def build_ass_captions(srt_path: Path, ass_path: Path) -> None:
    cues = parse_srt(srt_path)
    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {WIDTH}\n"
        f"PlayResY: {HEIGHT}\n"
        "ScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
        "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        "Style: Caption,DejaVu Sans,66,&H00F8FAFC&,&H000000FF&,&H00000000&,"
        "&H80000000&,-1,0,0,0,100,100,0,0,1,4,2,2,60,60,160,1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    lines = [header]
    for start_sec, end_sec, text in cues:
        words = text.split()
        grouped = [words[i : i + 3] for i in range(0, len(words), 3)]
        if not grouped:
            continue
        step = max(0.15, (end_sec - start_sec) / len(grouped))
        for idx, grp in enumerate(grouped):
            s_t = start_sec + idx * step
            e_t = end_sec if idx == len(grouped) - 1 else min(end_sec, s_t + step)
            lines.append(
                f"Dialogue: 0,{seconds_to_ass_time(s_t)},{seconds_to_ass_time(e_t)},"
                f"Caption,,0,0,0,,{ass_escape(' '.join(grp))}\n"
            )
    ass_path.write_text("".join(lines), encoding="utf-8")


def build_short_video(idea: dict) -> None:
    idea_id = idea.get("id", 1)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    CAPTIONS_DIR.mkdir(parents=True, exist_ok=True)

    audio_path = OUTPUT_DIR / f"short_{idea_id}.mp3"
    srt_path = CAPTIONS_DIR / f"short_{idea_id}.srt"
    ass_path = CAPTIONS_DIR / f"short_{idea_id}.ass"
    base_video = OUTPUT_DIR / f"base_{idea_id}.mp4"
    video_path = OUTPUT_DIR / f"short_{idea_id}.mp4"

    if not audio_path.exists():
        print(f"Missing audio: {audio_path}, skipping.")
        return

    duration = get_audio_duration(audio_path)
    build_ass_captions(srt_path, ass_path)
    render_stickman_base_video(audio_path, srt_path, base_video, duration)

    vf = f"ass={ass_path}" if ass_path.exists() else "null"
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(base_video),
        "-i",
        str(audio_path),
        "-vf",
        vf,
        "-map",
        "0:v",
        "-map",
        "1:a",
        "-c:v",
        "libx264",
        "-preset",
        "fast",
        "-crf",
        "22",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-pix_fmt",
        "yuv420p",
        "-t",
        f"{duration:.2f}",
        str(video_path),
    ]
    subprocess.run(cmd, check=True)
    for p in [base_video, ass_path]:
        if p.exists():
            p.unlink()
    print(f"Saved video: {video_path}")


def main() -> None:
    ideas = json.loads(IDEAS_FILE.read_text(encoding="utf-8"))
    for idea in ideas:
        build_short_video(idea)


if __name__ == "__main__":
    main()
