#!/usr/bin/env python3
"""Assemble a multi-shot MV from storyboard.json + audio track using ffmpeg."""

import argparse
import json
import math
import os
import subprocess
import tempfile


def run(cmd):
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Command failed: {' '.join(cmd)}\n{res.stderr[-1500:]}")
    return res


def probe_video(path):
    res = run([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height,r_frame_rate,duration",
        "-of", "json", path,
    ])
    info = json.loads(res.stdout)["streams"][0]
    return int(info["width"]), int(info["height"]), float(info.get("duration", 5.0))


def assemble_mv(storyboard_path, clips_dir, output_path, width=None, height=None, fps=24):
    with open(storyboard_path, "r", encoding="utf-8") as f:
        sb = json.load(f)

    audio_file = sb["audio_file"]
    shots = sb["shots"]
    total_dur = float(sb["duration_sec"])

    first_clip = os.path.join(clips_dir, f"{shots[0]['id']}.mp4")
    src_w, src_h, _ = probe_video(first_clip)
    target_w = width or src_w
    target_h = height or src_h

    with tempfile.TemporaryDirectory() as tmpdir:
        segment_files = []
        for idx, shot in enumerate(shots):
            sid = shot["id"]
            clip_path = os.path.join(clips_dir, f"{sid}.mp4")
            if not os.path.exists(clip_path):
                raise FileNotFoundError(f"Missing clip: {clip_path}")

            dur = round(float(shot["end"]) - float(shot["start"]), 3)
            _, _, clip_dur = probe_video(clip_path)
            seg_path = os.path.join(tmpdir, f"{idx:02d}_{sid}.mp4")

            vf_parts = [
                f"scale={target_w}:{target_h}:force_original_aspect_ratio=increase",
                f"crop={target_w}:{target_h}",
                f"fps={fps}",
            ]
            if dur > clip_dur:
                pts_factor = dur / max(0.1, clip_dur)
                vf_parts.append(f"setpts={pts_factor:.4f}*PTS")
            vf_parts.extend(["format=yuv420p", "setsar=1"])
            if idx == 0:
                vf_parts.append("fade=t=in:st=0:d=0.4")
            if idx == len(shots) - 1:
                vf_parts.append(f"fade=t=out:st={max(0.1, dur - 0.6):.3f}:d=0.6")

            vf = ",".join(vf_parts)
            run([
                "ffmpeg", "-y", "-i", clip_path,
                "-an", "-t", f"{dur:.3f}",
                "-vf", vf,
                "-c:v", "libx264", "-preset", "fast", "-crf", "18",
                seg_path,
            ])
            segment_files.append(seg_path)

        concat_list = os.path.join(tmpdir, "concat.txt")
        with open(concat_list, "w", encoding="utf-8") as cf:
            for sp in segment_files:
                cf.write(f"file '{sp}'\n")

        concat_video = os.path.join(tmpdir, "video_only.mp4")
        run([
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_list,
            "-c", "copy", concat_video,
        ])

        run([
            "ffmpeg", "-y",
            "-i", concat_video,
            "-i", audio_file,
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-t", f"{total_dur:.3f}",
            "-movflags", "+faststart",
            output_path,
        ])
    print(f"Assembled {len(shots)} shots ({target_w}x{target_h} @ {fps}fps) -> {output_path}")


def build_contact_sheet(storyboard_path, clips_dir, grid_path, cols=4):
    with open(storyboard_path, "r", encoding="utf-8") as f:
        sb = json.load(f)
    shots = sb["shots"]
    rows = math.ceil(len(shots) / cols)

    with tempfile.TemporaryDirectory() as tmpdir:
        thumbs = []
        for idx, shot in enumerate(shots):
            sid = shot["id"]
            clip_path = os.path.join(clips_dir, f"{sid}.mp4")
            thumb_path = os.path.join(tmpdir, f"{idx:02d}.png")
            run([
                "ffmpeg", "-y", "-ss", "2.0", "-i", clip_path,
                "-vframes", "1",
                "-vf", "scale=480:270:force_original_aspect_ratio=increase,crop=480:270",
                thumb_path,
            ])
            thumbs.append((thumb_path, f"{sid} ({shot['start']:.1f}s-{shot['end']:.1f}s)"))

        from PIL import Image, ImageDraw
        grid = Image.new("RGB", (cols * 480, rows * 270), (20, 20, 20))
        draw = ImageDraw.Draw(grid)
        for i, (tpath, label) in enumerate(thumbs):
            col, row = i % cols, i // cols
            x, y = col * 480, row * 270
            img = Image.open(tpath)
            grid.paste(img, (x, y))
            draw.rectangle([x, y, x + 220, y + 26], fill=(0, 0, 0))
            draw.text((x + 8, y + 6), label, fill=(255, 255, 255))
        grid.save(grid_path, quality=92)
    print(f"Created {cols}x{rows} contact sheet -> {grid_path}")


def build_image_contact_sheet(storyboard_path, images_dir, grid_path, cols=4):
    with open(storyboard_path, "r", encoding="utf-8") as f:
        sb = json.load(f)
    shots = sb["shots"]
    rows = math.ceil(len(shots) / cols)

    from PIL import Image, ImageDraw
    grid = Image.new("RGB", (cols * 480, rows * 270), (20, 20, 20))
    draw = ImageDraw.Draw(grid)
    for i, shot in enumerate(shots):
        sid = shot["id"]
        img_path = None
        for ext in (".jpg", ".jpeg", ".png", ".webp"):
            cand = os.path.join(images_dir, f"{sid}{ext}")
            if os.path.exists(cand):
                img_path = cand
                break
        if not img_path:
            raise FileNotFoundError(f"Missing keyframe image for {sid} in {images_dir}")
        col, row = i % cols, i // cols
        x, y = col * 480, row * 270
        img = Image.open(img_path).convert("RGB").resize((480, 270), Image.Resampling.LANCZOS)
        grid.paste(img, (x, y))
        label = f"{sid} ({shot['start']:.1f}s-{shot['end']:.1f}s)"
        draw.rectangle([x, y, x + 220, y + 26], fill=(0, 0, 0))
        draw.text((x + 8, y + 6), label, fill=(255, 255, 255))
    grid.save(grid_path, quality=92)
    print(f"Created {cols}x{rows} image contact sheet -> {grid_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--storyboard", required=True)
    parser.add_argument("--clips-dir", default="")
    parser.add_argument("--images-dir", default="")
    parser.add_argument("--output", default="")
    parser.add_argument("--grid", default="")
    parser.add_argument("--cols", type=int, default=4)
    args = parser.parse_args()

    if args.images_dir and args.grid:
        build_image_contact_sheet(args.storyboard, args.images_dir, args.grid, cols=args.cols)
    if args.clips_dir and args.output:
        assemble_mv(args.storyboard, args.clips_dir, args.output)
        if args.grid and not args.images_dir:
            build_contact_sheet(args.storyboard, args.clips_dir, args.grid, cols=args.cols)
