# Reels Studio — AI Education Reels ka Multi-Agent System

Topic do → agents series plan karte hain → Roman Urdu script likhte hain → tum record karte ho → editing agents
viral-style reel banate hain → tum approve karte ho → YouTube Shorts + Instagram Reels pe post / schedule.

Sab kuch free stack pe: Gemini free API (Groq free fallback), faster-whisper (local), FFmpeg (local), Pillow.
Laptop: Windows 10, 8 GB RAM, bina GPU ke chalne ke liye design kiya gaya hai.

---

## 1. Install (ek dafa)

1. **Python 3.11 ya 3.12** install karo (python.org) — installer me **"Add python.exe to PATH"** tick karna.
2. **FFmpeg** (full build, libass ke sath):
   `winget install -e --id Gyan.FFmpeg` — phir terminal band karke dobara kholo. `ffmpeg -version` chal jaye to theek.
3. Project folder me **`setup.bat`** double-click karo. Ye venv banata hai, packages install karta hai, aur
   Whisper `small` model download karta hai (~480 MB, pehli dafa).
4. **`run.bat`** double-click → browser me `http://127.0.0.1:8765` khul jayega.

## 2. API keys (Settings button)

| Cheez | Kahan se | Zaroori? |
|---|---|---|
| Gemini API key | aistudio.google.com → Get API key | **Haan** (main brain) |
| Groq API key (`gsk_...`) | console.groq.com → API Keys | Optional fallback (free tier) |
| YouTube client_secret.json | Neeche step 4 | Sirf YouTube upload ke liye |
| Instagram user ID + token | Neeche step 5 | Sirf Instagram upload ke liye |

Settings me upar health chips dikhte hain: FFmpeg, Captions (libass), keys, YouTube connected. Sab green karo.

**Auto model switching:** app tumhari keys pe available saare models ki list banati hai (Gemini Flash → Flash-Lite →
baaki, phir Groq ke models). Koi model busy ho (429 / 503 / overloaded / timeout) to usko kuch der ke liye side pe
karke **foran agla model** use hota hai; band model (404) 24 ghante skip. Live status panel me dikhta hai kaunsa model
chal raha hai. Settings → **Test AI keys** se list aur busy models dekh sakte ho.

## 2b. Free tools / APIs jo integrate hain

| Tool | Kaam | Key? |
|---|---|---|
| **Groq Whisper large-v3** (free API) | Video se boli gayi script word-by-word timing ke sath (local Whisper se kahin zyada accurate, CPU pe load nahi) | Groq key (jo LLM ke liye hai wahi) |
| **Gemini** (free API) | Director, Designer, captions transliteration, cover frame | Gemini key |
| **Freesound API** (free, CC0 filter) | Professional soft sound effects (whoosh, tick, impact, ding). Key na ho to built-in soft sounds | freesound.org/apiv2/apply se free key (optional) |
| **Iconify API** (free) | Runtime pe icon: AI video ke words se icon ka naam deta hai, app 200k+ icons me se dhoondti hai (Phosphor, Tabler, Lucide...) | Nahi chahiye |
| **RNNoise** (local, ffmpeg `arnndn`) | AI voice denoise | Nahi |
| **Silero VAD** (local) | Asli speech regions, pauses trim | Nahi |
| **OpenCV** (local) | Face detection (layout) | Nahi |

Settings → **Test integrations** se sab ki health ek click me dikhti hai.

**Pipeline ab video ki awaaz se chalti hai:** pehle boli gayi script extract hoti hai (ASR) → Trim agent bekar hissa kaat'ta hai →
captions usi ke alfaaz se (har word 1:1 Roman Urdu) → Director us script se decide karta hai kab kaunsa visual →
Designer runtime pe diagram ka content banata hai (flow, cycle, compare, chart, plot, neural network, formula, definition,
timeline, stat) → render. Planner ki script sirf recording ke liye hai, edit us pe depend nahi karta.

## 3. Editing studio kya karta hai (har video pe automatic)

