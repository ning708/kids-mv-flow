# kids-mv-flow

An Antigravity Agent Skill for turning Suno children's songs (`.wav` / `.mp3`) into 720p animated kids' MVs with character consistency, synced karaoke subtitles, and optional 2K covers using local Python/FFmpeg/Remotion + Google Flow (`flow.google.com`) via the browser subagent.

## Installation

Clone this repository directly into your global Antigravity skills directory so all agents on your machine can discover it automatically:

### macOS / Linux
```bash
git clone https://github.com/ning708/kids-mv-flow.git ~/.gemini/config/skills/kids-mv-flow
```

### Windows (PowerShell)
```powershell
git clone https://github.com/ning708/kids-mv-flow.git "$env:USERPROFILE\.gemini\config\skills\kids-mv-flow"
```

### Project-Only Installation
Place it under your project's `.agents/skills/kids-mv-flow/` directory instead.

## Contents
- `SKILL.md`: Step-by-step workflow instructions & dependency check commands
- `scripts/analyze_audio.py`: Audio duration, BPM, and `faster-whisper` word-level timestamp extractor
- `scripts/assemble_mv.py`: FFmpeg MV assembler and numbered storyboard contact-sheet generator
