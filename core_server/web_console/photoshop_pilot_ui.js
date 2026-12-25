/* Samir Photoshop Pilot Mode — Floating HUD Controller (Cinematic Anime Multi-Layer) */
(function () {
  const STYLE_OPTIONS = [
    { value: "auto", label: "تلقائي ذكي (حسب الوصف)" },
    { value: "anime_cinematic", label: "أنمي سينمائي متكامل" },
    { value: "shinkai", label: "ماكوتو شينكاي (سماء وإضاءة حالمة)" },
    { value: "ufotable", label: "يوفوتيبل (أكشن وتأثيرات نارية)" },
    { value: "mappa", label: "مابا (قتال سينمائي داكن - جوجوتسو)" },
    { value: "ghibli", label: "استوديو غيبلي (لوحة مائية دافئة)" },
    { value: "cyberpunk_anime", label: "سايبربانك نيون (إيدج رانرز)" },
    { value: "dark_seinen", label: "سينين داكن (بيرسيرك / فينلاند)" },
    { value: "retro_90s", label: "أنمي التسعينات الكلاسيكي (VHS)" },
    { value: "manga_ink", label: "حبر مانغا احترافي (أبيض وأسود)" }
  ];

  const ASPECT_OPTIONS = [
    { value: "auto", label: "تلقائي" },
    { value: "16:9", label: "سينمائي 16:9" },
    { value: "3:4", label: "بوستر طولي" },
    { value: "1:1", label: "مربع استوديو" }
  ];

  let pollTimer = null;

  function ensurePanel() {
    if (document.getElementById("samir-ps-panel")) return;
    const panel = document.createElement("div");
    panel.id = "samir-ps-panel";
    panel.dir = "rtl";
    panel.style.cssText = [
      "position:fixed", "bottom:88px", "left:20px", "width:360px", "max-width:calc(100vw - 32px)",
      "background:rgba(14,18,30,0.97)", "border:1px solid rgba(99,102,241,0.45)",
      "border-radius:16px", "padding:14px", "color:#f1f5f9", "z-index:9999",
      "box-shadow:0 18px 48px rgba(0,0,0,0.6)", "display:none",
      "font-family:system-ui,-apple-system,'Segoe UI',sans-serif", "font-size:13px"
    ].join(";");

    const styleOptsHtml = STYLE_OPTIONS.map(o => `<option value="${o.value}">${o.label}</option>`).join("");
    const aspectOptsHtml = ASPECT_OPTIONS.map(o => `<option value="${o.value}">${o.label}</option>`).join("");

    panel.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;">
        <div style="font-weight:700;color:#c7d2fe;">🎨 استوديو Photoshop الأنمي السينمائي</div>
        <button id="ps-close-btn" style="background:none;border:none;color:#94a3b8;cursor:pointer;font-size:16px;">✕</button>
      </div>
      <div id="ps-status-text" style="color:#cbd5e1;margin-bottom:6px;line-height:1.45;">الحالة: جاهز للرسم السينمائي</div>
      <div style="background:#1e293b;border-radius:8px;height:8px;overflow:hidden;margin-bottom:8px;">
        <div id="ps-progress-bar" style="width:0%;height:100%;background:linear-gradient(90deg,#6366f1,#ec4899);transition:width .35s;"></div>
      </div>
      <div id="ps-layers-list" style="display:flex;flex-wrap:wrap;gap:4px;margin-bottom:8px;"></div>
      <div id="ps-preview-wrap" style="display:none;margin-bottom:8px;border-radius:10px;overflow:hidden;border:1px solid #334155;">
        <img id="ps-preview-img" alt="Photoshop Preview" style="width:100%;display:block;max-height:165px;object-fit:cover;" />
      </div>
      <input id="ps-prompt-input" placeholder="مثال: ايتادوري يوجي في معركة ليلية مطرية..." style="width:100%;box-sizing:border-box;padding:8px 10px;border-radius:8px;border:1px solid #334155;background:#090d16;color:#f8fafc;margin-bottom:6px;" />
      <div style="display:flex;gap:6px;margin-bottom:8px;">
        <select id="ps-style-select" style="flex:2;padding:7px;border-radius:8px;border:1px solid #334155;background:#090d16;color:#e2e8f0;font-size:12px;">${styleOptsHtml}</select>
        <select id="ps-aspect-select" style="flex:1;padding:7px;border-radius:8px;border:1px solid #334155;background:#090d16;color:#e2e8f0;font-size:12px;">${aspectOptsHtml}</select>
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:8px;">
        <button id="ps-start-btn" style="flex:1;padding:8px 10px;border-radius:8px;border:none;background:linear-gradient(90deg,#4f46e5,#db2777);color:#fff;cursor:pointer;font-weight:700;">✨ ارسم في Photoshop</button>
        <button id="ps-pause-btn" style="padding:7px 10px;border-radius:8px;border:1px solid #334155;background:#1e293b;color:#fde047;cursor:pointer;">⏸</button>
        <button id="ps-resume-btn" style="padding:7px 10px;border-radius:8px;border:1px solid #334155;background:#1e293b;color:#86efac;cursor:pointer;">▶</button>
        <button id="ps-undo-btn" style="padding:7px 10px;border-radius:8px;border:1px solid #334155;background:#1e293b;color:#93c5fd;cursor:pointer;">↩</button>
        <button id="ps-cancel-btn" style="padding:7px 10px;border-radius:8px;border:1px solid #334155;background:#1e293b;color:#fca5a5;cursor:pointer;">⏹</button>
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:4px;">
        <button class="ps-quick-cmd" data-cmd="زيد التوهج" style="padding:4px 8px;border-radius:6px;border:1px solid #334155;background:#0f172a;color:#cbd5e1;cursor:pointer;font-size:11px;">✨ زيد التوهج</button>
        <button class="ps-quick-cmd" data-cmd="وضح الخطوط" style="padding:4px 8px;border-radius:6px;border:1px solid #334155;background:#0f172a;color:#cbd5e1;cursor:pointer;font-size:11px;">🖋 وضح الحبر</button>
        <button class="ps-quick-cmd" data-cmd="شيل الإطار السينمائي" style="padding:4px 8px;border-radius:6px;border:1px solid #334155;background:#0f172a;color:#cbd5e1;cursor:pointer;font-size:11px;">🎞 شيل الإطار</button>
        <button class="ps-quick-cmd" data-cmd="غيّر الخلفية أزرق" style="padding:4px 8px;border-radius:6px;border:1px solid #334155;background:#0f172a;color:#cbd5e1;cursor:pointer;font-size:11px;">🎨 خلفية زرقاء</button>
      </div>
    `;
    document.body.appendChild(panel);

    document.getElementById("ps-close-btn").onclick = () => {
      panel.style.display = "none";
    };
    document.getElementById("ps-start-btn").onclick = async () => {
      const prompt = document.getElementById("ps-prompt-input").value.trim();
      const style = document.getElementById("ps-style-select").value;
      const aspect = document.getElementById("ps-aspect-select").value;
      if (!prompt) return;
      await fetch("/api/v1/photoshop/start", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ prompt, style, aspect })
      });
      refreshStatus();
    };
    document.getElementById("ps-pause-btn").onclick = () => fetch("/api/v1/photoshop/pause", { method: "POST" }).then(refreshStatus);
    document.getElementById("ps-resume-btn").onclick = () => fetch("/api/v1/photoshop/resume", { method: "POST" }).then(refreshStatus);
    document.getElementById("ps-undo-btn").onclick = () => fetch("/api/v1/photoshop/undo", { method: "POST" }).then(refreshStatus);
    document.getElementById("ps-cancel-btn").onclick = () => fetch("/api/v1/photoshop/cancel", { method: "POST" }).then(refreshStatus);

    panel.querySelectorAll(".ps-quick-cmd").forEach(btn => {
      btn.onclick = () => sendCommand(btn.getAttribute("data-cmd"));
    });
  }

  async function sendCommand(cmd) {
    await fetch("/api/v1/photoshop/command", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ command: cmd })
    });
    refreshStatus();
  }

  async function refreshStatus() {
    ensurePanel();
    try {
      const res = await fetch("/api/v1/photoshop/status");
      const st = await res.json();
      const txt = document.getElementById("ps-status-text");
      const bar = document.getElementById("ps-progress-bar");
      const layersEl = document.getElementById("ps-layers-list");
      const prevWrap = document.getElementById("ps-preview-wrap");
      const prevImg = document.getElementById("ps-preview-img");
      if (!txt || !bar) return;
      const pct = st.total_stages ? Math.round((st.stage_index / st.total_stages) * 100) : 0;
      bar.style.width = `${Math.min(100, Math.max(0, pct))}%`;
      const styleBadge = st.style_label ? ` [${st.style_label}]` : "";
      txt.textContent = `الحالة: ${st.status}${styleBadge} — ${st.current_stage || "جاهز"} (${st.stage_index || 0}/${st.total_stages || 0})`;

      if (layersEl && Array.isArray(st.layers_created)) {
        layersEl.innerHTML = st.layers_created
          .map(l => `<span style="background:#1e293b;border:1px solid #334155;border-radius:6px;padding:2px 6px;font-size:10px;color:#a5b4fc;">${l.name}</span>`)
          .join("");
      }
      if (prevWrap && prevImg) {
        if (st.preview_url) {
          prevImg.src = st.preview_url + "?t=" + Math.floor(st.updated_at || Date.now());
          prevWrap.style.display = "block";
        } else {
          prevWrap.style.display = "none";
        }
      }
      if (st.status === "running" || st.status === "paused") {
        const p = document.getElementById("samir-ps-panel");
        if (p) p.style.display = "block";
      }
    } catch (e) {
      /* ignore network hiccup */
    }
  }

  function togglePanel() {
    ensurePanel();
    const p = document.getElementById("samir-ps-panel");
    const open = p.style.display === "none";
    p.style.display = open ? "block" : "none";
    if (open) {
      refreshStatus();
      if (!pollTimer) pollTimer = setInterval(refreshStatus, 2500);
    }
  }

  window.SamirPhotoshopPilot = { togglePanel, refreshStatus, sendCommand };
})();