| Cheez | Kab aati hai | Sound |
|---|---|---|
| Hook card (words ek ek karke + yellow underline) | Pehle 2.5 sec | whoosh |
| **Runtime diagrams**: flow, cycle, compare, chart, plot (regression/clusters/boundary/overfit), neural network, formula, definition, timeline, stat | Jab video me wahi concept bola jaye | soft tick |
| Graphic icons (apni icon library: brain, robot, data, chart, network, idea, code...) | Jab koi cheez naam se li jaye, face ke side pe | pop |
| **Big word slam** (bara lafz + white flash + camera shake) | Jab tum sab se important term bolo, 2–4 dafa | impact |
| Bullets (points ek ek karke slide-in) | Jab tum list bata rahe ho | pop har point pe |
| Diagram (boxes ek ek karke pop + arrows grow) | Process / flow samjhate waqt | pop har box pe |
| Code card (typewriter effect) | Code idea pe | typing |
| Laptop screen recording (yellow frame) | Demo wale hisse me | whoosh |
| Zoom punches | Emphasis wale words pe | — |
| Roman Urdu captions (bolne wala word yellow + pop) | Poori video | — |
| Progress bar, handle, background music (awaaz pe duck) | Poori video | — |
| CTA card "Day N+1" (pulse) | Aakhri 2.5 sec | riser + ding |

**Sound effects (sab copyright-free / CC0):** priority = tumhari file (`assets/sfx/whoosh.mp3` ...) > Freesound CC0 (key ho to) >
**bundled Kenney Interface Sounds (CC0, `assets/sfx_builtin/`)**. Soft aur kam: har 0.35s me ek se zyada nahi. Credits: `assets/sfx_builtin/CREDITS.txt`.
**Background music (bohat halka, voice ke neeche khud dheema):** tumhare tracks (`assets/music/`) > Freesound CC0 background loop (key ho to) >
built-in soft ambient pad (app khud generate karti hai, drums nahi). Settings → Background music = off se band.
**Color grading + enhancement:** chehre ki roshni auto set (underexposed phone video bhi), cinematic look (S-curve + teal/orange), denoise + sharpen,
Lanczos upscale. Edit section me **before → after** image. Settings → Grade strength (0.5–1.5) se kam/zyada.
Behtar sound chahiye to `assets/sfx/` me same naam se file rakh do (`whoosh.mp3`, `pop.wav`, `impact.wav`,
`typing.wav`, `ding.wav`, `riser.wav`) aur `assets/music/` me apne tracks — wo built-in ki jagah use honge.

Edit Director agent tumhari awaaz ke transcript se decide karta hai ke kaunsi graphic kis second pe aaye.
**Layout Agent** video ke frames nikal ke tumhara face dhoondta hai aur decide karta hai:
captions kahan (aam tor pe chin ke neeche), graphics kis khali zone me (face kabhi cover nahi hota), icons face ke
side pe (apne banaye hue graphic icons, emoji nahi). Edit section me **layout preview** dikhta hai (laal = face, peela = captions, hara = graphics, neela = icons).
Zone chhota ho to diagram khud horizontal ban jata hai.

Aur effects: cinematic color grade (auto exposure + S-curve + teal/orange split toning), har jump cut pe framing
change (1.0x / 1.08x, face-centered, koi jitter nahi), graphics ke waqt background halka dim, vignette, film grain.
Settings → Editing me sab on/off.

**Captions auto-detect:** captions video ki awaaz se khud bante hain (Whisper + AI Roman Urdu me likhta hai jo tum ne actually bola).
Settings → Captions: `Caption source = script` karo to script ke alfaaz se milaye ga. `Pause for caption review = true` karo to
Roman Urdu step ke baad pipeline ruk jati hai, tum captions check karte ho, phir **Save & continue**. AI band ho tab bhi
yahi review aata hai. Ya poora text paste kar do (timing awaaz se khud milegi).

**Captions galat hon:** Edit section me har caption line ek box me hai — theek karo → **Save captions & re-render**
(sirf caption wale steps dobara chalte hain). Whisper default ab `small` hai (Urdu ke liye behtar).

**Render 5 chhote steps me:** base (grade + framing) → graphics → captions → audio → join. Har step ka % log me aata
hai; koi fail ho to sirf wahi dobara chalta hai.

## 4. Roz ka workflow

1. Left side: topic likho (e.g. `Machine Learning`), Days = `0` (agent 20–30 khud decide karega) → **Plan series**.
2. Day chuno → **Write script**. Har section ka text + visual idea, demo steps (agar laptop demo day hai) aur recording tips milenge.
   Mode pasand na aaye to **Switch to laptop demo / explain only** kar ke dobara script likhwao.
3. **Open teleprompter** → laptop pe text scroll hoga (Space = start/pause). Phone se 9:16 vertical record karo.
   Demo day ho to laptop screen alag record karo (OBS / Win+G Xbox Game Bar).
