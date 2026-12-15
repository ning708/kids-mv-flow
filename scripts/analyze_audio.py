#!/usr/bin/env python3
"""Analyze an audio track for duration, BPM, and word-level timestamps."""

import argparse
import json
import shutil
import librosa
import numpy as np
from faster_whisper import WhisperModel


def main():
    parser = argparse.ArgumentParser(description="Analyze audio and transcribe word timestamps.")
    parser.add_argument("audio_path", help="Path to .wav or .mp3 audio file")
    parser.add_argument("--output", default="audio_analysis_raw.json", help="Output JSON path")
    parser.add_argument("--language", default="zh", help="Whisper language code (default: zh)")
    parser.add_argument(
        "--prompt",
        default="这是一首中文儿歌歌词，简体中文。",
        help="Initial prompt (or exact Suno lyrics) to guide transcription",
    )
    parser.add_argument("--model", default="medium", help="faster-whisper model size")
    args = parser.parse_args()

    y, sr = librosa.load(args.audio_path, sr=22050, mono=True)
    dur = librosa.get_duration(y=y, sr=sr)
    tempo, beat_frames = librosa.beat.beat_track(y=y, sr=sr)
    bpm = round(float(np.atleast_1d(tempo)[0]), 2)
    print(f"Duration: {dur:.2f}s | BPM: {bpm} | Beats: {len(beat_frames)}")

    try:
        model = WhisperModel(args.model, device="cpu", compute_type="int8", local_files_only=True)
    except Exception:
        print(f"Downloading faster-whisper '{args.model}' model (first run)...")
        model = WhisperModel(args.model, device="cpu", compute_type="int8")
    segments, _ = model.transcribe(
        args.audio_path,
        language=args.language,
        vad_filter=False,
        word_timestamps=True,
        initial_prompt=args.prompt,
    )

    segs = []
    for s in segments:
        words = [
            {"start": round(w.start, 2), "end": round(w.end, 2), "word": w.word}
            for w in (s.words or [])
        ]
        segs.append({
            "start": round(s.start, 2),
            "end": round(s.end, 2),
            "text": s.text.strip(),
            "words": words,
        })
        print(f"[{s.start:05.2f}s -> {s.end:05.2f}s] {s.text.strip()}")

    payload = {
        "duration": round(dur, 2),
        "bpm": bpm,
        "ffmpeg": shutil.which("ffmpeg"),
        "segments": segs,
    }
    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    print(f"Saved {args.output} | ffmpeg: {payload['ffmpeg']}")


if __name__ == "__main__":
    main()
