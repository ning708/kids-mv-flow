---
name: kids-mv-flow
description: >-
  End-to-end workflow for turning a Suno children's song (.wav/.mp3) into a 720p
  animated kids' MV with character consistency, synced karaoke subtitles, and
  optional 2K covers using local Python/FFmpeg/Remotion plus the browser
  subagent operating Google Flow (flow.google.com). Use when the user asks to
  create an animated MV or music video from a song/audio file via Google Flow.
---

# Kids MV Production Workflow (Suno + Google Flow + Remotion)

Follow this hybrid pipeline to produce a cohesive, beat-synced animated MV while minimizing Google Flow credit usage and preventing character drift.

## Prerequisites & Key Rules

1. **Local Environment Dependencies (Check First on a New Machine)**:
   Before starting Step 1, verify that the local machine has the required CLI tools and Python packages:
   - **System binaries**: `python3` (or `python` on Windows), `ffmpeg` & `ffprobe` (for audio/video assembly), `node` & `npm` (v18+ for Remotion subtitle rendering).
     - **macOS**: `brew install ffmpeg node`
     - **Windows (PowerShell)**: `winget install Gyan.FFmpeg OpenJS.NodeJS.LTS`
     - **Linux (Ubuntu/Debian)**: `sudo apt update && sudo apt install -y ffmpeg nodejs npm`
   - **Python packages**: `librosa`, `numpy`, `faster-whisper`, `Pillow` (`PIL`).
     - Install (all OS): `pip3 install librosa numpy faster-whisper pillow` (or `pip install ...` on Windows)
   - **Cross-platform quick check**:
     ```bash
     python -c "import shutil, librosa, faster_whisper, PIL; print('Python deps OK | ffmpeg:', shutil.which('ffmpeg'), '| node:', shutil.which('node'))"
     ```
2. **Use Local Python/CLI for Media Files (Never `read_file`)**: Audio (`.wav`/`.mp3`) and video (`.mp4`) files are large binaries. **NEVER** use the agent's `read_file` tool to read them directly; always inspect/process them using local Python (`wave`, `librosa`, `faster-whisper`) or `ffprobe`/`ffmpeg` via `run_command`.
3. **Browser Subagent for Google Flow**: Google Flow (`https://flow.google.com/`) has no official API. Always delegate Flow UI operations to the `browser` subagent (`Model: "flash"`), reusing the same `conversationId` / tab across steps. If not signed in, pause and ask the user to sign in manually in the browser pane.
4. **Concept Art & Reference Lock (Mandatory)**: You **MUST** generate all character and scene 2K concept art images first (`0` credits in Step 3A) and obtain explicit user approval **before** generating any per-shot keyframes or videos. Whenever a prompt includes **main characters**, you **MUST** attach the corresponding character concept art (e.g., `ref_01_kids`) in Google Flow—never run pure text-to-image/video for main-character shots, to prevent face/outfit color drift.
5. **Strict Reference Attachment Verification (Mandatory)**: Before clicking Generate in Google Flow for any shot, the `browser` subagent **MUST** verify in the prompt input bar that **every** required reference image in `storyboard.json` (`refs`, e.g., all 2 or 3 original concept art thumbnails) is actually attached and visible. Never submit if any expected reference image is missing.
6. **First-Frame Keyframe First (Mandatory)**: After Step 3A, do **NOT** jump straight to video generation. First generate a `2K` **First-Frame Keyframe** (`首帧定稿图`, `0` credits in Step 3B) for every shot in Image mode, inspect them visually (contact sheet + individual files) to eliminate **4-eye artifacts, deformed hands, extra people, and outfit color drift** at `0` cost, and only animate approved keyframes into video in Step 4.
7. **Never rely on `uploads/` on Google domains**: Automated `setInputFiles` is blocked on Google protected domains. Generate all global concept art and per-shot first-frame keyframes **directly inside the Flow project** (`0` credits) and leave them in the project library so they can be attached directly in-page.
8. **Draft at `360p`, Upscale to `720p` for Free**: Generate draft clips at `360p` (`5` credits/clip with `Omni 1.2 Flash`), review and re-roll only flawed shots, then batch-upscale all approved clips via `720p 已高清重塑` (`0` credits).
9. **Reuse Clips for Repeated Lyrics (Save Credits)**: Songs often repeat choruses or phrases. During Step 2 (`storyboard.json`), detect repeated lyric sections and default to **reusing** the first generated clip via `"source_clip": "shot_XX"` (optionally `"mirror": true` for variety) instead of generating new frames/videos—saving 20%–40% of credits. If no suitable reusable shot exists or the user wants fresh visuals for that repeat, generate a new shot as usual.

