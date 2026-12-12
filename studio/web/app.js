const $ = (s, el = document) => el.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
let current = { series: null, day: null }, pollTimer = null;

async function api(path, opts = {}) {
  const o = { headers: {}, ...opts };
  if (o.json !== undefined) { o.body = JSON.stringify(o.json); o.headers["Content-Type"] = "application/json"; delete o.json; }
  const r = await fetch(path, o);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.detail || r.statusText);
  return data;
}
// LLM jobs background me chalte hain; ye unka live status dikhata hai
async function runJob(path, label) {
  const box = $("#activity");
  let job = await api(path, { method: "POST" });
  box.hidden = false;
  try {
    while (job.status === "running") {
      box.innerHTML = `<b>${esc(label)}</b> <span class="muted">${job.elapsed || 0}s</span>` +
        `<pre>${esc((job.activity || []).slice(-5).join("\n"))}</pre>`;
      await new Promise((r) => setTimeout(r, 1500));
      job = await api(`/api/jobs/${job.id}`);
    }
  } finally { box.hidden = true; }
  if (job.status === "failed") throw new Error(job.error);
  return job.result;
}
function toast(msg, bad = false) {
  const t = $("#toast"); t.textContent = msg; t.className = "toast" + (bad ? " bad" : ""); t.hidden = false;
  clearTimeout(t._h); t._h = setTimeout(() => (t.hidden = true), bad ? 7000 : 3500);
}
async function busy(btn, fn) {
  const old = btn.textContent; btn.disabled = true; btn.textContent = "Working…";
  try { await fn(); } catch (e) { toast(e.message, true); } finally { btn.disabled = false; btn.textContent = old; }
}

const STATUS = {
  planned: ["Planned", ""], scripted: ["Script ready", ""], recorded: ["Recorded", ""], queued: ["Queued", "run"],
  editing: ["Editing", "run"], edit_failed: ["Edit failed", "bad"], captions_review: ["Captions check", "bad"], review: ["Review", "run"], approved: ["Approved", "run"],
  scheduled: ["Scheduled", "run"], published: ["Published", "ok"], publish_failed: ["Publish failed", "bad"],
};
const chip = (st) => { const [l, c] = STATUS[st] || [st, ""]; return `<span class="chip ${c}">${l}</span>`; };

// ---------- series ----------
async function loadSeriesList() {
  const list = await api("/api/series");
  $("#seriesList").innerHTML = list.map((s) => `<button data-id="${s.id}" aria-current="${current.series?.id === s.id}">
      ${esc(s.title)}<small>${s.counts.pub || 0}/${s.counts.n} published</small></button>`).join("");
}
$("#seriesList").onclick = (e) => { const b = e.target.closest("button"); if (b) openSeries(+b.dataset.id); };

$("#newSeries").onsubmit = (e) => {
  e.preventDefault();
  const f = new FormData(e.target), btn = $("button", e.target);
  busy(btn, async () => {
    const data = Object.fromEntries(f);
    const box = $("#activity"); box.hidden = false; box.innerHTML = "<b>Planner agent shuru…</b>";
    let job = await api("/api/series", { method: "POST", json: data });
    try {
      while (job.status === "running") {
        box.innerHTML = `<b>Planner agent: “${esc(data.topic)}” series bana raha hai</b> <span class="muted">${job.elapsed || 0}s</span>` +
          `<pre>${esc((job.activity || []).slice(-5).join("\n"))}</pre>`;
        await new Promise((r) => setTimeout(r, 1500));
        job = await api(`/api/jobs/${job.id}`);
      }
    } finally { box.hidden = true; }
    if (job.status === "failed") throw new Error(job.error);
    e.target.reset(); await loadSeriesList(); openSeries(job.result.series_id);
  });
};

