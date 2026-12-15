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


def _build_draft_overlay_video(shots, total_dur, out_path, fps=10):
    """Render a tiny 280x38 RGBA overlay video showing 'shot_XX | XX.Xs' via Pillow."""
    from PIL import Image, ImageDraw, ImageFont

    w, h = 280, 38
    try:
        font = ImageFont.load_default(size=20)
    except TypeError:
        font = ImageFont.load_default()

    total_frames = int(math.ceil(total_dur * fps))
    cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgba",
        "-s", f"{w}x{h}", "-r", str(fps),
        "-i", "-",
        "-c:v", "png", "-pix_fmt", "rgba",
        out_path,
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

    shot_idx = 0
    for f_idx in range(total_frames):
        t = f_idx / fps
        while shot_idx + 1 < len(shots) and t >= float(shots[shot_idx]["end"]):
            shot_idx += 1
        sid = shots[shot_idx]["id"]
        src_id = shots[shot_idx].get("source_clip")
        label = f"{sid} (<-{src_id}) | {t:05.1f}s" if src_id else f"{sid} | {t:05.1f}s"

        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(im)
        draw.rounded_rectangle([0, 0, w - 1, h - 1], radius=8, fill=(0, 0, 0, 175))
        draw.text((12, 8), label, font=font, fill=(255, 255, 255, 255))
        proc.stdin.write(im.tobytes())

    proc.stdin.close()
    _, err = proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(f"Overlay render failed:\n{err.decode(errors='ignore')[-1000:]}")


def assemble_mv(storyboard_path, clips_dir, output_path, width=None, height=None, fps=24, draft_overlay=False):
    with open(storyboard_path, "r", encoding="utf-8") as f:
        sb = json.load(f)

    audio_file = sb["audio_file"]
    shots = sb["shots"]
    total_dur = float(sb["duration_sec"])

    first_clip_id = shots[0].get("source_clip") or shots[0]["id"]
    first_clip = os.path.join(clips_dir, f"{first_clip_id}.mp4")
    src_w, src_h, _ = probe_video(first_clip)
    target_w = width or src_w
    target_h = height or src_h

    with tempfile.TemporaryDirectory() as tmpdir:
        segment_files = []
        for idx, shot in enumerate(shots):
            sid = shot["id"]
            src_id = shot.get("source_clip") or sid
            clip_path = os.path.join(clips_dir, f"{src_id}.mp4")
            if not os.path.exists(clip_path):
                raise FileNotFoundError(f"Missing clip for {sid} (source={src_id}): {clip_path}")

            dur = round(float(shot["end"]) - float(shot["start"]), 3)
            _, _, clip_dur = probe_video(clip_path)
            seg_path = os.path.join(tmpdir, f"{idx:02d}_{sid}.mp4")

            vf_parts = [
                f"scale={target_w}:{target_h}:force_original_aspect_ratio=increase",
                f"crop={target_w}:{target_h}",
                f"fps={fps}",
            ]
            if shot.get("mirror"):
                vf_parts.append("hflip")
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

        if draft_overlay:
            overlay_mov = os.path.join(tmpdir, "overlay.mov")
            _build_draft_overlay_video(shots, total_dur, overlay_mov, fps=10)
            run([
                "ffmpeg", "-y",
                "-i", concat_video,
                "-i", overlay_mov,
                "-i", audio_file,
                "-filter_complex", "[0:v][1:v]overlay=10:10:shortest=1[v]",
                "-map", "[v]", "-map", "2:a:0",
                "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k",
                "-t", f"{total_dur:.3f}",
                "-movflags", "+faststart",
                output_path,
            ])
        else:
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
    print(f"Assembled {len(shots)} shots ({target_w}x{target_h} @ {fps}fps, draft_overlay={draft_overlay}) -> {output_path}")


def build_contact_sheet(storyboard_path, clips_dir, grid_path, cols=4):
    with open(storyboard_path, "r", encoding="utf-8") as f:
        sb = json.load(f)
    shots = sb["shots"]
    rows = math.ceil(len(shots) / cols)

    with tempfile.TemporaryDirectory() as tmpdir:
        thumbs = []
        for idx, shot in enumerate(shots):
            sid = shot["id"]
            src_id = shot.get("source_clip") or sid
            clip_path = os.path.join(clips_dir, f"{src_id}.mp4")
            thumb_path = os.path.join(tmpdir, f"{idx:02d}.png")
            run([
                "ffmpeg", "-y", "-ss", "2.0", "-i", clip_path,
                "-vframes", "1",
                "-vf", "scale=480:270:force_original_aspect_ratio=increase,crop=480:270" + (",hflip" if shot.get("mirror") else ""),
                thumb_path,
            ])
            tag = f"{sid}<-{src_id}" if shot.get("source_clip") else sid
            thumbs.append((thumb_path, f"{tag} ({shot['start']:.1f}s-{shot['end']:.1f}s)"))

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
    parser.add_argument("--draft-overlay", action="store_true", help="Burn shot ID + live seconds onto top-left for draft review")
    args = parser.parse_args()

    if args.images_dir and args.grid:
        build_image_contact_sheet(args.storyboard, args.images_dir, args.grid, cols=args.cols)
    if args.clips_dir and args.output:
        assemble_mv(args.storyboard, args.clips_dir, args.output, draft_overlay=args.draft_overlay)
        if args.grid and not args.images_dir:
            build_contact_sheet(args.storyboard, args.clips_dir, args.grid, cols=args.cols)