4. **Recording upload** → face-cam video (main) + optional screen recording → **Start editing**.
5. 12 steps chalte hain (log live dikhta hai). Fail ho to **Retry from failed step** — shuru se dobara nahi chalta.
   Kisi bhi step se dobara chalana ho (e.g. sirf captions): **Redo from step**.
6. **Review**: video, cover, YouTube title/description/tags, Instagram caption/hashtags — sab edit kar sakte ho.
7. **Approve**: platforms tick karo. Schedule khali = abhi post. Time diya to scheduled.
   - YouTube: `publishAt` se YouTube khud time pe publish karta hai (laptop band ho to bhi chalega).
   - Instagram: API scheduling nahi deti, isliye app khud us waqt post karti hai → **us waqt run.bat chalu hona chahiye**.
   - Fail ho to **Retry failed uploads** (jo platform ho chuka wo dobara upload nahi hota).

### Music aur SFX
- `assets/music/` me royalty-free tracks dalo (YouTube Audio Library / Pixabay Music). Har video random track lega,
  awaaz ke neeche automatically duck ho jata hai.
- `assets/sfx/` me ek chhota whoosh (0.3–0.6s). Har card ke aane pe bajega.

### Recording tips jo editing ko best banati hain
- Vertical 1080×1920, 30fps, face upar wale 40% hisse me na ho (cards top pe aate hain) — chest-up framing, camera eye level.
- Shuru me 1 second chup raho, phir bolo. Galti ho to ruk kar sentence dobara bolo — lambi pauses agent kaat deta hai.
- Shor wali jagah pe bhi chal jayega, lekin lav/earphone mic ka farq bohat bara hai.

## 5. YouTube setup

1. console.cloud.google.com → New project → **APIs & Services → Library → YouTube Data API v3 → Enable**.
2. **OAuth consent screen**: External, app name kuch bhi, apni email **Test users** me add karo.
3. **Credentials → Create credentials → OAuth client ID → Desktop app** → JSON download.
4. File ko `data/client_secret.json` pe rakho (ya Settings me path do).
5. Settings → **Connect YouTube** → browser me login → allow.

> Important: Google naye, un-audited API projects se upload hone wali videos ko **private** lock kar deta hai.
> Public posting ke liye YouTube API Services ka **audit form** (free) bharna parta hai. Tab tak videos private
> aayengi — Studio me ja ke manually Public kar sakte ho.

## 6. Instagram setup (Graph API, free)

1. Instagram account ko **Professional (Creator ya Business)** banao aur ek **Facebook Page** se link karo.
2. developers.facebook.com → **Create app** (Business type) → **Instagram** product add karo (API setup with Facebook login).
3. **Graph API Explorer** me apna app select karo, permissions: `instagram_basic`, `instagram_content_publish`,
   `pages_show_list`, `pages_read_engagement`, `business_management` → **Generate Access Token**.
4. Token ko **long-lived (60 din)** banao: Access Token Debugger → "Extend Access Token".
5. Instagram user ID: Explorer me `me/accounts?fields=instagram_business_account` chalao → `instagram_business_account.id`.
6. Settings me ID + token dalo → **Check Instagram** → `@username` aana chahiye.

App "Development mode" me rehne do — tum app admin ho isliye apne account pe post ho jata hai. Token har ~60 din baad renew karna hoga.
Video local file se direct upload hoti hai (resumable upload), koi hosting nahi chahiye.

## 7. Folder structure

```
reels-studio/
  setup.bat / run.bat
  studio/
    server.py          FastAPI + UI routes
    pipeline.py        Supervisor: 12-step edit job, checkpoints, retry, publish, scheduler
    llm.py             Gemini -> Grok router, retries, JSON parsing
    agents/
      planner.py       Curriculum Planner (topic -> 20-30 days, explain/demo mode)
      scriptwriter.py  Roman Urdu script + teleprompter + demo steps
      director.py      Edit Director (kab kaunsa visual/zoom)
      writers.py       Romanizer (captions) + Copywriter (titles, captions, hashtags)
    media/
      speech.py        noise reduction, Whisper, jump-cuts
      grade.py         random frames -> color grade, cover frame
      anim.py          motion graphics (animated cards, diagrams, code, big word)
      sounds.py        built-in SFX + music
      visuals.py       drawing helpers, thumbnail (Pillow)
      captions.py      word-by-word highlighted Roman Urdu captions (ASS)
      render.py        single-pass FFmpeg composition
    publish/           youtube.py, instagram.py
    web/               dashboard (HTML/CSS/JS)
  assets/music, assets/sfx
  data/                settings, database, har day ka folder (gitignored)
```