async function openSeries(id, keepDay = false) {
  current.series = await api(`/api/series/${id}`);
  $("#empty").hidden = true; $("#seriesView").hidden = false;
  $("#seriesTitle").textContent = current.series.title;
  renderDays(); loadSeriesList();
  if (!keepDay) openDay(current.series.days[0]?.id);
}
function renderDays() {
  $("#dayList").innerHTML = current.series.days.map((d) => `<li><button data-id="${d.id}" aria-current="${current.day?.id === d.id}">
     <span class="n">${d.day_no}</span><span><span class="t">${esc(d.title)}</span>
     <span class="meta">${chip(d.status)}${d.mode === "explain+demo" ? '<span class="chip demo">Laptop demo</span>' : ""}</span></span></button></li>`).join("");
}
$("#dayList").onclick = (e) => { const b = e.target.closest("button"); if (b) openDay(+b.dataset.id); };
$("#deleteSeries").onclick = async () => {
  if (!confirm("Poori series aur us ki videos delete ho jayen gi. Pakka?")) return;
  await api(`/api/series/${current.series.id}`, { method: "DELETE" });
  current = { series: null, day: null }; $("#seriesView").hidden = true; $("#empty").hidden = false; loadSeriesList();
};

// ---------- day ----------
const STAGES = [["Plan", ["planned"]], ["Script", ["scripted"]], ["Record", ["recorded"]],
  ["Edit", ["queued", "editing", "edit_failed", "captions_review"]], ["Review", ["review"]], ["Publish", ["approved", "scheduled", "published", "publish_failed"]]];

async function openDay(id) {
  if (!id) return;
  clearTimeout(pollTimer);
  current.day = await api(`/api/days/${id}`);
  renderDays(); renderDay();
  if (["queued", "editing", "approved"].includes(current.day.status) ||
      Object.values(current.day.publish?.platforms || {}).some((p) => p.status === "pending" && current.day.status !== "scheduled"))
    pollTimer = setTimeout(() => refreshDay(), 3000);
}
async function refreshDay() {
  const prev = current.day.status;
  await openDay(current.day.id);
  if (prev !== current.day.status) { const s = await api(`/api/series/${current.series.id}`); current.series = s; renderDays(); }
}