---

## Step 1: Analyze Audio & Align Lyrics

1. Run [analyze_audio.py](./scripts/analyze_audio.py) on the user's audio file to extract duration, BPM, and word-level timestamps:
   ```bash
   python3 <skill_dir>/scripts/analyze_audio.py "<audio_path>" --output audio_analysis_raw.json
   ```
2. Ask the user to confirm/correct homophones in the transcribed lyrics (or use their original Suno lyrics as `initial_prompt` to re-align), plus confirm **art style** (e.g., Pixar 3D cartoon), **characters** (e.g., 3–4 yr Chinese boy & girl), and **aspect ratio** (`16:9` or `9:16`).

## Step 2: Create Storyboard (`storyboard.json`)

1. Split the song duration into **4.5–5.5s** shots (`shots` array in `storyboard.json`) so each shot matches the corresponding lyric action.
2. Mark any repeated chorus/lyric shots that can share an earlier shot's visuals with `"source_clip": "shot_XX"` (and optionally `"mirror": true`); shots with `"source_clip"` skip Step 3B, Step 4 generation, and Step 6 upscaling. (If no reusable shot fits or the user prefers new visuals, keep them as normal newly generated shots.)
3. Define 3–4 `concept_art` items (protagonists + 1–2 core backgrounds) and map `refs` on every newly generated shot.
4. Save `storyboard.json` in the workspace root and show the storyboard table (clearly marking new vs. reused shots and estimated credit cost).

## Step 3A: Generate Global 2K Concept Art in Google Flow (`0` Credits)

Instruct the `browser` subagent to:
1. Check and report the user's current remaining Google Flow credit balance, then create a new project on `https://flow.google.com/`.
2. Set Mode = **Image (`图片`)**, Aspect Ratio = `16:9` (or `9:16`), Count = `x1`, Model = `Nano Banana 3` (`2K`).
3. Generate the global `concept_art` images (protagonists + core backgrounds), **keep them in the Flow project library**, and download `2K 原始大小 (2K)` to `browser_sandbox/downloads/`.
4. Copy them to `<workspace>/concept_art/` and get user approval before proceeding.

## Step 3B: Generate Per-Shot First-Frame Keyframes (`首帧定稿图`, `0` Credits)

1. In the same Flow project, stay in **Image (`图片`)** mode (`Nano Banana 3` `2K`, `16:9`, `x1`) and generate one `2K` **first-frame keyframe** for every shot in `storyboard.json` (`shot_01`–`shot_N`), **leaving all generated keyframes in the Flow project library**.
2. **Mandatory Pre-Submit Check**: Any shot containing main characters **MUST** attach `ref_01_kids` plus its scene `refs`. Before clicking Generate, verify all expected 2 or 3 reference thumbnails are attached.
3. Download all `2K` keyframes to `<workspace>/first_frames/shot_01.jpg ...`, build a numbered contact sheet `first_frames_grid.jpg` using [assemble_mv.py](./scripts/assemble_mv.py) (`--images-dir first_frames --grid first_frames_grid.jpg`), and output a Markdown table in the conversation with clickable `file://` links to each keyframe.
4. **Visual Inspection Gate**: Let the user inspect `first_frames_grid.jpg` and individual frames. Re-roll any keyframe with 4 eyes, bad hands, wrong outfit colors, or extra people **at `0` credits in Image mode** until every shot's first frame passes visual inspection.

## Step 4: Animate Approved First Frames into `360p` Draft Clips

