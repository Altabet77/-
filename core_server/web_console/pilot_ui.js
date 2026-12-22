/* ═════════════════════════════════════════════════════════════════════════════
   Samir AI — Pilot Mode (وضع الطيار) & Hands-Free Mode (بلا يدين) UI Controller
   ═════════════════════════════════════════════════════════════════════════════ */
(function () {
  'use strict';

  const API_BASE = window.location.origin;
  const STOP_RE = /^(توقف|اسكت|أسكت|خلاص|بس|كفى|كفاية|stop|wait|cancel)\b/i;

  let pilotOn = false;
  let handsFreeOn = false;
  let cursorVisible = false;
  let recognition = null;
  let isSpeaking = false;
  let pollTimer = null;

  function speakArabic(text) {
    if (!text) return Promise.resolve();
    isSpeaking = true;
    return new Promise(async (resolve) => {
      try {
        const fd = new FormData();
        fd.append('text', text);
        const savedVoice = localStorage.getItem('samir_voice');
        if (savedVoice) fd.append('voice', savedVoice);
        const res = await fetch(`${API_BASE}/api/v1/chat/tts`, { method: 'POST', body: fd });
        if (!res.ok) throw new Error('tts fail');
        const blob = await res.blob();
        const url = URL.createObjectURL(blob);
        const audio = new Audio(url);
        audio.onended = () => {
          URL.revokeObjectURL(url);
          isSpeaking = false;
          resolve();
        };
        audio.onerror = () => {
          URL.revokeObjectURL(url);
          isSpeaking = false;
          resolve();
        };
        await audio.play();
      } catch {
        isSpeaking = false;
        resolve();
      }
    });
  }

  function toast(msg) {
    if (typeof window.showToast === 'function') {
      window.showToast(msg);
      return;
    }
    const el = document.getElementById('samir-pilot-pill-text');
    if (el) el.textContent = msg;
  }

  function ensurePilotPill() {
    let pill = document.getElementById('samir-pilot-pill');
    if (pill) return pill;
    pill = document.createElement('div');
    pill.id = 'samir-pilot-pill';
    pill.style.cssText = [
      'position:fixed', 'bottom:88px', 'left:50%', 'transform:translateX(-50%)',
      'z-index:9999', 'display:none', 'align-items:center', 'gap:10px',
      'padding:8px 14px', 'border-radius:999px',
      'background:rgba(18,18,26,0.92)', 'border:1px solid rgba(255,75,65,0.65)',
      'color:#f5f5fa', 'font-size:13px', 'box-shadow:0 8px 24px rgba(0,0,0,0.45)',
      'backdrop-filter:blur(10px)', 'direction:rtl',
    ].join(';');
    pill.innerHTML = `
      <span id="samir-pilot-pill-dot" style="width:9px;height:9px;border-radius:50%;background:#ff4b41;box-shadow:0 0 8px #ff4b41;"></span>
      <span id="samir-pilot-pill-text">وضع الطيار جاهز</span>
      <button id="samir-pilot-demo-btn" type="button" style="border:none;border-radius:999px;padding:4px 10px;background:#243447;color:#fff;font-size:12px;cursor:pointer;">اختبار الماوس</button>
      <button id="samir-pilot-stop-btn" type="button" style="border:none;border-radius:999px;padding:4px 10px;background:#d93025;color:#fff;font-size:12px;cursor:pointer;">إيقاف (Esc×2)</button>
    `;
    document.body.appendChild(pill);
    pill.querySelector('#samir-pilot-demo-btn').addEventListener('click', () => {
      fetch(`${API_BASE}/api/v1/pilot/test-cursor`, { method: 'POST' }).catch(() => {});
    });
    pill.querySelector('#samir-pilot-stop-btn').addEventListener('click', stopPilot);
    return pill;
  }

  function updateButtons() {
    const bp = document.getElementById('btn-pilot-mode');
    if (bp) {
      bp.classList.toggle('active', pilotOn);
      bp.style.borderColor = pilotOn ? '#ff4b41' : '';
      bp.style.background = pilotOn ? 'rgba(255,75,65,0.22)' : '';
      const lbl = bp.querySelector('.btn-label');
      if (lbl) lbl.textContent = pilotOn ? 'الطيار: يعمل' : 'وضع الطيار';
    }
    const bh = document.getElementById('btn-handsfree-mode');
    if (bh) {
      bh.classList.toggle('active', handsFreeOn);
      bh.style.borderColor = handsFreeOn ? '#2ecc71' : '';
      bh.style.background = handsFreeOn ? 'rgba(46,204,113,0.20)' : '';
      const lbl = bh.querySelector('.btn-label');
      if (lbl) lbl.textContent = handsFreeOn ? 'بلا يدين: يعمل' : 'بلا يدين';
    }
    const bc = document.getElementById('btn-samir-cursor');
    if (bc) {
      bc.classList.toggle('active', cursorVisible);
      bc.style.borderColor = cursorVisible ? '#00d4ff' : '';
      bc.style.background = cursorVisible ? 'rgba(0,212,255,0.20)' : '';
      const lbl = bc.querySelector('.btn-label');
      if (lbl) lbl.textContent = cursorVisible ? 'ماوس سمير: ظاهر' : 'ماوس سمير';
    }
    const pill = ensurePilotPill();
    pill.style.display = pilotOn ? 'flex' : 'none';
  }

  async function toggleCursor(force) {
    const next = typeof force === 'boolean' ? force : !cursorVisible;
    cursorVisible = next;
    updateButtons();
    try {
      await fetch(`${API_BASE}/api/v1/pilot/cursor/toggle`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ on: next }),
      });
      if (next) {
        toast('تم إظهار ماوس سمير الخاص 🖱️ (مستقل عن ماوسك).');
        fetch(`${API_BASE}/api/v1/pilot/test-cursor`, { method: 'POST' }).catch(() => {});
      } else {
        toast('تم إخفاء ماوس سمير.');
      }
    } catch (err) {
      toast(`تعذّر تحديث ماوس سمير: ${err.message}`);
    }
  }

  async function togglePilot(force) {
    const next = typeof force === 'boolean' ? force : !pilotOn;
    pilotOn = next;
    updateButtons();
    try {
      await fetch(`${API_BASE}/api/v1/pilot/toggle`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ on: next }),
      });
    } catch {}
    if (next) {
      toast('تم تفعيل وضع الطيار ✈️ — أي أمر ترسله سينفَّذ على جهازك مباشرة.');
      startPolling();
      await speakArabic('تم تفعيل وضع الطيار. أنا جاهز لتنفيذ أوامرك على الجهاز.');
    } else {
      stopPolling();
      toast('تم إيقاف وضع الطيار.');
    }
  }

  async function stopPilot() {
    try {
      await fetch(`${API_BASE}/api/v1/pilot/stop`, { method: 'POST' });
    } catch {}
    toast('تم إرسال أمر إيقاف وضع الطيار.');
  }

  let currentPilotAbort = null;
  let currentPilotSeq = 0;

  async function runPilotTask(task) {
    const clean = (task || '').trim();
    if (!clean) return;
    // New command always takes priority: abort previous pending request immediately.
    currentPilotSeq += 1;
    const mySeq = currentPilotSeq;
    if (currentPilotAbort) {
      try { currentPilotAbort.abort(); } catch {}
    }
    const ctrl = new AbortController();
    currentPilotAbort = ctrl;

    const textEl = document.getElementById('samir-pilot-pill-text');
    if (textEl) textEl.textContent = `أمر جديد: ${clean.slice(0, 42)}...`;
    startPolling();
    try {
      const res = await fetch(`${API_BASE}/api/v1/pilot/run`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ task: clean, max_steps: 12 }),
        signal: ctrl.signal,
      });
      const data = await res.json();
      if (mySeq !== currentPilotSeq || data.status === 'superseded') return;
      const reply = data.reply || 'تم تنفيذ المهمة.';
      if (textEl) textEl.textContent = reply.slice(0, 60);
      toast(`✈️ ${reply}`);
      await speakArabic(reply);
    } catch (err) {
      if (err && err.name === 'AbortError') return;
      if (mySeq !== currentPilotSeq) return;
      toast(`تعذّر تشغيل وضع الطيار: ${err.message}`);
    } finally {
      if (mySeq === currentPilotSeq) currentPilotAbort = null;
    }
  }

  function startPolling() {
    if (pollTimer) return;
    pollTimer = setInterval(async () => {
      try {
        const res = await fetch(`${API_BASE}/api/v1/pilot/status`);
        const st = await res.json();
        const textEl = document.getElementById('samir-pilot-pill-text');
        if (textEl && st.running) {
          textEl.textContent = st.last_action || `خطوة ${st.step}/${st.max_steps}...`;
        }
      } catch {}
    }, 1000);
  }

  function stopPolling() {
    if (pollTimer) {
      clearInterval(pollTimer);
      pollTimer = null;
    }
  }

  // ── Hands-Free Continuous Arabic Speech Loop (بلا يدين) ────────────────────
  function initHandsFreeLoop() {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) {
      toast('متصفحك لا يدعم التعرّف الصوتي المباشر (استخدم Chrome أو Edge).');
      return false;
    }
    recognition = new SR();
    recognition.lang = 'ar-SA';
    recognition.continuous = true;
    recognition.interimResults = false;

    recognition.onresult = async (ev) => {
      if (!handsFreeOn || isSpeaking) return;
      const idx = ev.results.length - 1;
      const transcript = (ev.results[idx]?.[0]?.transcript || '').trim();
      if (!transcript || transcript.length < 2) return;

      if (STOP_RE.test(transcript)) {
        await stopPilot();
        return;
      }

      if (/وضع الطيار|فعل الطيار|شغل الطيار/i.test(transcript)) {
        await togglePilot(true);
        return;
      }
      if (/اقفل الطيار|وقف الطيار|اطفئ الطيار/i.test(transcript)) {
        await togglePilot(false);
        return;
      }

      toast(`🎙️ سمعت: ${transcript}`);
      const isScreenQuery = /(ايش|إيش|شو|ما|ماذا|وين|اقرأ|اقرا|اشرح|صف|شوف|انظر).*(شاشة|الشاشة|قدامي|الظاهر)|(what'?s|read|describe|see).*(screen)/i.test(transcript);
      if (pilotOn || isScreenQuery) {
        await runPilotTask(transcript);
      } else {
        const input = document.getElementById('chat-input') || document.getElementById('message-input');
        const sendBtn = document.getElementById('btn-send') || document.getElementById('send-btn');
        if (input && sendBtn) {
          input.value = transcript;
          input.dispatchEvent(new Event('input', { bubbles: true }));
          sendBtn.click();
        }
      }
    };

    recognition.onend = () => {
      if (handsFreeOn) {
        setTimeout(() => {
          try { recognition.start(); } catch {}
        }, 350);
      }
    };

    recognition.onerror = () => {
      if (handsFreeOn) {
        setTimeout(() => {
          try { recognition.start(); } catch {}
        }, 800);
      }
    };
    return true;
  }

  async function toggleHandsFree(force) {
    const next = typeof force === 'boolean' ? force : !handsFreeOn;
    if (next && !recognition && !initHandsFreeLoop()) return;
    handsFreeOn = next;
    updateButtons();
    try {
      await fetch(`${API_BASE}/api/v1/pilot/handsfree`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ on: next }),
      });
    } catch {}
    if (next) {
      try { recognition.start(); } catch {}
      toast('تم تفعيل وضع بلا يدين 🎙️ — تحدث بالعربية مباشرة بدون لمس أي زر.');
      await speakArabic('تم تفعيل وضع بلا يدين. تفضل بالتحدث معي مباشرة.');
    } else {
      try { recognition.stop(); } catch {}
      toast('تم إيقاف وضع بلا يدين.');
    }
  }

  // Intercept chat send when Pilot Mode is ON so typed commands also drive the PC.
  function hookChatInput() {
    document.addEventListener('click', (ev) => {
      if (!pilotOn) return;
      const sendBtn = ev.target.closest('#btn-send, #send-btn, .send-btn');
      if (!sendBtn) return;
      const input = document.getElementById('chat-input') || document.getElementById('message-input');
      const txt = (input?.value || '').trim();
      if (!txt) return;
      ev.preventDefault();
      ev.stopPropagation();
      input.value = '';
      runPilotTask(txt);
    }, true);

    document.addEventListener('keydown', (ev) => {
      if (!pilotOn || ev.key !== 'Enter' || ev.shiftKey) return;
      const input = ev.target;
      if (!input || (input.id !== 'chat-input' && input.id !== 'message-input')) return;
      const txt = (input.value || '').trim();
      if (!txt) return;
      ev.preventDefault();
      ev.stopPropagation();
      input.value = '';
      runPilotTask(txt);
    }, true);
  }

  function init() {
    const bp = document.getElementById('btn-pilot-mode');
    if (bp) bp.addEventListener('click', () => togglePilot());
    const bh = document.getElementById('btn-handsfree-mode');
    if (bh) bh.addEventListener('click', () => toggleHandsFree());
    const bc = document.getElementById('btn-samir-cursor');
    if (bc) bc.addEventListener('click', () => toggleCursor());
    hookChatInput();
    ensurePilotPill();
    updateButtons();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }

  window.SamirPilot = { togglePilot, toggleHandsFree, toggleCursor, runPilotTask, stopPilot };
})();
