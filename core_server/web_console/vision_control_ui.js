/* ═════════════════════════════════════════════════════════════════════════════
   Samir Vision & Control — UI Panel, Safety Confirmations & Emergency Stop
   ═════════════════════════════════════════════════════════════════════════════ */
(function () {
  'use strict';

  const API_BASE = window.location.origin;
  let active = false;
  let pollTimer = null;
  let currentAbort = null;
  let currentSeq = 0;

  function toast(msg) {
    if (typeof window.showToast === 'function') window.showToast(msg);
  }

  function speakArabic(text) {
    if (!text) return Promise.resolve();
    return new Promise(async (resolve) => {
      try {
        const fd = new FormData();
        fd.append('text', text);
        const savedVoice = localStorage.getItem('samir_voice');
        if (savedVoice) fd.append('voice', savedVoice);
        const res = await fetch(`${API_BASE}/api/v1/chat/tts`, { method: 'POST', body: fd });
        if (!res.ok) return resolve();
        const url = URL.createObjectURL(await res.blob());
        const audio = new Audio(url);
        audio.onended = audio.onerror = () => { URL.revokeObjectURL(url); resolve(); };
        await audio.play();
      } catch { resolve(); }
    });
  }

  function ensurePanel() {
    let el = document.getElementById('samir-vc-panel');
    if (el) return el;
    el = document.createElement('div');
    el.id = 'samir-vc-panel';
    el.style.cssText = [
      'position:fixed', 'bottom:86px', 'right:20px', 'z-index:10000',
      'width:340px', 'max-width:92vw', 'display:none', 'flex-direction:column', 'gap:8px',
      'padding:12px 14px', 'border-radius:14px', 'direction:rtl',
      'background:rgba(14,17,26,0.95)', 'border:1px solid rgba(0,212,255,0.55)',
      'color:#f1f5f9', 'font-size:13px', 'box-shadow:0 12px 32px rgba(0,0,0,0.55)',
      'backdrop-filter:blur(12px)',
    ].join(';');
    el.innerHTML = `
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;">
        <div style="display:flex;align-items:center;gap:7px;font-weight:700;">
          <span style="width:9px;height:9px;border-radius:50%;background:#00d4ff;box-shadow:0 0 8px #00d4ff;"></span>
          <span>Samir Vision & Control</span>
        </div>
        <button id="vc-stop-btn" type="button" style="border:none;border-radius:999px;padding:4px 10px;background:#d93025;color:#fff;font-size:11px;font-weight:700;cursor:pointer;">إيقاف فوري (Esc×2)</button>
      </div>
      <div id="vc-status-text" style="color:#93c5fd;font-size:12px;">جاهز لاستلام الأوامر.</div>
      <div id="vc-confirm-box" style="display:none;background:rgba(245,158,11,0.14);border:1px solid rgba(245,158,11,0.6);border-radius:10px;padding:8px;">
        <div id="vc-confirm-msg" style="margin-bottom:8px;font-size:12px;color:#fde68a;"></div>
        <div style="display:flex;gap:8px;">
          <button id="vc-approve-btn" type="button" style="flex:1;border:none;border-radius:8px;padding:6px;background:#16a34a;color:#fff;font-weight:700;cursor:pointer;">موافق</button>
          <button id="vc-reject-btn" type="button" style="flex:1;border:none;border-radius:8px;padding:6px;background:#475569;color:#fff;font-weight:700;cursor:pointer;">رفض</button>
        </div>
      </div>
      <div style="display:flex;gap:6px;">
        <input id="vc-task-input" type="text" placeholder="اكتب أمراً لسمير (مثال: افتح يوتيوب وابحث عن...)" style="flex:1;border-radius:8px;border:1px solid #334155;background:#0f172a;color:#fff;padding:7px 9px;font-size:12px;" />
        <button id="vc-run-btn" type="button" style="border:none;border-radius:8px;padding:7px 12px;background:#0284c7;color:#fff;font-weight:700;cursor:pointer;">تنفيذ</button>
      </div>
    `;
    document.body.appendChild(el);
    el.querySelector('#vc-stop-btn').addEventListener('click', stopTask);
    el.querySelector('#vc-run-btn').addEventListener('click', () => {
      const inp = el.querySelector('#vc-task-input');
      const t = (inp.value || '').trim();
      if (t) { inp.value = ''; runTask(t); }
    });
    el.querySelector('#vc-task-input').addEventListener('keydown', (ev) => {
      if (ev.key === 'Enter') {
        const t = (ev.target.value || '').trim();
        if (t) { ev.target.value = ''; runTask(t); }
      }
    });
    return el;
  }

  function showConfirm(cid, msg) {
    const box = document.getElementById('vc-confirm-box');
    const txt = document.getElementById('vc-confirm-msg');
    if (!box || !txt) return;
    txt.textContent = msg;
    box.style.display = 'block';
    document.getElementById('vc-approve-btn').onclick = async () => {
      box.style.display = 'none';
      const res = await fetch(`${API_BASE}/api/v1/vision-control/confirm`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ confirmation_id: cid }),
      });
      const data = await res.json();
      setStatus(data.reply || 'تم التنفيذ.');
      speakArabic(data.reply);
    };
    document.getElementById('vc-reject-btn').onclick = async () => {
      box.style.display = 'none';
      const res = await fetch(`${API_BASE}/api/v1/vision-control/reject`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ confirmation_id: cid }),
      });
      const data = await res.json();
      setStatus(data.reply || 'تم الإلغاء.');
    };
  }

  function setStatus(text) {
    const el = document.getElementById('vc-status-text');
    if (el) el.textContent = text;
  }

  function updateButton() {
    const btn = document.getElementById('btn-vision-control');
    if (btn) {
      btn.classList.toggle('active', active);
      btn.style.borderColor = active ? '#00d4ff' : '';
      btn.style.background = active ? 'rgba(0,212,255,0.22)' : '';
    }
    const panel = ensurePanel();
    panel.style.display = active ? 'flex' : 'none';
  }

  async function stopTask() {
    if (currentAbort) { try { currentAbort.abort(); } catch {} }
    await fetch(`${API_BASE}/api/v1/vision-control/stop`, { method: 'POST' }).catch(() => {});
    setStatus('تم الإيقاف الفوري.');
    toast('تم إيقاف Samir Vision & Control.');
  }

  async function runTask(task) {
    currentSeq += 1;
    const seq = currentSeq;
    if (currentAbort) { try { currentAbort.abort(); } catch {} }
    currentAbort = new AbortController();
    setStatus(`جاري التخطيط والتنفيذ: ${task.slice(0, 40)}...`);
    startPolling();
    try {
      const res = await fetch(`${API_BASE}/api/v1/vision-control/run`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ task, max_steps: 12 }),
        signal: currentAbort.signal,
      });
      const data = await res.json();
      if (seq !== currentSeq || data.status === 'superseded') return;
      if (data.status === 'needs_confirmation') {
        showConfirm(data.confirmation_id, data.reply);
        setStatus('بانتظار موافقتك قبل المتابعة.');
        speakArabic(data.reply);
        return;
      }
      setStatus(data.reply || 'اكتملت المهمة.');
      toast(data.reply || 'اكتملت المهمة.');
      speakArabic(data.reply);
    } catch (err) {
      if (err && err.name === 'AbortError') return;
      setStatus(`تعذّر التنفيذ: ${err.message}`);
    } finally {
      if (seq === currentSeq) currentAbort = null;
    }
  }

  function startPolling() {
    if (pollTimer) return;
    pollTimer = setInterval(async () => {
      if (!active) return;
      try {
        const res = await fetch(`${API_BASE}/api/v1/vision-control/status`);
        const st = await res.json();
        if (st.running && st.last_action) setStatus(st.last_action);
      } catch {}
    }, 1000);
  }

  function togglePanel() {
    active = !active;
    updateButton();
    if (active) startPolling();
  }

  function init() {
    const btn = document.getElementById('btn-vision-control');
    if (btn) btn.addEventListener('click', togglePanel);
    ensurePanel();
    updateButton();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();

  window.SamirVisionControl = { runTask, stopTask, togglePanel };
})();