## 7b. Tests
`run_tests.bat` — 9 tests (trim, captions, designer validation, zoom, saari graphic types render). Internet ki zaroorat nahi. Logs: `data/studio.log`.

## 8. Low-end laptop (Intel HD 520) optimizations

- **Intel Quick Sync (GPU encode):** `Video encoder = auto` pe app khud test karti hai ke h264_qsv chalta hai ya nahi.
  Chal gaya to encoding GPU pe, warna CPU (libx264) pe khud fallback. Settings ke health chips me "Intel GPU encoder" dikhega.
- **GPU decode:** phone ki 4K/HEVC video Intel GPU decode karta hai; fail ho to CPU pe khud dobara.
- **Pehle hi 1080x1920:** cut step me video 9:16 pe aa jati hai, baad ke saare steps halki file pe chalte hain.
- **Whisper `base` + beam 1:** romanizer tumhari script se words theek kar deta hai, is liye whisper sirf timing ke liye hai.
- Whisper aur AI agents GPU use nahi kar sakte (Intel GPU pe CUDA nahi hota), wo CPU pe hi chalenge.
- Phone pe **1080p 30fps** record karo, 4K/60fps nahi. Render ke waqt Chrome/heavy apps band rakho.

## 9. Masle aur hal

| Masla | Hal |
|---|---|
| `Captions (libass): missing` | Gyan full build FFmpeg install karo, ya Settings me ffmpeg.exe ka full path do |
| Whisper slow | Model `tiny` try karo (timing theek rehti hai, text romanizer theek karta hai) |
| Render slow | Render speed `ultrafast` ya `veryfast`; 60s reel ~3–6 min normal hai is laptop pe |
| `429 / RESOURCE_EXHAUSTED` | Gemini free limit; system khud wait + retry karta hai, phir Groq try karta hai |
| Series/script pe kuch hota nazar nahi aata | Neeche wala status panel dekho (live batata hai kaunsa agent, kaunsa model, kitne second). Koi request 150s se zyada atke to khud cancel + retry hoti hai. Yahi lines run.bat ki black window me bhi aati hain |
| `404 model not found` / model busy | Kuch karne ki zaroorat nahi, app khud agla model use karti hai |
| Face ke upar graphics | Layout preview dekho; face detect na ho to roshni behtar karo, camera ki taraf dekho |
| `cv2 has no attribute CascadeClassifier` | `setup.bat` dobara chalao (OpenCV 4.x install hoga). Tab tak bhi edit nahi rukta, AI vision fallback chalta hai |
| `client has been closed` / sab AI fail | Is version me fix hai. Phir bhi AI fail ho to pipeline rukti nahi: director script se plan banata hai, captions review pe ruk jate hain, titles simple ban jate hain |
| Captions English me aa rahe hain | Ab ASR ko Urdu prompt milta hai (English prompt Whisper ko English likhne pe majboor karta tha) aur AI ke English translation ko dictionary + strict retry se Roman Urdu me badla jata hai. Review me line-by-line edit bhi hota hai |
| Icons ek dosre/graphic pe overlap | Collision manager har icon ke liye khali jagah dhoondta hai, nahi mile to icon hata deta hai |
| Video aadhi kat gayi | Ab pauses audio ki loudness se katte hain, Whisper pe depend nahi. 65% se zyada katna ho to cut skip hota hai |
| Video dhundli | Phone se original file bhejo (WhatsApp wali compress hoti hai), 1080p 30fps record karo |
| Series me din kam bane | Ab planner pehle outline banata hai, count check karta hai, kam ho to dobara — exact din bante hain |
| Captions me galat words | Review se pehle `data/days/<id>/words.json` edit karo → **Redo from step: captions** |
| Visual galat time pe | `data/days/<id>/plan.json` edit karo → **Redo from step: visuals** |
| App band hui editing ke beech | Status "Edit failed" ho jata hai → **Retry from failed step** |

## 10. GitHub pe push

`.gitignore` already `data/`, `.venv/`, keys aur tokens ko bahar rakhta hai.
```
git init && git add . && git commit -m "Reels Studio v1"
git remote add origin https://github.com/burhan-arshad/reels-studio.git
git push -u origin main
```
