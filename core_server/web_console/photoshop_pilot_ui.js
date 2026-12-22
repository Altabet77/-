/* ═════════════════════════════════════════════════════════════════════════════
   Samir Photoshop Pilot Mode (وضع الرسام) — UI Panel & Voice Triggers
   ═════════════════════════════════════════════════════════════════════════════ */
(function () {
  'use strict';

  const API_BASE = window.location.origin;
  let open = false;
  let pollTimer = null;

  function toast(msg) {
    if (typeof window.showToast === 'function') window.showToast(msg);
  }

  function ensurePanel() {
    let el = document.getElementById('samir-ps-panel');
    if (el) return el;
    el = document.createElement('div');
    el.id = 'samir-ps-panel';
    el.style.cssText = [
      'position:fixed', 'bottom:86px', 'left:20px', 'z-index:10000',
      'width:350px', 'max-width:92vw', 'display:none', 'flex-direction:column', 'gap:8px',
      'padding:12px 14px', 'border-radius:14px', 'direction:rtl',
      'background:rgba(12,18,30,0.95)', 'border:1px solid rgba(49,168,255,0.65)',
      'color:#f1f5f9', 'font-size:13px', 'box-shadow:0 12px 32px rgba(0,0,0,0.55)',
      'backdrop-filter:blur(12px)',
    ].join(';');
    el.innerHTML = `
      <div style="display:flex;align-items:center;justify-content:space-between;">
        <div style="display:flex;align-items:center;gap:7px;font-weight:700;">
          <span style="width:9px;height:9px;border-radius:50%;background:#31A8FF;box-shadow:0 0 8px #31A8FF;"></span>
          <span>وضع الرسام — Photoshop Pilot</span>
        </div>
        <button id="ps-close-btn" type="button" style="border:none;background:transparent;color:#94a3b8;font-size:15px;cursor:pointer;">✕</button>
      </div>
      <div id="ps-status-line" style="color:#93c5fd;font-size:12px;">جاهز للرسم داخل Adobe Photoshop.</div>
      <div id="ps-timing-line" style="color:#cbd5e1;font-size:11px;">المنقضي: 0s | المتبقي التقديري: —</div>
      <div id="ps-steps-line" style="color:#86efac;font-size:11px;">الطبقات المكتملة: 0</div>
      <div style="display:flex;gap:6px;">
        <input id="ps-prompt-input" type="text" placeholder="مثال: ارسم شخصية كرتونية بخلفية زرقاء..." style="flex:1;border-radius:8px;border:1px solid #334155;background:#0f172a;color:#fff;padding:7px 9px;font-size:12px;" />
        <button id="ps-start-btn" type="button" style="border:none;border-radius:8px;padding:7px 12px;background:#31A8FF;color:#06121e;font-weight:700;cursor:pointer;">ارسم</button>
      </div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;">
        <button id="ps-pause-btn" type="button" style="flex:1;border:none;border-radius:8px;padding:5px 8px;background:#334155;color:#fff;font-size:11px;cursor:pointer;">إيقاف مؤقت</button>
        <button id="ps-resume-btn" type="button" style="flex:1;border:none;border-radius:8px;padding:5px 8px;background:#166534;color:#fff;font-size:11px;cursor:pointer;">استكمال</button>
        <button id="ps-undo-btn" type="button" style="flex:1;border:none;border-radius:8px;padding:5px 8px;background:#475569;color:#fff;font-size:11px;cursor:pointer;">تراجع</button>
        <button id="ps-cancel-btn" type="button" style="flex:1;border:none;border-radius:8px;padding:5px 8px;background:#d93025;color:#fff;font-size:11px;cursor:pointer;">إلغاء</button>
      </div>
    `;
    document.body.appendChild(el);

    el.querySelector('#ps-close-btn').addEventListener('click', () => togglePanel(false));
    el.querySelector('#ps-start-btn').addEventListener('click', () => {
      const inp = el.querySelector('#ps-prompt-input');
      const v = (inp.value || '').trim();
      if (v) { inp.value = ''; sendCommand(v); }
    });
    el.querySelector('#ps-prompt-input').addEventListener('keydown', (ev) => {
      if (ev.key === 'Enter') {
        const v = (ev.target.value || '').trim();
        if (v) { ev.target.value = ''; sendCommand(v); }
      }
    });
    el.querySelector('#ps-pause-btn').addEventListener('click', () => post('/api/v1/photoshop/pause'));
    el.querySelector('#ps-resume-btn').addEventListener('click', () => post('/api/v1/photoshop/resume'));
    el.querySelector('#ps-undo-btn').addEventListener('click', () => post('/api/v1/photoshop/undo'));
    el.querySelector('#ps-cancel-btn').addEventListener('click', () => post('/api/v1/photoshop/cancel'));
    return el;
  }

  async function post(path, body) {
    try {
      const res = await fetch(`${API_BASE}${path}`, {
        method: 'POST',
        headers: body ? { 'Content-Type': 'application/json' } : undefined,
        body: body ? JSON.stringify(body) : undefined,
      });
      const data = await res.json();
      if (data.reply) toast(`🎨 ${data.reply}`);
      refreshStatus();
      return data;
    } catch (e) {
      toast(`تعذّر الاتصال بوضع الرسام: ${e.message}`);
    }
  }

  async function sendCommand(command) {
    startPolling();
    return post('/api/v1/photoshop/command', { command });
  }

  async function refreshStatus() {
    try {
      const res = await fetch(`${API_BASE}/api/v1/photoshop/status`);
      const st = await res.json();
      const sLine = document.getElementById('ps-status-line');
      const tLine = document.getElementById('ps-timing-line');
      const cLine = document.getElementById('ps-steps-line');
      if (sLine) sLine.textContent = st.current_step || 'جاهز للرسم داخل Adobe Photoshop.';
      if (tLine) {
        const rem = st.estimated_remaining_s != null ? `${st.estimated_remaining_s}s` : '—';
        tLine.textContent = `المنقضي: ${st.elapsed_s || 0}s | المتبقي التقديري: ${rem}`;
      }
      if (cLine) {
        const done = (st.completed_steps || []).length;
        cLine.textContent = `الطبقات المكتملة: ${done}${st.total_steps ? ` / ${st.total_steps}` : ''}`;
      }
    } catch {}
  }

  function startPolling() {
    if (pollTimer) return;
    pollTimer = setInterval(() => {
      if (open) refreshStatus();
    }, 1000);
  }

  function togglePanel(force) {
    open = typeof force === 'boolean' ? force : !open;
    const panel = ensurePanel();
    panel.style.display = open ? 'flex' : 'none';
    const btn = document.getElementById('btn-photoshop-pilot');
    if (btn) {
      btn.classList.toggle('active', open);
      btn.style.borderColor = open ? '#31A8FF' : '';
      btn.style.background = open ? 'rgba(49,168,255,0.22)' : '';
    }
    if (open) {
      refreshStatus();
      startPolling();
    }
  }

  function init() {
    const btn = document.getElementById('btn-photoshop-pilot');
    if (btn) btn.addEventListener('click', () => togglePanel());
    ensurePanel();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();

  window.SamirPhotoshopPilot = { togglePanel, sendCommand, refreshStatus };
})();
