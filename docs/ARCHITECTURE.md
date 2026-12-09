# Reels Studio — Research & Architecture

## 1. Research: open-source repos jin se ideas liye

| Repo | Kya karta hai | Humne kya liya |
|---|---|---|
| kurbaitaev/ghost-editor | Talking-head phone recording -> 9:16 reel: pause trimming, word-timed captions jo face cover nahi karte, motion scenes, SFX | "LLM decide kare, scripts deterministic execute karein" principle; captions face se door; SFX on visual beats |
| Meir770ar/broll-skill | Talking-head + Gemini se B-roll analysis, word-level captions, voice enhancement (noise reduction + loudness) | Gemini free tier as planner; voice chain = denoise -> compress -> loudnorm |
| yubraaj11/ffmpeg-mcp (ffmpeg-mcp-studio) | JSON timeline -> render; karaoke captions, punch-in zooms, ducked music; faster-whisper | JSON edit plan -> single FFmpeg render; music ducking; faster-whisper `base/small` on CPU |
| Viprasol-Tech/claude-video-editing-skills (halo-cut) | Tight jump cuts, word-by-word captions, zoom punches; plan.json -> render -> contact sheet | plan.json ko editable artifact rakhna + "redo from step" |
| theghostrat/ai-video-editor (Auto-Cut AI) | faster-whisper transcript -> LLM editing script -> MoviePy render | Transcript -> LLM -> structured edit decisions flow |

Farq jo humne kiya: stock B-roll (Pexels keys nahi milti) ki jagah **programmatic educational visuals**
(keyword cards, flow diagrams, code cards, bullet cards) + creator ki **laptop screen recording** —
education content ke liye ye zyada kaam ke hain aur bilkul free hain. MoviePy ki jagah **single-pass FFmpeg**
kyun ke 8 GB RAM / no-GPU laptop pe MoviePy bohat slow aur memory-heavy hai.

## 2. Agents

```
            ┌──────────────── Supervisor (pipeline.py) ────────────────┐
 Topic ──▶ Curriculum Planner ──▶ Script Writer ──▶ [Tum record karte ho]
                                                     │
          ┌──────────────────────────────────────────┘
          ▼
  Audio Agent ─▶ Transcriber ─▶ Jump-cut Agent ─▶ Romanizer ─▶ Color Agent
  (denoise)      (whisper)      (pauses cut)      (Roman Urdu)  (random frames)
          ▼
  Edit Director ─▶ Visuals Agent ─▶ Caption Agent ─▶ Renderer ─▶ Cover Agent ─▶ Copywriter
  (LLM plan.json)  (Pillow cards)   (ASS karaoke)    (FFmpeg)     (vision pick)   (titles/captions)
          ▼
     [Tum review + approve]  ─▶  Publisher (YouTube / Instagram)  ◀─ Scheduler (30s loop)
```

| Agent | LLM? | Input -> Output |
|---|---|---|
| Curriculum Planner | Gemini (main) | topic, days -> days[] {title, goal, key points, example, mode explain/demo, visual ideas} |
| Script Writer | Gemini (main) | day plan -> sections {say, visual}, teleprompter, demo steps, tips |
| Audio Agent | no | FFmpeg highpass/lowpass + afftdn + compressor + loudnorm |
| Transcriber | local | faster-whisper int8 CPU, word timestamps, VAD |
| Jump-cut Agent | no | word gaps > max_pause hata ke naya timeline; word times remap |
| Romanizer | Gemini lite | Urdu-script transcript + reference script -> Roman Urdu lines; word timing redistribute |
| Color Agent | no | 8 random frames -> brightness/contrast/saturation/cast -> eq + colorbalance + look |
| Edit Director | Gemini (main) | transcript chunks + script visuals -> overlays + zooms (sanitized: clamp, no overlap) |
| Visuals Agent | no | overlays -> transparent PNG cards |
| Caption Agent | no | 3-word chunks, current word yellow + pop |
| Renderer | no | 1 FFmpeg pass: crop 9:16 -> grade -> zoompan -> animated cards / screen -> progress bar -> handle -> captions; audio: voice + ducked music + whoosh |
| Cover Agent | Gemini vision (lite) | best frames -> best cover -> thumbnail with text |
| Copywriter | Gemini lite | YouTube title/desc/tags, IG caption/hashtags, comment prompt |
| Publisher | no | YouTube resumable upload + publishAt; IG resumable upload -> poll -> publish |

## 3. Reliability
- Har step ka checkpoint `edit_state.done` me; fail -> usi step se retry; "redo from step" se manual edits ke baad re-run.
- LLM: per provider `max_retries`, 429 pe lamba wait, phir fallback provider.
- `plan.json`, `words.json`, `captions.ass` human-editable intermediate files.
- Ek waqt me ek heavy job (queue worker) — 8 GB RAM ke liye.
- App restart pe adhoore jobs "Edit failed" -> retry.
- Publishing per-platform status; jo done ho chuka wo retry me skip.

## 4. Future features (v2 ideas)
- Face tracking crop (MediaPipe) taake landscape recordings bhi perfect center hon.
- Manim / matplotlib se animated diagrams.
- Best-take selection (ek sentence 2 dafa bola ho to behtar wala rakhna).
- Analytics agent: views/retention dekh ke agle scripts ka hook style badalna.
- Auto token refresh for Instagram, TikTok publisher.