function renderDay() {
  const d = current.day, p = d.plan || {}, sc = d.script, st = d.edit_state || {};
  const stageIdx = STAGES.findIndex(([, sts]) => sts.includes(d.status));
  const track = STAGES.map(([n], i) => `<li class="${i < stageIdx ? "done" : i === stageIdx ? "now" : ""}">${n}</li>`).join("");

  let html = `<h3>Day ${d.day_no}: ${esc(d.title)}</h3><p class="goal">${esc(p.title_roman || "")} · ${esc(p.goal || "")}</p>
    <ol class="track">${track}</ol>
    <div class="block"><h4>Plan</h4>
      <p><b>Mode:</b> ${d.mode === "explain+demo" ? "Explain + laptop demo" : "Sirf explain"}${p.demo ? ` — ${esc(p.demo)}` : ""}</p>
      <p><b>Example:</b> ${esc(p.real_life_example || "")}</p>
      <ul class="tips">${(p.key_points || []).map((k) => `<li>${esc(k)}</li>`).join("")}</ul>
      <div class="actions" style="margin-top:10px">
        <button class="ghost" id="toggleMode">Switch to ${d.mode === "explain+demo" ? "explain only" : "laptop demo"}</button>
        <button class="primary" id="genScript">${sc ? "Rewrite script" : "Write script"}</button></div></div>`;

  if (sc) {
    html += `<div class="block"><h4>Script (Roman Urdu)</h4>
      ${(sc.sections || []).map((s) => `<div class="sect"><b>${esc(s.part)}</b><p>${esc(s.say)}</p>
        ${s.visual && s.visual.type !== "none" ? `<div class="vis">Visual: ${esc(s.visual.type)} — ${esc(s.visual.title || "")}</div>` : ""}</div>`).join("")}
      <label>Teleprompter text (edit kar sakte ho)<textarea id="tele">${esc(sc.teleprompter)}</textarea></label>
      ${(sc.demo_steps || []).length ? `<p><b>Laptop demo steps</b></p><ul class="tips">${sc.demo_steps.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
      <p><b>Recording tips</b></p><ul class="tips">${(sc.recording_tips || []).map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
      <div class="actions" style="margin-top:10px"><button class="ghost" id="saveTele">Save text</button>
        <button class="ghost" id="copyTele">Copy</button><button class="primary" id="openPrompter">Open teleprompter</button></div></div>`;
  }

  html += `<div class="block"><h4>Recording upload</h4>
    <div class="actions">
      <label>Face-cam video (main)<input type="file" id="fMain" accept="video/*"></label>
      ${d.mode === "explain+demo" ? `<label>Laptop screen recording (optional)<input type="file" id="fScreen" accept="video/*"></label>` : ""}
    </div>
    <p class="goal">${d.raw_main ? "✔ Main video uploaded" : "Abhi koi video upload nahi hui"}${d.raw_screen ? " · ✔ Screen recording uploaded" : ""}</p>
    ${d.raw_main ? `<div class="actions"><button class="primary" id="startEdit">${st.done?.length ? "Re-edit from start" : "Start editing"}</button>
      ${d.status === "edit_failed" ? `<button class="primary" id="retryEdit">Retry from failed step</button>` : ""}
      ${st.done?.length ? `<label>Redo from step <select id="fromStep">${d.steps.map((s) => `<option value="${s}">${esc(d.step_labels?.[s] || s)}</option>`).join("")}</select></label>
        <button class="ghost" id="redoFrom">Redo</button>` : ""}</div>` : ""}
    ${st.done ? `<div class="steps">${d.steps.map((s) => `<span class="${st.done.includes(s) ? "done" : st.step === s ? (d.status === "edit_failed" ? "fail" : "now") : ""}">${esc(d.step_labels?.[s] || s)}</span>`).join("")}</div>` : ""}
    ${d.error ? `<p class="err">${esc(d.error)}</p>` : ""}
    ${d.log?.length ? `<pre class="log">${esc(d.log.join("\n"))}</pre>` : ""}</div>`;

  if (d.spoken || d.trim) {
    const t = d.trim, kinds = {};
    (d.plan_out?.overlays || []).forEach((o) => (kinds[o.type] = (kinds[o.type] || 0) + 1));
    html += `<div class="block"><h4>Video se extract hui script + edit decisions</h4>
      ${t ? `<p class="muted">Trim agent: ${t.original}s → <b>${t.kept}s</b> (${t.removed}s kata, ${t.pieces} pieces, ${esc(t.method)})${t.retakes_cut?.length ? `, ${t.retakes_cut.length} retake/false-start hata`: ""}</p>
        ${(t.retakes_cut || []).map((r) => `<p class="muted">✂ ${r.start.toFixed(1)}–${r.end.toFixed(1)}s: ${esc(r.reason)}</p>`).join("")}` : ""}
      ${d.spoken ? `<p class="muted">Jo bola gaya (captions yahi hain):</p><p style="white-space:pre-wrap">${esc(d.spoken)}</p>` : ""}
      ${Object.keys(kinds).length ? `<p class="muted">Graphics (is script se runtime pe bane): ${Object.entries(kinds).map(([k, n]) => `${esc(k)}×${n}`).join(", ")}</p>` : ""}</div>`;
  }

  if (d.has_grade) {
    html += `<div class="block"><h4>Color grading &amp; enhancement (before → after)</h4>
      <img alt="Before and after color grade" style="max-width:560px;width:100%;border-radius:12px" src="/media/${d.id}/grade_compare.jpg?v=${encodeURIComponent(d.updated || "")}">
      <p class="muted">Chehre ki roshni auto set hoti hai, phir look + denoise + sharpen. Settings → Editing me Color look aur Grade strength badal ke “Redo from: Color grading” karo.</p></div>`;
  }

  if (d.has_layout || d.has_captions) {
    const bust0 = encodeURIComponent(d.updated || "");
    html += `<div class="block"><h4>Layout &amp; captions</h4><div class="layout">
      ${d.has_layout ? `<div><img alt="Layout preview" src="/media/${d.id}/layout_preview.jpg?v=${bust0}">
        <p class="muted legend"><span style="background:#FF5050"></span>Face (safe)<br><span style="background:#FFD23F"></span>Captions<br>
        <span style="background:#1FC8AA"></span>Graphics zone<br><span style="background:#5A96FF"></span>Icons</p></div>` : "<div></div>"}
      <div>${d.has_captions ? `${d.status === "captions_review" ? `<p class="err">⏸ Captions check karo. Theek ho jayen to “Save &amp; continue” dabao.</p>` : ""}
        <p class="muted">Captions video ki awaaz se auto-detect hue hain. Galat words line-by-line theek karo, ya neeche poora text paste karo.</p>
        <div class="caplist" id="caplist"><p class="muted">Loading…</p></div>
        <div class="actions" style="margin-top:10px"><button class="primary" id="saveCaps">${d.status === "captions_review" ? "Save &amp; continue editing" : "Save captions &amp; re-render"}</button></div>
        <details style="margin-top:14px"><summary>Poora caption text paste karo (manual)</summary>
          <label>Text (timing awaaz se khud milegi)<textarea id="fullCap" placeholder="Poora Roman Urdu text yahan paste karo..."></textarea></label>
          <div class="actions"><button class="ghost" id="useFullCap">Use this text</button></div></details>` : ""}</div>
    </div></div>`;
  }

  if (d.has_final) {
    const m = d.meta || {}, yt = m.youtube || {}, ig = m.instagram || {};
    const pub = d.publish || {}, plats = pub.platforms || {};
    const bust = encodeURIComponent(d.updated || "");
    html += `<div class="block"><h4>Review</h4><div class="review">
      <div><video controls src="/media/${d.id}/final.mp4?v=${bust}"></video>
        ${d.has_thumb ? `<p class="goal">Cover</p><img alt="Cover" src="/media/${d.id}/thumbnail.jpg?v=${bust}">` : ""}</div>
      <div>
        <label>YouTube title<input type="text" id="ytTitle" value="${esc(yt.title)}"></label>
        <label>YouTube description<textarea id="ytDesc">${esc(yt.description)}</textarea></label>
        <label>YouTube tags (comma)<input type="text" id="ytTags" value="${esc((yt.tags || []).join(", "))}"></label>
        <label>Instagram caption<textarea id="igCap">${esc(ig.caption)}</textarea></label>
        <label>Hashtags (space)<input type="text" id="igTags" value="${esc((ig.hashtags || []).join(" "))}"></label>
        ${m.first_comment ? `<p class="goal">Pin comment idea: ${esc(m.first_comment)}</p>` : ""}
        <div class="actions"><button class="ghost" id="saveMeta">Save text</button></div>
        <h4 style="margin-top:18px">Approve &amp; publish</h4>
        <div class="pubrow"><label><input type="checkbox" id="pYT" ${!pub.platforms || plats.youtube ? "checked" : ""}> YouTube Shorts</label>
          ${plats.youtube ? chip(plats.youtube.status === "done" ? "published" : plats.youtube.status === "failed" ? "publish_failed" : "scheduled") : ""}
          ${plats.youtube?.url ? `<a href="${esc(plats.youtube.url)}" target="_blank" rel="noopener">open</a>` : ""}</div>
        <div class="pubrow"><label><input type="checkbox" id="pIG" ${!pub.platforms || plats.instagram ? "checked" : ""}> Instagram Reels</label>
          ${plats.instagram ? chip(plats.instagram.status === "done" ? "published" : plats.instagram.status === "failed" ? "publish_failed" : "scheduled") : ""}</div>
        ${Object.entries(plats).filter(([, v]) => v.error).map(([k, v]) => `<p class="err">${k}: ${esc(v.error)}</p>`).join("")}
        <label>Schedule (khali = abhi post)<input type="datetime-local" id="when"></label>
        <div class="actions" style="margin-top:10px"><button class="primary" id="approve">Approve</button>
          ${d.status === "publish_failed" ? `<button class="primary" id="retryPub">Retry failed uploads</button>` : ""}
          ${d.scheduled_at ? `<span class="goal">Scheduled: ${new Date(d.scheduled_at).toLocaleString()}</span>` : ""}</div>
      </div></div></div>`;
  }
  $("#dayPane").innerHTML = html;
  bindDay();
}

function bindDay() {
  const d = current.day, on = (id, fn) => { const el = $("#" + id); if (el) el.onclick = () => busy(el, fn); };
  on("genScript", async () => { await runJob(`/api/days/${d.id}/script`, `Script agent: Day ${d.day_no} likh raha hai`); toast("Script ready"); refreshDay(); });
  on("toggleMode", async () => { await api(`/api/days/${d.id}/plan`, { method: "PUT", json: { mode: d.mode === "explain+demo" ? "explain" : "explain+demo" } }); refreshDay(); });
  on("saveTele", async () => { await api(`/api/days/${d.id}/script`, { method: "PUT", json: { teleprompter: $("#tele").value } }); toast("Saved"); });
  on("copyTele", async () => { await navigator.clipboard.writeText($("#tele").value); toast("Copied"); });
  const op = $("#openPrompter"); if (op) op.onclick = () => openPrompter($("#tele").value);
  const up = async (input, kind) => {
    const file = input.files[0]; if (!file) return;
    const fd = new FormData(); fd.append("kind", kind); fd.append("file", file);
    toast(`Uploading ${file.name}…`);
    try { await api(`/api/days/${d.id}/upload`, { method: "POST", body: fd }); toast("Upload ho gaya"); refreshDay(); } catch (e) { toast(e.message, true); }
  };
  if ($("#fMain")) $("#fMain").onchange = (e) => up(e.target, "main");
  if ($("#fScreen")) $("#fScreen").onchange = (e) => up(e.target, "screen");
  on("startEdit", async () => { await api(`/api/days/${d.id}/edit`, { method: "POST", json: { from_step: "all" } }); toast("Editing agents kaam pe lag gaye"); refreshDay(); });
  on("retryEdit", async () => { await api(`/api/days/${d.id}/edit`, { method: "POST", json: {} }); refreshDay(); });
  on("redoFrom", async () => { await api(`/api/days/${d.id}/edit`, { method: "POST", json: { from_step: $("#fromStep").value } }); refreshDay(); });
  const metaJson = () => ({ ...(d.meta || {}),
    youtube: { title: $("#ytTitle").value, description: $("#ytDesc").value, tags: $("#ytTags").value.split(",").map((x) => x.trim()).filter(Boolean) },
    instagram: { caption: $("#igCap").value, hashtags: $("#igTags").value.split(/\s+/).filter(Boolean) } });
  on("saveMeta", async () => { await api(`/api/days/${d.id}/meta`, { method: "PUT", json: metaJson() }); toast("Saved"); });
  on("approve", async () => {
    const platforms = [$("#pYT").checked && "youtube", $("#pIG").checked && "instagram"].filter(Boolean);
    const w = $("#when").value;
    await api(`/api/days/${d.id}/meta`, { method: "PUT", json: metaJson() });
    await api(`/api/days/${d.id}/approve`, { method: "POST", json: { platforms, when: w ? new Date(w).toISOString() : null } });
    toast(w ? "Scheduled" : "Publishing shuru"); refreshDay();
  });
  if ($("#caplist")) api(`/api/days/${d.id}/captions`).then((caps) => {
    $("#caplist").innerHTML = caps.map((c, i) => `<div class="caprow"><small>${c.start.toFixed(1)}s</small>
      <input data-i="${i}" value="${esc(c.text)}" aria-label="Caption at ${c.start.toFixed(1)} seconds"></div>`).join("");
  });
  on("saveCaps", async () => {
    const texts = [...document.querySelectorAll("#caplist input")].map((x) => x.value);
    await api(`/api/days/${d.id}/captions`, { method: "PUT", json: { texts } });
    const cont = d.status === "captions_review";
    await api(`/api/days/${d.id}/edit`, { method: "POST", json: cont ? {} : { from_step: "captions" } });
    toast(cont ? "Captions save, editing continue" : "Captions save, re-render shuru"); refreshDay();
  });
  on("useFullCap", async () => {
    const text = $("#fullCap").value.trim(); if (!text) throw new Error("Pehle text paste karo");
    await api(`/api/days/${d.id}/captions/fulltext`, { method: "PUT", json: { text } });
    const cont = d.status === "captions_review";
    await api(`/api/days/${d.id}/edit`, { method: "POST", json: cont ? {} : { from_step: "captions" } });
    toast("Text lag gaya"); refreshDay();
  });
  on("retryPub", async () => { await api(`/api/days/${d.id}/publish-retry`, { method: "POST" }); refreshDay(); });
}

// ---------- teleprompter ----------
let pRun = false, pRAF = null;
function openPrompter(text) {
  $("#pText").textContent = text; $("#pText").scrollTop = 0; $("#prompter").hidden = false; pRun = false; $("#pPlay").textContent = "Start";
}
$("#pPlay").onclick = () => { pRun = !pRun; $("#pPlay").textContent = pRun ? "Pause" : "Start"; if (pRun) tick(); };
$("#pClose").onclick = () => { pRun = false; cancelAnimationFrame(pRAF); $("#pPlay").textContent = "Start"; $("#prompter").hidden = true; };
$("#pSize").oninput = (e) => ($("#pText").style.fontSize = e.target.value + "px");
function tick() { if (!pRun) return; $("#pText").scrollTop += +$("#pSpeed").value * 0.35; pRAF = requestAnimationFrame(tick); }
document.addEventListener("keydown", (e) => {
  if ($("#prompter").hidden) return;
  if (e.code === "Space") { e.preventDefault(); $("#pPlay").click(); }
  if (e.key === "Escape") $("#pClose").click();
});

// ---------- settings ----------
const FIELDS = [
  ["AI models", [["gemini_api_key", "Gemini API key"], ["gemini_model", "Gemini model (main) — auto"], ["gemini_lite_model", "Gemini model (lite) — auto"],
    ["groq_api_key", "Groq API key (gsk_..., LLM + ASR)"], ["groq_model", "Groq model (auto ya naam)"], ["llm_order", "Provider order (comma)"],
    ["gemini_fast", "Fast mode (thinking off)", ["true", "false"]], ["max_retries", "Retries per step"]]],
  ["Free API integrations", [["asr_provider", "Speech-to-text", ["auto", "groq", "local"]], ["groq_asr_model", "Groq ASR model"],
    ["freesound_api_key", "Freesound API key (SFX, optional)"], ["use_iconify", "Iconify icons (runtime)", ["true", "false"]],
    ["icon_sets", "Icon sets (comma)"], ["sfx_volume", "SFX volume (0-1)"], ["music_mode", "Background music", ["auto", "off"]], ["music_volume", "Music volume (0-1, bohat halka rakho)"]]],
  ["Voice + trimming", [["voice_enhance", "Voice enhance", ["rnnoise", "basic", "off"]], ["cut_pauses", "Trim silences", ["true", "false"]],
    ["trim_min_pause", "Cut pauses longer than (sec)"], ["remove_retakes", "AI removes retakes / false starts", ["true", "false"]]]],
  ["Captions", [["whisper_model", "Whisper model", ["tiny", "base", "small", "medium"]], ["whisper_beam", "Whisper beam (1 = fastest)"], ["whisper_language", "Speech language code"],
    ["caption_source", "Caption source", ["speech", "script"]], ["caption_review", "Pause for caption review", ["false", "true"]], ["caption_font", "Caption font name"], ["caption_size", "Caption size"], ["caption_highlight", "Highlight color"], ["words_per_caption", "Words per caption"], ["caption_margin_v", "Caption height from bottom"]]],
  ["Editing", [["ffmpeg_path", "FFmpeg path"], ["ffprobe_path", "FFprobe path"], ["denoise_strength", "Noise reduction strength"], ["grade_look", "Color look", ["cinematic", "warm", "moody", "clean", "none"]],
    ["grade_strength", "Grade strength (0.5-1.5)"], ["video_enhance", "Denoise + sharpen", ["true", "false"]], ["vignette", "Vignette", ["true", "false"]], ["film_grain", "Film grain", ["true", "false"]], ["focus_dim", "Dim background behind graphics", ["true", "false"]],
    ["jumpcut_reframe", "Reframe on every cut", ["true", "false"]], ["zoom_punches", "Emphasis zooms", ["true", "false"]],
    ["progress_bar", "Progress bar", ["true", "false"]], ["music_dir", "Music folder"], ["sfx_dir", "SFX folder"], ["music_volume", "Music volume (0-1)"],
    ["brand_handle", "Handle on video"], ["x264_preset", "Render speed", ["ultrafast", "veryfast", "faster", "medium"]], ["crf", "Quality CRF (lower = better)"],
    ["video_encoder", "Video encoder", ["auto", "h264_qsv", "libx264"]], ["hw_decode", "GPU video decode", ["true", "false"]],
    ["use_vision_thumbnail", "AI picks cover frame", ["true", "false"]]]],
  ["Publishing", [["youtube_client_secret", "YouTube client_secret.json path"], ["youtube_privacy", "YouTube privacy", ["public", "unlisted", "private"]],
    ["youtube_native_schedule", "YouTube native scheduling", ["true", "false"]], ["ig_user_id", "Instagram business user ID"], ["ig_access_token", "Instagram access token"], ["graph_version", "Graph API version"]]],
];
async function openSettings() {
  const s = await api("/api/settings");
  $("#settingsFields").innerHTML = FIELDS.map(([g, fs]) => `<h3>${g}</h3>` + fs.map(([k, label, opts]) => {
    const v = Array.isArray(s[k]) ? s[k].join(", ") : s[k];
    return `<label>${label}${opts ? `<select name="${k}">${opts.map((o) => `<option ${String(v) === o ? "selected" : ""}>${o}</option>`).join("")}</select>`
      : `<input name="${k}" value="${esc(v)}">`}</label>`;
  }).join("")).join("");
  $("#settingsDlg").showModal();
  const h = await api("/api/health").catch(() => ({}));
  $("#health").innerHTML = [["FFmpeg", h.ffmpeg], ["Captions (libass)", h.libass], ["Intel GPU encoder", h.gpu_encoder], ["Gemini key", h.gemini_key], ["Groq key", h.groq_key], ["YouTube connected", h.youtube]]
    .map(([n, ok]) => `<span class="chip ${ok ? "ok" : "bad"}">${n}: ${ok ? "OK" : "missing"}</span>`).join("");
}
$("#openSettings").onclick = openSettings;
$("#saveSettings").onclick = () => busy($("#saveSettings"), async () => {
  const data = {}; $("#settingsFields").querySelectorAll("[name]").forEach((el) => (data[el.name] = el.value));
  await api("/api/settings", { method: "POST", json: data }); toast("Settings saved"); openSettings();
});
$("#ytConnect").onclick = () => busy($("#ytConnect"), async () => { toast("Browser me Google login khulega…"); await api("/api/youtube/connect", { method: "POST" }); toast("YouTube connected"); });
$("#llmTest").onclick = () => busy($("#llmTest"), async () => {
  const r = await api("/api/llm/test"), msg = [];
  for (const [k, v] of Object.entries(r)) msg.push(v.ok ? `${k} OK — models: ${v.models.slice(0, 3).join(", ")}${v.cooling.length ? ` (busy: ${v.cooling.join(", ")})` : ""}` : `${k} error: ${v.error}`);
  toast(msg.join(" · ") || "Koi key nahi dali", !msg.length || msg.some((m) => m.includes("error")));
});
$("#intTest").onclick = () => busy($("#intTest"), async () => {
  const r = await api("/api/integrations/test");
  $("#health").innerHTML = Object.entries(r).map(([k, v]) => `<span class="chip ${v.ok ? "ok" : "bad"}" title="${esc(v.detail)}">${esc(k)}: ${v.ok ? "OK" : "check"}</span>`).join("") +
    `<pre class="log" style="width:100%">${esc(Object.entries(r).map(([k, v]) => `${v.ok ? "✔" : "✖"} ${k}: ${v.detail}`).join("\n"))}</pre>`;
});
$("#igCheck").onclick = () => busy($("#igCheck"), async () => { const r = await api("/api/instagram/check"); toast("Instagram OK: @" + r.username); });

loadSeriesList();