1. Send batches of **5 shots** to the `browser` subagent:
   - Mode: **`视频 -> 首尾帧` (Frames to Video)** — attach the approved `2K` first-frame keyframe from the Flow library as the **start frame** (keep prompt focused on motion/camera; if a shot triggers a false-positive safety filter, credits are refunded automatically—rephrase gently and retry).
   - Model: `Omni 1.2 Flash`, Aspect Ratio: `16:9`, Resolution: `360p`, Duration: `5 秒`, Count: `x1` (`5` credits/clip).
2. Copy downloaded `.mp4` files into `<workspace>/clips_360p/shot_01.mp4 ...`.
3. Assemble the draft MV **with top-left shot ID + live timestamp burn-in (`--draft-overlay`)** so screenshots immediately identify any problematic shot/second, plus the `contact_sheet` preview grid using [assemble_mv.py](./scripts/assemble_mv.py):
   ```bash
   python3 <skill_dir>/scripts/assemble_mv.py --storyboard storyboard.json --clips-dir clips_360p --output draft_360p.mp4 --grid storyboard_preview_grid.jpg --draft-overlay
   ```
4. Present `draft_360p.mp4`, `storyboard_preview_grid.jpg`, and **a Markdown table in the conversation listing every shot** (Shot ID, time range, lyric, and clickable `file://` link to each individual `clips_360p/shot_XX.mp4` file) so the user can easily click and inspect any shot directly.

## Step 5: Targeted Re-rolls (If Needed)

Only re-roll shots the user flags (back up old clips to `clips_360p_v1_backup/`). Common fixes:
- **Extra/hallucinated characters**: Replace 360° spinning/orbiting camera prompts with a **steady front-facing shot** and add explicit count constraints (`Strictly ONLY TWO toddlers in the entire scene, strictly NO third child and NO other people`).
- **Wrong vehicle/character facing direction** (e.g., train reversing): Unbind front-facing reference images or generate a dedicated rear-view `2K` concept art image (`0` credits) and bind that instead.

## Step 6: Free `720p` Upscale & Clean Master Assembly

1. Once all shots are approved, instruct the `browser` subagent (in batches of 7–8) to upscale the exact approved cards via **`720p 已高清重塑`** (`0` credits). For re-rolled shots, specify the exact **revised card title** so the old card is not upscaled by mistake.
2. Copy all `720p` clips to `<workspace>/clips_720p/` and run **WITHOUT `--draft-overlay`** so the final `720p` master is completely clean (no shot/timestamp burn-ins):
   ```bash
   python3 <skill_dir>/scripts/assemble_mv.py --storyboard storyboard.json --clips-dir clips_720p --output mv_720p.mp4 --grid ""
   ```
3. Verify output resolution (`1280x720`) and duration with `ffprobe`.

## Step 7: Remotion Karaoke Subtitles & `.srt` Export

1. Export a standard `.srt` file from the verified word-level timestamps.
2. Scaffold a lightweight Remotion project in `<workspace>/remotion/`:
   - Copy `mv_720p.mp4` to `remotion/public/mv_720p.mp4`.
   - Load a child-friendly cartoon font (e.g., download `ZCOOLKuaiLe-Regular.ttf` from `https://github.com/google/fonts/raw/main/ofl/zcoolkuaile/ZCOOLKuaiLe-Regular.ttf` into `remotion/public/fonts/`, with system fallback `"Yuanti SC", "Microsoft YaHei", sans-serif`).
   - Render intro/outro title cards and per-character karaoke highlighting (e.g., `元气蜜桃奶昔` palette: `#FFFDF7` unsung / `#FDE047` active / `#FEF08A` sung with `#FB7185` / `#F97316` stroke) using `spring()` animations.
   - Render final subtitled MP4 (`BypassSandbox: true` for headless Chromium):
     ```bash
     cd remotion && npx remotion render <CompositionId> ../mv_720p_subtitled.mp4 --codec=h264 --crf=18
     ```

## Step 8: Optional 2K Covers (`16:9` & `9:16`)

1. Generate clean text-free `2K` poster art in Flow (`Nano Banana 3`, `0` credits) with protagonist + key prop references attached and clean headroom reserved at the top.
2. Render crisp 3D puffy Chinese title lettering locally with Python `Pillow` (multi-layer stroke + gradient + drop shadow) to avoid AI text artifacts.
