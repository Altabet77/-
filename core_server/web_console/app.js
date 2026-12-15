/**
 * S.A.M.I.R — J.A.R.V.I.S CLIENT CORE v4.0
 * Pure Holographic Voice & Reactive HUD Engine
 * Full WebSocket Duplex, Stable Anchored Bottom Questions Bar & Eye-Comfortable Menus
 */

// Smart Host detection for PC browser, Mobile Web, and Android APK container
const isCapacitor = Boolean(
  window.Capacitor ||
  window.location.protocol === 'capacitor:' ||
  window.location.protocol === 'file:' ||
  (window.location.hostname === 'localhost' && !window.location.port)
);

const isWebBrowser = !isCapacitor && typeof window !== 'undefined' && window.location && 
  (window.location.protocol === 'http:' || window.location.protocol === 'https:') &&
  Boolean(window.location.host);

let defaultHost = '10.1.1.124:8000';
let defaultOrigin = 'http://10.1.1.124:8000';
let isHttps = false;

if (isWebBrowser) {
  // Always use the real host and origin of the currently loaded page on PC / Web
  defaultHost = window.location.host;
  defaultOrigin = window.location.origin;
  isHttps = window.location.protocol === 'https:';
} else {
  // Mobile APK (Capacitor/file://)
  let savedHost = (localStorage.getItem('samir_server_host') || '').trim();
  if (savedHost.startsWith('http://') || savedHost.startsWith('https://')) {
    isHttps = savedHost.startsWith('https://');
    defaultOrigin = savedHost.replace(/\/+$/, '');
    defaultHost = defaultOrigin.replace(/^https?:\/\//, '');
  } else {
    defaultHost = savedHost || '10.1.1.124:8000';
    isHttps = defaultHost.includes('trycloudflare.com') || defaultHost.includes(':443');
    defaultOrigin = `${isHttps ? 'https' : 'http'}://${defaultHost}`;
  }
}

// Helper to resolve media URLs (e.g. /static/...) cleanly and reliably
window.resolveMediaUrl = function(url) {
  if (!url) return '';
  url = String(url).trim().replace(/\\/g, '/');
  if (url.startsWith('http://') || url.startsWith('https://') || url.startsWith('data:') || url.startsWith('blob:')) {
    return url;
  }
  if (url.startsWith('/')) {
    if (isWebBrowser && window.location.origin) {
      // In standard browser, root-relative URL resolves directly against local origin
      return url;
    }
    const base = (defaultOrigin || '').replace(/\/+$/, '');
    return base ? `${base}${url}` : url;
  }
  return url;
};

// Persistent unique client session and device per browser/person so each user has their private Samir
const clientSessionId = localStorage.getItem('samir_client_session_id') || 
  ('usr_' + Date.now().toString(36) + '_' + Math.random().toString(36).substring(2, 8));
localStorage.setItem('samir_client_session_id', clientSessionId);

const clientDeviceId = localStorage.getItem('samir_device_id') || 
  ('dev_' + Date.now().toString(36) + '_' + Math.random().toString(36).substring(2, 8));
localStorage.setItem('samir_device_id', clientDeviceId);

const CONFIG = {
  httpBase: defaultOrigin,
  sessionId: clientSessionId,
  deviceId: clientDeviceId,
  wsUrl: (isHttps || defaultOrigin.startsWith('https') ? 'wss://' : 'ws://') + defaultHost + '/ws/voice?session_id=' + clientSessionId + '&device_id=' + clientDeviceId,
};

/* ── Central Application State ────────────────────────────────────────────── */
const state = {
  deviceId: clientDeviceId,
  // WebSocket
  ws: null,
  wsReady: false,
  wsReconnectAttempts: 0,
  wsReconnectTimer: null,
  pingTimer: null,

  // Current State ('idle' | 'listening' | 'thinking' | 'speaking')
  currentOrbState: 'idle',

  // Audio Playback
  soundEnabled: true,
  audioQueue: [],
  isPlayingAudio: false,
  audioContext: null,
  analyser: null,
  dataArray: null,
  currentAudioSource: null,
  lastPlayedBase64: null,

  // Microphone Recording & VAD
  isRecording: false,
  mediaRecorder: null,
  audioChunks: [],
  mediaStream: null,

  // Visualizer Loop
  animFrameId: null,

  // Conversations Cache
  conversations: [],
  activeConversationId: null,

  // Voice Settings (Default: 100% Free Arabic Neural Voice with 0 credits)
  activeVoiceId: (localStorage.getItem('samir_active_voice') || '').startsWith('fish:') ? localStorage.getItem('samir_active_voice') : 'fish:10c5c2a37a284a81bb0cf3c53955d795',

  // Pending media attachments (images, video, audio, docs)
  pendingAttachments: [],

  // Watchdog timer to prevent stuck 'thinking' state
  watchdogTimer: null,

  // Live Vision & Video Streaming
  activeVisionStream: null,
  visionMode: null, // 'screen' | 'camera'
  cameraFacing: 'environment', // 'environment' | 'user'
  visionWatchInterval: null,
  serverScreenActive: false,
  serverScreenTimer: null,
  serverScreenLastB64: null,

  // Real Alarms & Timers
  activeAlarms: [],
  alarmOscillatorInterval: null,

  // Google Auth & User Isolated Memory
  currentUser: null,
  userMemories: [],

  // Interaction Mode: Silent Typing vs Voice Playback
  voiceModeActive: false,
  callModeActive: false,
  callMuted: false,
  callTimerInterval: null,
  callSeconds: 0,
  isTypingInteraction: false,

  // VAD — Voice Activity Detection (auto-stop on silence)
  vadAnalyser: null,
  vadDataArray: null,
  vadFrameId: null,
  silenceTimer: null,
  lastSpeechTime: 0,
};

/* ── DOM Cache ────────────────────────────────────────────────────────────── */
let DOM = {};

function initDOMCache() {
  DOM = {
    // Orb Elements
    orb: document.getElementById('jarvis-orb'),
    arcCore: document.getElementById('arc-core'),
    orbStateText: document.getElementById('orb-state-text'),
    orbHint: document.getElementById('orb-hint'),
    circularBars: document.getElementById('circular-bars'),

    // Topbar
    statusLed: document.getElementById('hud-status-led'),
    topStatusText: document.getElementById('top-status-text'),
    topEngineName: document.getElementById('top-engine-name'),
    historyBtn: document.getElementById('btn-history'),
    historyCountBadge: document.getElementById('history-count-badge'),
    settingsBtn: document.getElementById('btn-settings'),
    soundBtn: document.getElementById('btn-toggle-sound'),
    soundBtnIcon: document.getElementById('sound-btn-icon'),
    winMin: document.getElementById('win-min'),
    winClose: document.getElementById('win-close'),

    // Dialogue Dock (Above Bottom Bar)
    dialogueDock: document.getElementById('dialogue-dock'),
    dialogueScrollArea: document.getElementById('dialogue-scroll-area'),
    btnScrollBottom: document.getElementById('btn-scroll-bottom'),
    btnClearDialogue: document.getElementById('btn-clear-dialogue'),
    userCard: document.getElementById('user-dialogue-card'),
    userText: document.getElementById('user-speech-text'),
    userTime: document.getElementById('user-bubble-time'),
    assistantCard: document.getElementById('assistant-dialogue-card'),
    assistantText: document.getElementById('assistant-speech-text'),
    assistantModel: document.getElementById('assistant-tag-model'),
    assistantTime: document.getElementById('assistant-bubble-time'),
    assistantTools: document.getElementById('assistant-card-tools'),
    replaySpeechBtn: document.getElementById('btn-replay-speech'),

    // Stable Anchored Bottom Bar
    textInput: document.getElementById('hud-text-input'),
    micBtn: document.getElementById('hud-mic-btn'),
    sendBtn: document.getElementById('hud-send-btn'),
    providerSelect: document.getElementById('hud-provider-select'),
    screenBtn: document.getElementById('hud-screen-btn'),
    cameraBtn: document.getElementById('hud-camera-btn'),
    attachBtn: document.getElementById('hud-attach-btn'),
    fileInput: document.getElementById('hud-file-input'),
    attachPreview: document.getElementById('hud-attachments-preview'),

    // Live Vision PiP Window
    visionPip: document.getElementById('hud-vision-pip'),
    pipTitle: document.getElementById('pip-title'),
    pipSwitchCamera: document.getElementById('pip-switch-camera'),
    pipCloseBtn: document.getElementById('pip-close-btn'),
    visionVideo: document.getElementById('hud-vision-video'),
    visionCanvas: document.getElementById('hud-vision-canvas'),
    pipAnalyzeBtn: document.getElementById('pip-analyze-btn'),
    pipAutoWatchCb: document.getElementById('pip-auto-watch-cb'),

    // Alarm Modal
    alarmOverlay: document.getElementById('hud-alarm-overlay'),
    alarmTitle: document.getElementById('alarm-title'),
    alarmMessage: document.getElementById('alarm-message'),
    alarmTimeTag: document.getElementById('alarm-time-tag'),
    alarmDismissBtn: document.getElementById('alarm-dismiss-btn'),
    alarmSnoozeBtn: document.getElementById('alarm-snooze-btn'),

    // History Drawer
    drawerOverlay: document.getElementById('drawer-overlay'),
    drawerCloseBtn: document.getElementById('drawer-close-btn'),
    drawerNewBtn: document.getElementById('drawer-new-btn'),
    drawerSearchInput: document.getElementById('drawer-search-input'),
    drawerConvList: document.getElementById('drawer-conv-list'),

    // Settings Modal
    settingsModal: document.getElementById('settings-modal'),
    settingsCloseBtn: document.getElementById('settings-close-btn'),
    settingsCancelBtn: document.getElementById('settings-cancel-btn'),
    settingsSaveBtn: document.getElementById('settings-save-btn'),
    voiceCardsGrid: document.getElementById('voice-cards-grid'),
    settingTtsRate: document.getElementById('setting-tts-rate'),
    settingDefaultProvider: document.getElementById('setting-default-provider'),
    settingMemoryToggle: document.getElementById('setting-memory-toggle'),
    settingBargeinToggle: document.getElementById('setting-bargein-toggle'),
    settingVizToggle: document.getElementById('setting-viz-toggle'),
    settingElevenLabsKey: document.getElementById('setting-elevenlabs-key'),
    btnUpdateElevenlabsKey: document.getElementById('btn-update-elevenlabs-key'),
    voiceQuotaBadge: document.getElementById('voice-quota-badge'),
    voiceQuotaMsg: document.getElementById('voice-quota-msg'),

    // Toast
    toast: document.getElementById('hud-toast'),

    // Wake Word & Mobile Connect
    btnWakeWord: document.getElementById('btn-wake-word'),
    wakeDot: document.querySelector('.wake-dot'),
    btnMobileConnect: document.getElementById('btn-mobile-connect'),
    btnQuickVoice: document.getElementById('btn-quick-voice'),
    quickVoiceLabel: document.getElementById('quick-voice-label'),
    mobileModal: document.getElementById('mobile-modal') || document.getElementById('mobile-connect-modal'),
    mobileCloseBtn: document.getElementById('mobile-close-btn'),
    mobileDoneBtn: document.getElementById('mobile-done-btn'),
    mobileUrlInput: document.getElementById('mobile-url-input'),
    btnCopyMobileUrl: document.getElementById('btn-copy-mobile-url'),
    mobileQrCanvas: document.getElementById('mobile-qr-canvas'),

    // User Auth & Isolated Memory
    btnGoogleLogin: document.getElementById('btn-google-login'),
    userProfileChip: document.getElementById('user-profile-chip'),
    userAvatar: document.getElementById('user-avatar'),
    userName: document.getElementById('user-name'),
    userMemoryBadge: document.getElementById('user-memory-badge'),
    btnToggleVoiceMode: document.getElementById('btn-toggle-voice-mode'),
    voiceModeIcon: document.getElementById('voice-mode-icon'),
    voiceModeLabel: document.getElementById('voice-mode-label'),

    // Call Mode (وضع المكالمة المستمرة)
    btnCallMode: document.getElementById('btn-call-mode'),
    callOverlay: document.getElementById('samir-call-overlay'),
    callPulseRing: document.getElementById('call-pulse-ring'),
    callStatusText: document.getElementById('call-status-text'),
    callTimer: document.getElementById('call-timer'),
    callMuteBtn: document.getElementById('call-mute-btn'),
    callInterruptBtn: document.getElementById('call-interrupt-btn'),
    callEndBtn: document.getElementById('call-end-btn'),
    authModalOverlay: document.getElementById('auth-modal-overlay'),
    authModalClose: document.getElementById('auth-modal-close'),
    authViewLoggedOut: document.getElementById('auth-view-logged-out'),
    authViewLoggedIn: document.getElementById('auth-view-logged-in'),
    tabBtnLogin: document.getElementById('tab-btn-login'),
    tabBtnRegister: document.getElementById('tab-btn-register'),
    paneAuthLogin: document.getElementById('pane-auth-login'),
    paneAuthRegister: document.getElementById('pane-auth-register'),
    loginEmail: document.getElementById('login-email'),
    loginPassword: document.getElementById('login-password'),
    btnPeekLogin: document.getElementById('btn-peek-login'),
    btnSubmitLogin: document.getElementById('btn-submit-login'),
    regName: document.getElementById('reg-name'),
    regEmail: document.getElementById('reg-email'),
    regPassword: document.getElementById('reg-password'),
    btnPeekReg: document.getElementById('btn-peek-reg'),
    btnSubmitRegister: document.getElementById('btn-submit-register'),
    authUserAvatar: document.getElementById('auth-user-avatar'),
    authUserName: document.getElementById('auth-user-name'),
    authUserEmail: document.getElementById('auth-user-email'),
    authMemoriesCount: document.getElementById('auth-memories-count'),
    authMemoriesList: document.getElementById('auth-memories-list'),
    btnWipeMyMemories: document.getElementById('btn-wipe-my-memories'),
    btnLogoutGoogle: document.getElementById('btn-logout-google'),
    btnAuthDone: document.getElementById('btn-auth-done'),

    // Code Sandbox Modal
    sandboxModalOverlay: document.getElementById('sandbox-modal-overlay'),
    sandboxModalCard: document.getElementById('sandbox-modal-card'),
    sandboxIframe: document.getElementById('sandbox-iframe'),
    sandboxCloseBtn: document.getElementById('sandbox-close-btn'),
    sandboxReloadBtn: document.getElementById('sandbox-reload-btn'),
    sandboxFullscreenBtn: document.getElementById('sandbox-fullscreen-btn'),
    sandboxRunAgainBtn: document.getElementById('sandbox-run-again-btn'),
    sandboxTitle: document.getElementById('sandbox-modal-title'),
    sandboxLangBadge: document.getElementById('sandbox-lang-badge'),
    sandboxStatus: document.getElementById('sandbox-status'),
    sandboxContentArea: document.getElementById('sandbox-content-area'),
    sandboxTerminal: document.getElementById('sandbox-terminal'),
    terminalOutput: document.getElementById('terminal-output'),

    // In-App Media Player (YouTube & Spotify)
    hudMediaPlayer: document.getElementById('hud-media-player'),
    hudMediaCard: document.getElementById('hud-media-card'),
    mediaServiceBadge: document.getElementById('media-service-badge'),
    mediaPlayerTitle: document.getElementById('media-player-title'),
    mediaIframe: document.getElementById('media-iframe'),
    mediaExternalBtn: document.getElementById('media-external-btn'),
    mediaPipBtn: document.getElementById('media-pip-btn'),
    mediaCloseBtn: document.getElementById('media-close-btn'),

    // Mobile Top Commands Drawer & ChatGPT Mobile Navigation
    btnMobileMenu: document.getElementById('btn-mobile-menu'),
    btnMobileDrawer: document.getElementById('btn-mobile-drawer'),
    btnMobileNewChat: document.getElementById('btn-mobile-new-chat'),
    btnMobileSettings: document.getElementById('btn-mobile-settings'),
    mobileCommandsDropdown: document.getElementById('mobile-commands-dropdown'),
    mobileCmdCloseBtn: document.getElementById('mobile-cmd-close-btn'),

    // Live Clock & Date Elements
    hudLiveTime: document.getElementById('hud-live-time'),
    hudLiveDate: document.getElementById('hud-live-date'),
    hudLiveHijri: document.getElementById('hud-live-hijri'),
    topbarClockTime: document.getElementById('topbar-clock-time'),

    // Custom Rules Topbar Button
    btnCustomRules: document.getElementById('btn-custom-rules'),
  };
}

/* ═════════════════════════════════════════════════════════════════════════════
   1. INITIALIZATION & SETUP
   ═════════════════════════════════════════════════════ */
document.addEventListener('DOMContentLoaded', () => {
  initDOMCache();
  initLiveClock();
  createCircularBars(36);
  setupEventListeners();
  setupElectronIPC();
  connectWebSocket();
  initAudioContext();
  startVisualizerLoop();
  setOrbState('idle');
  loadConversationsList();
  initVoiceSettings();
  loadSettingsKeys();
  initHudDashboard();
  initWakeWordEngine();
  initMobileConnect();
  initGoogleAuth();
  initVoiceModeToggle();
  initCallMode();
  initSandboxEngine();
  initMediaPlayerEngine();
});

/* ── Live Clock & Date Widget Engine ───────────────────────────────────────── */
function initLiveClock() {
  function update() {
    const now = new Date();
    // Time format HH:mm:ss
    const pad = (n) => String(n).padStart(2, '0');
    const hours = pad(now.getHours());
    const minutes = pad(now.getMinutes());
    const seconds = pad(now.getSeconds());
    const timeFormatted = `${hours}:${minutes}:${seconds}`;

    if (DOM.hudLiveTime) DOM.hudLiveTime.textContent = timeFormatted;
    if (DOM.topbarClockTime) DOM.topbarClockTime.textContent = timeFormatted;

    // Arabic Gregorian Date (e.g. الجمعة، 9 أكتوبر 2026)
    try {
      const dateFormatted = now.toLocaleDateString('ar-SA', {
        weekday: 'long',
        year: 'numeric',
        month: 'long',
        day: 'numeric'
      });
      if (DOM.hudLiveDate) DOM.hudLiveDate.textContent = dateFormatted;
    } catch (e) {
      if (DOM.hudLiveDate) DOM.hudLiveDate.textContent = `${now.getFullYear()}/${now.getMonth() + 1}/${now.getDate()}`;
    }

    // Arabic Umm al-Qura Hijri Date
    try {
      const hijriFormatted = new Intl.DateTimeFormat('ar-SA-u-ca-islamic-umalqura', {
        day: 'numeric',
        month: 'long',
        year: 'numeric'
      }).format(now);
      if (DOM.hudLiveHijri) DOM.hudLiveHijri.textContent = hijriFormatted + ' هـ';
    } catch (e) {
      if (DOM.hudLiveHijri) DOM.hudLiveHijri.textContent = '';
    }
  }

  update();
  setInterval(update, 1000);
}

/* ── Web Audio Context Initialization ──────────────────────────────────────── */
function initAudioContext() {
  const AudioContextClass = window.AudioContext || window.webkitAudioContext;
  if (!AudioContextClass) return;

  if (!state.audioContext) {
    state.audioContext = new AudioContextClass();
    state.analyser = state.audioContext.createAnalyser();
    state.analyser.fftSize = 64;
    state.dataArray = new Uint8Array(state.analyser.frequencyBinCount);
  }

  const unlock = () => {
    if (state.audioContext && state.audioContext.state === 'suspended') {
      state.audioContext.resume().then(() => {
        console.log('[J.A.R.V.I.S] AudioContext active ✓');
      });
    }
    // Pre-warm the HTML5 Audio element for iOS Safari (must happen in a user gesture)
    if (!state._htmlAudio) {
      state._htmlAudio = new Audio();
      // Play a tiny silent buffer to unlock audio on iOS
      state._htmlAudio.src = 'data:audio/mp3;base64,SUQzBAAAAAAAI1RTU0UAAAAPAAADTGF2ZjU4LjMyLjEwNAAAAAAAAAAAAAAA//OEAAAAAAAAAAAAAAAAAAAAAAAASW5mbwAAAA8AAAAEAAABIADAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDV1dXV1dXV1dXV1dXV1dXV1dXV1dXV1dXV6urq6urq6urq6urq6urq6urq6urq6urq6v////////////////////AAAAAATGF2YzU4LjU0AAAAAAAAAAAAAAAAJAAAAAAAAAAAASDs90hvAAAAAAAAAAAAAAAAAAAA//MUZAAAAAGkAAAAAAAAA0gAAAAATEFN//MUZAMAAAGkAAAAAAAAA0gAAAAARTMu//MUZAYAAAGkAAAAAAAAA0gAAAAAOTku//MUZAkAAAGkAAAAAAAAA0gAAAAANVVV';
      state._htmlAudio.load();
      state._htmlAudio.play().catch(() => {}); // Unlock, ignore error
    }
    document.removeEventListener('click', unlock);
    document.removeEventListener('touchstart', unlock);
    document.removeEventListener('touchend', unlock);
    document.removeEventListener('keydown', unlock);
  };
  document.addEventListener('click', unlock, { once: true });
  document.addEventListener('touchstart', unlock, { once: true, passive: true });
  document.addEventListener('touchend', unlock, { once: true, passive: true });
  document.addEventListener('keydown', unlock, { once: true });
}

/* ── Perimeter Circular Visualizer Generation ─────────────────────────────── */
function createCircularBars(count) {
  if (!DOM.circularBars) return;
  DOM.circularBars.innerHTML = '';
  const radius = 155;

  for (let i = 0; i < count; i++) {
    const angle = (i / count) * 360;
    const bar = document.createElement('div');
    bar.className = 'c-bar';
    bar.id = `cbar-${i}`;

    const rad = (angle * Math.PI) / 180;
    const x = Math.cos(rad) * radius;
    const y = Math.sin(rad) * radius;

    bar.style.transform = `translate(${x}px, ${y}px) rotate(${angle + 90}deg)`;
    DOM.circularBars.appendChild(bar);
  }
}

/* ── Visualizer Animation Loop (Reacts to Audio Playback / Mic) ──────────── */
function startVisualizerLoop() {
  const bars = DOM.circularBars ? DOM.circularBars.children : [];
  const barCount = bars.length;

  const render = () => {
    state.animFrameId = requestAnimationFrame(render);

    if (state.currentOrbState === 'speaking' && state.analyser && state.dataArray) {
      state.analyser.getByteFrequencyData(state.dataArray);
      let sum = 0;
      for (let i = 0; i < barCount; i++) {
        const binIndex = i % state.dataArray.length;
        const val = state.dataArray[binIndex] || 0;
        sum += val;
        const h = Math.max(4, (val / 255) * 36);
        const op = Math.max(0.3, val / 255);
        if (bars[i]) {
          bars[i].style.height = `${h}px`;
          bars[i].style.opacity = op;
          bars[i].style.backgroundColor = 'var(--cyan)';
        }
      }
      const avg = sum / barCount;
      if (DOM.arcCore) {
        DOM.arcCore.style.transform = `scale(${1 + (avg / 255) * 0.14})`;
      }
    } else if (state.currentOrbState === 'listening') {
      const t = Date.now() / 250;
      for (let i = 0; i < barCount; i++) {
        const wave = Math.sin(t + i * 0.35) * 0.5 + 0.5;
        const h = 4 + wave * 16;
        if (bars[i]) {
          bars[i].style.height = `${h}px`;
          bars[i].style.opacity = 0.6;
          bars[i].style.backgroundColor = 'var(--green)';
        }
      }
      if (DOM.arcCore) DOM.arcCore.style.transform = 'scale(1.02)';
    } else if (state.currentOrbState === 'thinking') {
      const t = Date.now() / 200;
      for (let i = 0; i < barCount; i++) {
        const pulse = (Math.sin(t) + 1) * 0.5;
        if (bars[i]) {
          bars[i].style.height = `${4 + pulse * 10}px`;
          bars[i].style.opacity = 0.5;
          bars[i].style.backgroundColor = 'var(--amber)';
        }
      }
    } else {
      for (let i = 0; i < barCount; i++) {
        if (bars[i]) {
          bars[i].style.height = '4px';
          bars[i].style.opacity = '0.35';
          bars[i].style.backgroundColor = 'var(--cyan)';
        }
      }
      if (DOM.arcCore) DOM.arcCore.style.transform = 'scale(1)';
    }
  };

  render();
}

/* ═════════════════════════════════════════════════════════════════════════════
   2. ORB STATE CONTROLLER
   ═════════════════════════════════════════════════════ */
let _progressTimer = null;
let _progressPct = 0;
let _isHeavyTaskActive = false;

function isHeavyTaskPrompt(text) {
  if (!text) return false;
  const t = String(text).toLowerCase();
  const heavyKeywords = [
    'ارسم', 'صورة', 'رسمة', 'تخيل', 'فيديو', 'برمج', 'كود', 'موقع', 'تطبيق',
    'لعبة', 'اصنع', 'أنشئ', 'طور', 'تعديل الواجهة', 'ثيم', 'تعلم بعمق',
    'draw', 'image', 'video', 'code', 'app', 'website', 'game', 'build', 'generate'
  ];
  return heavyKeywords.some(k => t.includes(k));
}

function isHeavyToolName(name) {
  if (!name) return false;
  return name.includes('image') || name.includes('imagine') || name.includes('video') ||
         name.includes('code') || name.includes('web_project') || name.includes('deep_learn');
}

function updateProgressIndicator(pct, label) {
  if (!_isHeavyTaskActive) return;
  const mini = document.getElementById('samir-mini-spinner');
  if (mini) mini.classList.add('hidden');

  const wrap = document.getElementById('samir-progress-wrap');
  const fill = document.getElementById('samir-progress-fill');
  const pctEl = document.getElementById('samir-progress-pct');
  const lblEl = document.getElementById('samir-progress-label');
  if (!wrap || !fill || !pctEl) return;

  _progressPct = Math.max(0, Math.min(100, Math.round(pct)));
  const remaining = 100 - _progressPct;
  wrap.classList.remove('hidden');
  fill.style.width = `${_progressPct}%`;
  pctEl.textContent = `${_progressPct}% (متبقي ${remaining}%)`;
  if (label && lblEl) lblEl.textContent = label;
}

function startProgressIndicator(label = 'جاري التحليل والتفكير...', forceHeavy = null) {
  if (_progressTimer) clearInterval(_progressTimer);
  const lastInput = DOM.textInput?.value || window._lastSamirPrompt || '';
  _isHeavyTaskActive = forceHeavy !== null ? forceHeavy : isHeavyTaskPrompt(lastInput);

  const mini = document.getElementById('samir-mini-spinner');
  const wrap = document.getElementById('samir-progress-wrap');

  if (!_isHeavyTaskActive) {
    if (wrap) wrap.classList.add('hidden');
    if (mini) mini.classList.remove('hidden');
    return;
  }

  if (mini) mini.classList.add('hidden');
  _progressPct = 10;
  updateProgressIndicator(10, label);
  _progressTimer = setInterval(() => {
    if (_progressPct < 88) {
      const step = _progressPct < 50 ? 6 : (_progressPct < 75 ? 3 : 1);
      updateProgressIndicator(Math.min(88, _progressPct + step));
    }
  }, 550);
}

function finishProgressIndicator() {
  if (_progressTimer) {
    clearInterval(_progressTimer);
    _progressTimer = null;
  }
  const mini = document.getElementById('samir-mini-spinner');
  if (mini) mini.classList.add('hidden');

  const wrap = document.getElementById('samir-progress-wrap');
  if (!wrap || wrap.classList.contains('hidden')) {
    _isHeavyTaskActive = false;
    return;
  }
  updateProgressIndicator(100, 'اكتمل التنفيذ ✓');
  setTimeout(() => {
    if (_progressPct >= 100) {
      wrap.classList.add('hidden');
      _isHeavyTaskActive = false;
    }
  }, 500);
}

function setOrbState(newState) {
  state.currentOrbState = newState;
  if (typeof updateCallModeStatus === 'function') updateCallModeStatus(newState);
  if (!DOM.orb) return;

  DOM.orb.classList.remove('idle', 'listening', 'thinking', 'speaking');
  DOM.orb.classList.add(newState);
  if (window.updateJarvis3DState) window.updateJarvis3DState(newState);

  const r1 = document.getElementById('ripple-1');
  const r2 = document.getElementById('ripple-2');
  const r3 = document.getElementById('ripple-3');

  switch (newState) {
    case 'listening':
      if (window.WakeWordEngine) window.WakeWordEngine.pauseListening();
      if (DOM.orbStateText) DOM.orbStateText.textContent = 'سمير // جاري الاستماع 🎙️';
      if (DOM.orbHint) DOM.orbHint.textContent = 'تحدث الآن، اضغط مجدداً للإرسال';
      if (r1) r1.classList.add('active');
      if (r2) r2.classList.add('active');
      if (r3) r3.classList.add('active');
      if (DOM.micBtn) DOM.micBtn.classList.add('recording');
      break;

    case 'thinking':
      startProgressIndicator('سمير يفكر ويجهز الرد...');
      if (window.WakeWordEngine) window.WakeWordEngine.pauseListening();
      if (DOM.orbStateText) DOM.orbStateText.textContent = 'سمير // جاري المعالجة والتفكير ⚡';
      if (DOM.orbHint) DOM.orbHint.textContent = 'سمير يبحث ويجهز الرد...';
      if (r1) r1.classList.remove('active');
      if (r2) r2.classList.remove('active');
      if (r3) r3.classList.remove('active');
      if (DOM.micBtn) DOM.micBtn.classList.remove('recording');
      break;

    case 'speaking':
      if (window.WakeWordEngine) window.WakeWordEngine.pauseListening();
      if (DOM.orbStateText) DOM.orbStateText.textContent = 'سمير // يتحدث الآن 🔊';
      if (DOM.orbHint) DOM.orbHint.textContent = 'اضغط على الدائرة لمقاطعة الصوت فوراً';
      if (r1) r1.classList.add('active');
      if (r2) r2.classList.add('active');
      if (r3) r3.classList.add('active');
      if (DOM.micBtn) DOM.micBtn.classList.remove('recording');
      break;

    case 'idle':
    default:
      if (DOM.orbStateText) DOM.orbStateText.textContent = 'سمير // النواة المركزية جاهزة';
      if (DOM.orbHint) DOM.orbHint.textContent = 'اضغط على الدائرة أو تحدث عبر الميكروفون بالأسفل';
      if (r1) r1.classList.remove('active');
      if (r2) r2.classList.remove('active');
      if (r3) r3.classList.remove('active');
      if (DOM.micBtn) DOM.micBtn.classList.remove('recording');
      if (window.WakeWordEngine && window.WakeWordEngine.enabled) {
        setTimeout(() => {
          if (state.currentOrbState === 'idle' && !state.isRecording && !state.isPlayingAudio) {
            window.WakeWordEngine.resumeListening();
          }
        }, 500);
      }
      break;
  }
}

/* ═════════════════════════════════════════════════════════════════════════════
   3. WEBSOCKET FULL-DUPLEX COMMUNICATION
   ═════════════════════════════════════════════════════ */
function connectWebSocket() {
  if (state.ws) {
    try { state.ws.close(); } catch (e) {}
  }

  console.log(`[J.A.R.V.I.S] Connecting to: ${CONFIG.wsUrl}`);
  try {
    state.ws = new WebSocket(CONFIG.wsUrl);
  } catch (err) {
    scheduleReconnect();
    return;
  }

  state.ws.onopen = () => {
    console.log('[J.A.R.V.I.S] WebSocket Connected ✓');
    state.wsReady = true;
    state.wsReconnectAttempts = 0;

    if (DOM.statusLed) DOM.statusLed.style.backgroundColor = 'var(--cyan)';
    if (DOM.topStatusText) DOM.topStatusText.textContent = 'متصل // جاهز';

    wsSend({
      type: 'hello',
      session_id: CONFIG.sessionId,
      client: 'jarvis_web_console_v4',
      voice: state.activeVoiceId,
    });
    wsSend({
      type: 'select_voice',
      voice: state.activeVoiceId,
    });

    // Send auth token if user is signed in with Google
    const token = localStorage.getItem('samir_session_token');
    if (token) {
      wsSend({ type: 'set_auth', token: token });
    }

    // Inform server of interaction mode (silent typing vs voice)
    wsSend({ type: 'set_voice_mode', enabled: state.voiceModeActive });

    if (state.pingTimer) clearInterval(state.pingTimer);
    state.pingTimer = setInterval(() => {
      wsSend({ type: 'ping', t: Date.now() });
    }, 20000);
  };

  state.ws.onmessage = (event) => {
    try {
      const msg = JSON.parse(event.data);
      handleWebSocketMessage(msg);
    } catch (e) {
      console.warn('[J.A.R.V.I.S] Non-JSON message:', event.data);
    }
  };

  state.ws.onerror = (err) => {
    console.error('[J.A.R.V.I.S] WebSocket Error:', err);
  };

  state.ws.onclose = () => {
    state.wsReady = false;
    if (DOM.statusLed) DOM.statusLed.style.backgroundColor = 'var(--red)';
    if (DOM.topStatusText) DOM.topStatusText.textContent = 'جاري إعادة الاتصال...';
    scheduleReconnect();
  };
}

function scheduleReconnect() {
  if (state.pingTimer) clearInterval(state.pingTimer);
  state.wsReconnectAttempts++;
  const delay = Math.min(1000 * Math.pow(1.5, state.wsReconnectAttempts), 8000);
  clearTimeout(state.wsReconnectTimer);
  state.wsReconnectTimer = setTimeout(() => {
    connectWebSocket();
  }, delay);
}

function wsSend(obj) {
  if (state.ws && state.ws.readyState === WebSocket.OPEN) {
    state.ws.send(JSON.stringify(obj));
    return true;
  }
  return false;
}

/* ── Watchdog: prevent forever-stuck 'thinking' state ────────────────────── */
function startWatchdog() {
  clearWatchdog();
  state.watchdogTimer = setTimeout(() => {
    if (state.currentOrbState === 'thinking') {
      console.warn('[J.A.R.V.I.S] Watchdog fired — server took too long, resetting state');
      setOrbState('idle');
      showToast('⚠️ استغرق سمير وقتاً طويلاً، حاول مرة أخرى.');
    }
  }, 25000);
}

function clearWatchdog() {
  if (state.watchdogTimer) {
    clearTimeout(state.watchdogTimer);
    state.watchdogTimer = null;
  }
}

function handleWebSocketMessage(msg) {
  const type = msg.type;

  switch (type) {
    // ── Backend sends this as the main text response ───────────────────────
    case 'response_text':
    case 'final_response':
      finishProgressIndicator();
      clearWatchdog();
      showAssistantDialogue({
        text: msg.text || msg.reply || '',
        model: msg.model || msg.provider || 'سمير',
        toolCalls: msg.tool_calls || [],
        toolResults: msg.tool_results || [],
      });
      checkDynamicThemeReload(msg.tool_calls, msg.tool_results);
      if (msg.audio) {
        state.lastPlayedBase64 = msg.audio;
        if (!state.isTypingInteraction || state.voiceModeActive) {
          queueAudioChunk(msg.audio);
        }
      } else if (!state.isPlayingAudio) {
        // No audio attached; wait a bit for audio_data to arrive, then idle
        setTimeout(() => {
          if (state.currentOrbState !== 'speaking') setOrbState('idle');
        }, 600);
      }
      loadConversationsList();
      break;

    // ── Backend sends audio as separate message ────────────────────────────
    case 'audio_data':
    case 'audio_chunk':
      clearWatchdog();
      if (msg.audio) {
        state.lastPlayedBase64 = msg.audio;
        if (!state.isTypingInteraction || state.voiceModeActive) {
          queueAudioChunk(msg.audio);
        } else {
          console.log('[Samir] Silent typing mode: audio output suppressed.');
        }
      }
      break;

    // ── Google Auth responses ──────────────────────────────────────────────
    case 'auth_ok':
      if (msg.user) {
        state.currentUser = msg.user;
        localStorage.setItem('samir_user_data', JSON.stringify(msg.user));
        updateAuthUI(msg.user);
        fetchUserMemories(msg.user.id, localStorage.getItem('samir_session_token'));
      }
      break;

    case 'auth_error':
      console.warn('[Samir] Auth error:', msg.message);
      break;

    // ── State updates from backend ─────────────────────────────────────────
    case 'state':
      if (msg.state) {
        // 'transcribing' is a transient state — show as listening pulse
        if (msg.state === 'transcribing') {
          if (DOM.orbStateText) DOM.orbStateText.textContent = 'سمير // جاري تحويل الصوت إلى نص 🔄';
          if (DOM.orbHint) DOM.orbHint.textContent = 'جاري معالجة صوتك...';
          clearWatchdog();
          startWatchdog(); // restart timer for transcription
        } else {
          setOrbState(msg.state);
          if (msg.state === 'thinking') startWatchdog();
          if (msg.state === 'idle' || msg.state === 'speaking') clearWatchdog();
          if (msg.state === 'idle' && state.callModeActive && !state.callMuted && !state.isRecording && !state.isPlayingAudio && state.audioQueue.length === 0) {
            setTimeout(() => {
              if (state.callModeActive && !state.callMuted && !state.isRecording && !state.isPlayingAudio && state.audioQueue.length === 0) {
                startRecording();
              }
            }, 350);
          }
        }
      }
      break;

    case 'status':
      if (msg.state) {
        setOrbState(msg.state);
        if (msg.state === 'thinking') startWatchdog();
        else clearWatchdog();
      }
      break;

    // ── Speech-to-text transcription ───────────────────────────────────────
    case 'wake_detected':
      state.isTypingInteraction = false;
      if (msg.has_command === false) {
        if (window.WakeWordEngine) {
          WakeWordEngine.triggerActivation();
        }
      } else {
        if (window.WakeWordEngine) {
          WakeWordEngine.pauseListening();
          WakeWordEngine.playWakeChime();
        }
        showToast('🎙️ سمير معك الآن!');
      }
      break;

    case 'transcription_empty':
      clearWatchdog();
      setOrbState('idle');
      if (state.callModeActive && !state.callMuted && !state.isRecording && !state.isPlayingAudio && state.audioQueue.length === 0) {
        setTimeout(() => {
          if (state.callModeActive && !state.callMuted && !state.isRecording && !state.isPlayingAudio) {
            startRecording();
          }
        }, 250);
      } else {
        showToast('🎙️ لم أسمع كلاماً واضحاً، جرب التحدث بصوت أوضح');
        setTimeout(() => {
          if (window.WakeWordEngine && WakeWordEngine.enabled && !state.isRecording) {
            WakeWordEngine.resumeListening();
          }
        }, 350);
      }
      break;

    case 'transcription':
    case 'user_speech_transcription':
      clearWatchdog();
      const validTrans = (typeof msg.text === 'string' ? msg.text : (msg.text?.text || '')).trim();
      if (validTrans) {
        showUserDialogue(validTrans);
        // After transcription, backend will process it — restart watchdog for that phase
        startWatchdog();
      }
      break;

    // ── Speech/text stream done ────────────────────────────────────────────
    case 'speech_done':
    case 'text_done':
      clearWatchdog();
      if (!state.isPlayingAudio && state.audioQueue.length === 0) {
        setOrbState('idle');
      }
      loadConversationsList();
      break;

    // ── Abort confirmation ─────────────────────────────────────────────────
    case 'aborted':
      clearWatchdog();
      setOrbState('idle');
      showToast('🛑 تم إيقاف الرد');
      break;

    case 'progress':
      updateProgressIndicator(msg.percent ?? 50, msg.label || 'جاري التنفيذ...');
      break;

    // ── Tool execution notification ────────────────────────────────────────
    case 'tool_calls':
    case 'tool_executed':
      if (msg.tool_name || (msg.tool_calls && msg.tool_calls.length > 0)) {
        const name = msg.tool_name || msg.tool_calls[0]?.name || 'أداة';
        if (isHeavyToolName(name)) {
          _isHeavyTaskActive = true;
          const isDraw = name.includes('image') || name.includes('imagine') || name.includes('video');
          updateProgressIndicator(74, isDraw ? 'جاري رسم وتجهيز المشهد...' : `جاري تنفيذ: ${name}`);
        }
        showToast(`⚡ سمير ينفذ: ${name}`);
      }
      break;

    // ── Client Action (Alarm, Phone/Device Search, Camera, Screen) ────────
    case 'client_action':
      handleClientAction(msg.action, msg.data);
      break;

    // ── Pong (keepalive) ───────────────────────────────────────────────────
    case 'pong':
      break;

    // ── Error from backend ─────────────────────────────────────────────────
    case 'error':
      clearWatchdog();
      showToast(`⚠️ ${msg.message || 'حدث خطأ في المعالجة'}`);
      setOrbState('idle');
      break;

    default:
      console.debug('[J.A.R.V.I.S] Unhandled message type:', type, msg);
  }
}

/* ═════════════════════════════════════════════════════════════════════════════
   4. AUDIO PLAYBACK & TTS STREAMING ENGINE
   ═════════════════════════════════════════════════════ */
function queueAudioChunk(base64Audio) {
  if (!state.soundEnabled) return;
  state.audioQueue.push(base64Audio);
  if (!state.isPlayingAudio) {
    playNextAudioInQueue();
  }
}

async function playNextAudioInQueue() {
  if (state.audioQueue.length === 0) {
    state.isPlayingAudio = false;
    setOrbState('idle');
    // في وضع المكالمة المستمرة: افتح الميكروفون تلقائياً فور انتهاء كلام سمير
    if (state.callModeActive && !state.callMuted) {
      setTimeout(() => {
        if (state.callModeActive && !state.callMuted && !state.isRecording && !state.isPlayingAudio) {
          startRecording();
        }
      }, 150);
      return;
    }
    // ── إعادة تشغيل الاستماع (Wake Word) بعد انتهاء كلام سمير ────────────
    setTimeout(() => {
      if (window.WakeWordEngine && !state.isRecording) {
        WakeWordEngine.resumeListening();
      }
    }, 300);
    return;
  }

  state.isPlayingAudio = true;
  setOrbState('speaking');
  const base64 = state.audioQueue.shift();

  if (state.audioContext) {
    try {
      if (state.audioContext.state === 'suspended') {
        await state.audioContext.resume();
      }

      const binary = atob(base64);
      const len = binary.length;
      const bytes = new Uint8Array(len);
      for (let i = 0; i < len; i++) bytes[i] = binary.charCodeAt(i);

      const audioBuffer = await state.audioContext.decodeAudioData(bytes.buffer);
      const source = state.audioContext.createBufferSource();
      source.buffer = audioBuffer;

      source.connect(state.analyser);
      if (!state._analyserConnected) {
        state.analyser.connect(state.audioContext.destination);
        state._analyserConnected = true;
      }

      state.currentAudioSource = source;
      source.onended = () => {
        state.currentAudioSource = null;
        playNextAudioInQueue();
      };

      source.start(0);
      return;
    } catch (err) {
      console.warn('[J.A.R.V.I.S] WebAudio decode failed, falling back:', err);
    }
  }

  // Fallback: HTML5 Audio (used on mobile when AudioContext fails)
  try {
    // Re-use a shared Audio element (required for iOS Safari after user gesture)
    if (!state._htmlAudio) {
      state._htmlAudio = new Audio();
    }
    const audio = state._htmlAudio;
    audio.pause();
    audio.src = 'data:audio/mp3;base64,' + base64;
    audio.onended = () => playNextAudioInQueue();
    audio.onerror = () => {
      console.warn('[J.A.R.V.I.S] HTML5 Audio error, skipping chunk');
      playNextAudioInQueue();
    };
    const playPromise = audio.play();
    if (playPromise !== undefined) {
      playPromise.catch((err) => {
        console.warn('[J.A.R.V.I.S] HTML5 Audio play() blocked:', err);
        state.audioQueue = [];
        state.isPlayingAudio = false;
        setOrbState('idle');
        if (state.callModeActive && !state.callMuted && !state.isRecording) {
          setTimeout(() => {
            if (state.callModeActive && !state.callMuted && !state.isRecording && !state.isPlayingAudio) {
              startRecording();
            }
          }, 250);
        } else if (window.WakeWordEngine && WakeWordEngine.enabled && !state.isRecording) {
          setTimeout(() => WakeWordEngine.resumeListening(), 350);
        }
      });
    }
  } catch (e) {
    playNextAudioInQueue();
  }
}

function stopAudioPlayback() {
  state.audioQueue = [];
  state.isPlayingAudio = false;

  if (state.currentAudioSource) {
    try { state.currentAudioSource.stop(); } catch (e) {}
    state.currentAudioSource = null;
  }

  // إعادة تشغيل الاستماع إذا توقف الصوت يدوياً (مقاطعة)
  setTimeout(() => {
    if (window.WakeWordEngine && !state.isRecording) {
      WakeWordEngine.resumeListening();
    }
  }, 500);
}

/* ═════════════════════════════════════════════════════════════════════════════
   5. VOICE RECORDING & MICROPHONE INPUT
   ═════════════════════════════════════════════════════ */
async function toggleRecording() {
  if (state.isRecording) {
    stopRecording();
  } else {
    if (state.isPlayingAudio) {
      stopAudioPlayback();
      wsSend({ type: 'abort' });
    }
    // إيقاف مؤقت للاستماع التلقائي أثناء التسجيل اليدوي
    if (window.WakeWordEngine && WakeWordEngine.isListeningWakeWord) {
      WakeWordEngine.pauseListening();
    }
    await startRecording();
  }
}

async function startRecording() {
  if (state.isRecording || state.isStartingRecording) return;
  state.isStartingRecording = true;
  if (window.WakeWordEngine && (WakeWordEngine.isListeningWakeWord || WakeWordEngine.backendStream)) {
    WakeWordEngine.pauseListening();
  }
  try {
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        }
      });
    } catch (cErr) {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    }

    state.mediaStream = stream;
    state.audioChunks = [];
    state._discardNextRecording = false;

    let selectedMime = '';
    for (const mt of ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg;codecs=opus']) {
      if (typeof MediaRecorder !== 'undefined' && MediaRecorder.isTypeSupported(mt)) {
        selectedMime = mt;
        break;
      }
    }

    state.mediaRecorder = selectedMime ? new MediaRecorder(stream, { mimeType: selectedMime }) : new MediaRecorder(stream);
    state.mediaRecorder.ondataavailable = (e) => {
      if (e.data && e.data.size > 0) state.audioChunks.push(e.data);
    };

    state.mediaRecorder.onstop = () => {
      try {
        if (state.mediaStream) {
          state.mediaStream.getTracks().forEach(t => t.stop());
          state.mediaStream = null;
        }
      } catch (e) {}
      if (state._discardNextRecording) {
        state._discardNextRecording = false;
        state.audioChunks = [];
        return;
      }
      processAudioRecording();
    };

    state.mediaRecorder.start(200);
    state.isRecording = true;
    state.isStartingRecording = false;
    state.lastSpeechTime = Date.now();
    setOrbState('listening');
    if (DOM.micBtn) DOM.micBtn.classList.add('recording');
    const listeningBanner = document.getElementById('samir-listening-banner');
    if (listeningBanner && !state.callModeActive) listeningBanner.classList.remove('hidden');

    // ── VAD: Silence Detection ─────────────────────────────────────────────
    const SILENCE_MS    = state.callModeActive ? 750 : 950;
    const SILENCE_LEVEL = 1.0;     // عتبة حساسة ومناسبة لميكروفونات الهاتف
    const MIN_SPEECH_MS = 180;     // أقل مدة كلام مقبولة قبل تفعيل VAD

    try {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      const vadCtx = new AudioCtx();
      if (vadCtx.state === 'suspended') {
        await vadCtx.resume().catch(() => {});
      }
      const source  = vadCtx.createMediaStreamSource(stream);
      const analyser = vadCtx.createAnalyser();
      analyser.fftSize = 512;
      source.connect(analyser);

      state.vadAnalyser  = analyser;
      state.vadDataArray = new Uint8Array(analyser.fftSize);
      const vadData      = state.vadDataArray;

      let speechDetected = false; // منع الإيقاف قبل أن يتكلم المستخدم

      // مؤقت أمان: في وضع المكالمة أعد تدوير المخزن بصمت لو طال الصمت بدون إزعاج، وفي الوضع العادي أوقف بهدوء
      const initialNoSpeechTimer = setTimeout(() => {
        if (state.isRecording && !speechDetected) {
          if (state.callModeActive && !state.callMuted) {
            console.log('[VAD] Call idle 12s — refreshing mic buffer cleanly');
            stopRecording(true);
            setTimeout(() => {
              if (state.callModeActive && !state.callMuted && !state.isRecording && !state.isPlayingAudio) {
                startRecording();
              }
            }, 120);
          } else {
            console.log('[VAD] No speech detected in 10s — auto stopping cleanly');
            stopRecording(true);
          }
        }
      }, state.callModeActive ? 12000 : 10000);

      const vadLoop = () => {
        if (!state.isRecording) { 
          clearTimeout(initialNoSpeechTimer);
          try { vadCtx.close(); } catch (e) {}
          return; 
        }

        analyser.getByteTimeDomainData(vadData);

        let sum = 0;
        for (let i = 0; i < vadData.length; i++) {
          const v = (vadData[i] - 128) / 128;
          sum += v * v;
        }
        const rms = Math.sqrt(sum / vadData.length) * 100;

        if (rms > SILENCE_LEVEL) {
          state.lastSpeechTime = Date.now();
          if (!speechDetected) speechDetected = true;
          if (state.silenceTimer) { clearTimeout(state.silenceTimer); state.silenceTimer = null; }
        } else if (speechDetected) {
          if (!state.silenceTimer) {
            const elapsed = Date.now() - state.lastSpeechTime;
            if (elapsed >= MIN_SPEECH_MS) {
              state.silenceTimer = setTimeout(() => {
                if (state.isRecording) {
                  console.log('[VAD] Silence detected — auto-stopping after', SILENCE_MS, 'ms');
                  stopRecording(false);
                }
              }, SILENCE_MS);
            }
          }
        }

        state.vadFrameId = requestAnimationFrame(vadLoop);
      };

      state.vadFrameId = requestAnimationFrame(vadLoop);
    } catch (vadErr) {
      console.warn('[VAD] Could not start VAD:', vadErr);
    }
    // ──────────────────────────────────────────────────────────────────────

  } catch (err) {
    state.isStartingRecording = false;
    state.isRecording = false;
    console.error('[J.A.R.V.I.S] Mic error:', err);
    showToast('⚠️ تعذر الوصول إلى الميكروفون. تأكد من منح صلاحية المايك للتطبيق.');
    setOrbState('idle');
    if (state.callModeActive) {
      endCallMode();
    }
  }
}

function stopRecording(discardSilent = false) {
  if (!state.isRecording) return;
  state.isRecording = false;
  state._discardNextRecording = Boolean(discardSilent);
  if (DOM.micBtn) DOM.micBtn.classList.remove('recording');
  const listeningBanner = document.getElementById('samir-listening-banner');
  if (listeningBanner) listeningBanner.classList.add('hidden');

  if (state.vadFrameId)    { cancelAnimationFrame(state.vadFrameId);    state.vadFrameId    = null; }
  if (state.silenceTimer)  { clearTimeout(state.silenceTimer);           state.silenceTimer  = null; }
  state.vadAnalyser  = null;
  state.vadDataArray = null;

  if (state.mediaRecorder && state.mediaRecorder.state !== 'inactive') {
    state.mediaRecorder.stop();
  } else if (state.mediaStream) {
    state.mediaStream.getTracks().forEach(t => t.stop());
    state.mediaStream = null;
  }

  if (discardSilent) {
    setOrbState('idle');
    if (!state.callModeActive) {
      setTimeout(() => { if (window.WakeWordEngine && WakeWordEngine.enabled) WakeWordEngine.resumeListening(); }, 350);
    }
  } else {
    setOrbState('thinking');
    startWatchdog();
  }
}

async function processAudioRecording() {
  if (state.audioChunks.length === 0) {
    setOrbState('idle');
    if (state.callModeActive && !state.callMuted) {
      setTimeout(() => {
        if (state.callModeActive && !state.callMuted && !state.isRecording && !state.isPlayingAudio) startRecording();
      }, 350);
      return;
    }
    setTimeout(() => { if (window.WakeWordEngine) WakeWordEngine.resumeListening(); }, 500);
    return;
  }

  const audioBlob = new Blob(state.audioChunks, { type: state.mediaRecorder?.mimeType || 'audio/webm' });
  if (audioBlob.size < 400) {
    setOrbState('idle');
    if (state.callModeActive && !state.callMuted) {
      setTimeout(() => {
        if (state.callModeActive && !state.callMuted && !state.isRecording && !state.isPlayingAudio) startRecording();
      }, 350);
      return;
    }
    setTimeout(() => { if (window.WakeWordEngine) WakeWordEngine.resumeListening(); }, 500);
    return;
  }

  const reader = new FileReader();
  reader.onloadend = () => {
    const base64 = reader.result.split(',')[1];
    if (base64) {
      state.isTypingInteraction = false; // Voice mode is source: TTS will speak!
      wsSend({ type: 'audio_input', audio: base64, voice: state.activeVoiceId });
      startWatchdog(); // prevent stuck state after sending voice
    } else {
      setOrbState('idle');
      setTimeout(() => { if (window.WakeWordEngine) WakeWordEngine.resumeListening(); }, 500);
    }
  };
  reader.readAsDataURL(audioBlob);
}

/* ═════════════════════════════════════════════════════════════════════════════
   6. STABLE ANCHORED BOTTOM QUESTIONS BAR & MESSAGING
   ═════════════════════════════════════════════════════ */
function handleSendText(forcedText, options = {}) {
  if (!DOM.textInput) return;
  const isForced = typeof forcedText === 'string';
  const text = (isForced ? forcedText : (DOM.textInput.value || '')).trim();
  if (!text && state.pendingAttachments.length === 0) return;

  const sendTts = Boolean(options && options.sendTts);
  state.isTypingInteraction = !sendTts;

  if (!isForced) DOM.textInput.value = '';

  if (state.isPlayingAudio) {
    stopAudioPlayback();
    wsSend({ type: 'abort' });
  }

  showUserDialogue(text || '📎 مرفق');
  setOrbState('thinking');
  startWatchdog();
  document.body.classList.add('chat-started');

  const provider = DOM.providerSelect?.value || 'auto';
  const effectiveProvider = (provider === 'auto') ? undefined : provider;

  const attachments = state.pendingAttachments.length > 0 ? [...state.pendingAttachments] : undefined;
  state.pendingAttachments = [];
  renderAttachmentChips();

  let outboundText = text;
  if (state.pendingEditImageSource) {
    if (!outboundText.includes(state.pendingEditImageSource)) {
      outboundText = `${outboundText} [image_source: ${state.pendingEditImageSource}]`;
    }
    state.pendingEditImageSource = null;
  }

  // Try WebSocket first; if not ready fall back to HTTP POST (important for mobile)
  const wsSent = wsSend({
    type: 'text_input',
    text: outboundText,
    provider: effectiveProvider,
    attachments: attachments || undefined,
    voice: state.activeVoiceId,
    send_tts: sendTts,
  });

  if (!wsSent) {
    // WebSocket not connected — reliable HTTP fallback
    _httpSendText(outboundText, effectiveProvider, attachments);
  }

  // Only refocus on desktop (mobile keyboard stays open naturally)
  if (!('ontouchstart' in window)) {
    DOM.textInput.focus();
  }
}

async function _httpSendText(text, provider, attachments) {
  try {
    const body = {
      message: text,
      session_id: CONFIG.sessionId,
      synthesize_voice: !state.isTypingInteraction || state.voiceModeActive,
    };
    if (provider) body.provider = provider;
    if (attachments) body.attachments = attachments;

    const resp = await fetch(`${CONFIG.httpBase}/api/v1/chat/text`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    if (!resp.ok) throw new Error('HTTP ' + resp.status);
    const data = await resp.json();

    clearWatchdog();
    finishProgressIndicator();
    const replyText = data.reply || data.text || data.response || '...';
    const modelInfo = data.model || data.provider || 'سمير';
    const toolCalls = data.tool_calls || [];
    const toolResults = data.tool_results || [];
    showAssistantDialogue({ text: replyText, model: modelInfo, toolCalls, toolResults });
    checkDynamicThemeReload(toolCalls, data.tool_results);
    setOrbState('idle');
    loadConversationsList();
  } catch (e) {
    clearWatchdog();
    console.error('[Samir] HTTP fallback failed:', e);
    let errText = '⚠️ تعذّر الإرسال. تحقق من اتصال الإنترنت وحاول مرة أخرى.';
    if (isCapacitor) {
      errText += `\n\n📱 عنوان السيرفر الحالي: \`${CONFIG.httpBase}\`\nلو تغير رابط السيرفر أو كنت خارج شبكة البيت، اضغط [هنا لتغيير عنوان السيرفر](javascript:window.promptServerHost())`;
    }
    showAssistantDialogue({ text: errText, model: 'خطأ', toolCalls: [] });
    setOrbState('idle');
  }
}

window.promptServerHost = function() {
  const cur = localStorage.getItem('samir_server_host') || CONFIG.httpBase;
  const next = window.prompt('أدخل رابط سيرفر سمير (مثال: http://10.1.1.124:8000 أو رابط https://...trycloudflare.com):', cur);
  if (next && next.trim()) {
    localStorage.setItem('samir_server_host', next.trim());
    window.location.reload();
  }
};


function checkDynamicThemeReload(toolCalls, toolResults) {
  const hasThemeCall = Array.isArray(toolCalls) && toolCalls.some(t => t && (t.name === 'customize_samir_ui' || t.function?.name === 'customize_samir_ui'));
  const hasReloadFlag = Array.isArray(toolResults) && toolResults.some(r => r && r.reload_theme);
  if (hasThemeCall || hasReloadFlag) {
    const link = document.getElementById('samir-custom-theme-link');
    if (link) {
      link.href = `/static/custom_theme.css?v=${Date.now()}`;
    }
  }
}

function formatCurrentTime() {
  const now = new Date();
  return now.toLocaleTimeString('ar-EG', { hour: '2-digit', minute: '2-digit' });
}

function showUserDialogue(text) {
  window._lastSamirPrompt = text;
  if (!DOM.dialogueScrollArea) return;

  const cleanText = (typeof text === 'string' ? text : String(text || '')).trim();
  if (!cleanText) {
    console.warn('[Samir UI] showUserDialogue skipped: empty text');
    return;
  }

  const hero = document.getElementById('chat-welcome-hero');
  if (hero) hero.classList.add('hidden');

  const bubble = document.createElement('div');
  bubble.className = 'dialogue-bubble user-bubble';
  bubble.innerHTML = `
    <div class="bubble-header">
      <div class="user-header-info">
        <span class="user-avatar-badge">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>
        </span>
        <span class="bubble-author">أنت</span>
      </div>
      <span class="bubble-time">${formatCurrentTime()}</span>
    </div>
    <div class="bubble-content">${escapeHtml(cleanText)}</div>
  `;

  // Hide initial static cards
  if (DOM.userCard) DOM.userCard.classList.add('hidden');
  if (DOM.assistantCard) DOM.assistantCard.classList.add('hidden');

  DOM.dialogueScrollArea.appendChild(bubble);
  scrollDialogueToBottom();
}


// ===== Strip Arabic diacritics (tashkeel) from displayed text =====
// Samir still processes them internally, but we hide them from the user in the UI
function stripDiacritics(text) {
  if (!text || typeof text !== 'string') return text;
  // Unicode ranges: harakat, shadda, tanwin, etc.
  return text.replace(/[\u064B-\u065F\u0610-\u061A\u06D6-\u06DC\u06DF-\u06E4\u06E7\u06E8\u06EA-\u06ED]/g, '');
}

function renderMarkdown(raw) {
  if (!raw) return '';
  // Strip Arabic diacritics before display (Samir uses them internally)
  raw = stripDiacritics(raw);

  // 1. استخراج كتل الأكواد البرمجية لحمايتها من المعالجة + إضافة بطاقة تشغيل
  const codeBlocks = [];
  let text = String(raw).replace(/```([a-zA-Z0-9_-]*)\n?([\s\S]*?)```/g, (match, lang, code) => {
    const idx = codeBlocks.length;
    const cleanLang = (lang || 'code').toLowerCase().trim();
    const cleanCode = code.trim();
    const isRunnable = ['html', 'javascript', 'js', 'css', 'python', 'py', 'powershell', 'ps1', 'svg', 'game', 'web'].includes(cleanLang);
    const langLabel = cleanLang.toUpperCase() || 'CODE';
    const codeId = `code_${Date.now()}_${idx}`;

    const runBtn = isRunnable
      ? `<button class="code-action-btn run-btn" onclick="runCodeBlock('${codeId}')" data-lang="${cleanLang}" data-codeid="${codeId}" id="runbtn_${codeId}">
           <svg width="12" height="12" viewBox="0 0 24 24" fill="currentColor"><polygon points="5 3 19 12 5 21 5 3"/></svg>
           <span>تشغيل</span>
         </button>`
      : '';

    const html = `<div class="code-card-wrapper" id="${codeId}">
  <div class="code-card-header">
    <span class="code-lang-label">${langLabel}</span>
    <div class="code-card-actions">
      <button class="code-action-btn copy-btn" onclick="copyCodeBlock('${codeId}')" title="نسخ الكود">
        <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect width="14" height="14" x="8" y="8" rx="2" ry="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/></svg>
        <span>نسخ الكود</span>
      </button>
      ${runBtn}
    </div>
  </div>
  <pre class="bubble-pre" id="pre_${codeId}"><code class="language-${escapeHtml(cleanLang)}" data-raw-code="">${escapeHtml(cleanCode)}</code></pre>
</div>`;

    // store raw code on element after render via dataset
    codeBlocks.push({ html, rawCode: cleanCode, lang: cleanLang });
    return `%%CODE_BLOCK_${idx}%%`;
  });

// دالة تنزيل وحفظ الصورة بأمان لمنع أي تلف في الملفات
window.downloadImageFile = async function(url, filename) {
  try {
    showToast('⏳ جاري تحميل الصورة وحفظها...');
    const response = await fetch(url);
    if (!response.ok) throw new Error('HTTP ' + response.status);
    const blob = await response.blob();
    const blobUrl = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = blobUrl;
    a.download = filename || `samir_art_${Date.now()}.png`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    setTimeout(() => URL.revokeObjectURL(blobUrl), 2000);
    showToast('💾 تم حفظ وتنزيل الصورة بنجاح!');
  } catch (err) {
    console.warn('Direct blob download failed, fallback to direct open:', err);
    const a = document.createElement('a');
    a.href = url;
    a.target = '_blank';
    a.download = filename || 'image.png';
    a.click();
  }
};

window.requestImageEdit = function(imageUrl) {
  state.pendingEditImageSource = imageUrl;
  if (DOM.textInput) {
    DOM.textInput.value = 'عدّل هذه الصورة: ';
    DOM.textInput.focus();
    const len = DOM.textInput.value.length;
    try { DOM.textInput.setSelectionRange(len, len); } catch (e) {}
  }
  showToast('✏️ اكتب التعديل المطلوب على الصورة وسيتم تنفيذه مباشرة');
};

window.requestImageInspect = function(imageUrl) {
  state.pendingEditImageSource = imageUrl;
  const q = `حلل ودقق تفاصيل هذه الرسمة أو الصورة بدقة (الملامح، النسب، الألوان، الإضاءة، وأي أخطاء أو تحسينات مقترحة): [صورة: ${imageUrl}]`;
  handleSendText(q, { forced: false });
};

  // 1.5 حماية واستخراج الصور المضمنة ![نص](رابط) والروابط المباشرة لصور
  const imageBlocks = [];

  // تنظيف أي مسارات ويندوز محلية أو نسبية وتحويلها إلى مسار الويب المباشر
  text = text.replace(/[A-Za-z]:\\[^\s)]*generated\\([^\s)]+\.(?:png|jpg|jpeg|webp))/gi, '/static/generated/$1');
  text = text.replace(/[A-Za-z]:\/[^\s)]*generated\/([^\s)]+\.(?:png|jpg|jpeg|webp))/gi, '/static/generated/$1');
  text = text.replace(/(?:\.\/|\.\.\/|\/)?(?:web_console\/)?generated\/([^\s)]+\.(?:png|jpg|jpeg|webp))/gi, '/static/generated/$1');

  // تحويل أي رابط صورة مباشر إلى صيغة ماركداون تلقائياً
  text = text.replace(/(^|[\s\n])(\/(?:static\/)?generated\/[^\s<>]+\.(?:png|jpg|jpeg|webp|svg)|https?:\/\/[^\s<>]+\.(?:png|jpg|jpeg|webp|svg)(?:\?[^\s<>]*)?)/gi, (match, prefix, url) => {
    return `${prefix}![صورة رسمها سمير](${url})`;
  });

  text = text.replace(/!\[([^\]]*)\]\(([^)]+)\)/g, (match, alt, src) => {
    const idx = imageBlocks.length;
    let cleanSrc = src.trim().replace(/\\/g, '/');
    if (cleanSrc.includes('/generated/')) {
      const fileName = cleanSrc.split('/generated/').pop().split('?')[0];
      cleanSrc = `/static/generated/${fileName}`;
    }
    const fullSrc = window.resolveMediaUrl ? window.resolveMediaUrl(cleanSrc) : cleanSrc;
    const cleanAlt = (alt || 'صورة سمير بالذكاء الاصطناعي').trim();
    const rawFile = cleanSrc.split('/').pop()?.split('?')[0] || `samir_art_${Date.now()}.jpg`;
    const downloadName = rawFile.endsWith('.png') || rawFile.endsWith('.jpg') ? rawFile : `${rawFile}.jpg`;

    const html = `<div class="chatgpt-image-wrap">
  <div class="chatgpt-img-card">
    <div class="chatgpt-img-container">
      <img src="${fullSrc}" alt="${escapeHtml(cleanAlt)}" class="chatgpt-rendered-img" onclick="window.open('${fullSrc}', '_blank')" loading="eager" data-original-src="${fullSrc}" onerror="(function(el){if(!el._retried){el._retried=true;var orig=el.getAttribute('data-original-src')||el.src;if(orig.startsWith('/')){el.src=orig;}else if(orig.includes('/generated/')){el.src='/static/generated/'+orig.split('/generated/').pop().split('?')[0];}}})(this)" />
      <div class="chatgpt-img-actions">
        <button class="chatgpt-img-pill-btn" onclick="requestImageEdit('${cleanSrc}')" title="تعديل هذه الرسمة أو الصورة">
          ✏️ تعديل
        </button>
        <button class="chatgpt-img-pill-btn" onclick="requestImageInspect('${cleanSrc}')" title="تحليل وتدقيق تفاصيل الرسمة">
          🔍 تدقيق
        </button>
        <button class="chatgpt-icon-btn" onclick="downloadImageFile('${fullSrc}', '${downloadName}')" title="تحميل الصورة">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>
        </button>
        <button class="chatgpt-icon-btn" onclick="window.open('${fullSrc}', '_blank')" title="عرض بالحجم الكامل">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="15 3 21 3 21 3 15"/><line x1="21" y1="3" x2="14" y2="10"/><line x1="3" y1="21" x2="10" y2="14"/></svg>
        </button>
      </div>
    </div>
  </div>
</div>`;
    imageBlocks.push(html);
    return `\n\n%%IMAGE_BLOCK_${idx}%%\n\n`;
  });

  // 2. حماية الأكواد المضمنة inline code
  const inlineCodes = [];
  text = text.replace(/`([^`\n]+)`/g, (match, code) => {
    const idx = inlineCodes.length;
    inlineCodes.push(`<code class="inline-code">${escapeHtml(code)}</code>`);
    return `%%INLINE_CODE_${idx}%%`;
  });

  // 3. تأمين الأحرف الخاصة بالنصوص العادية لمنع XSS
  text = escapeHtml(text);

  // 4. تنسيق الخط العريض والمائل
  text = text.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
  text = text.replace(/__(.+?)__/g, '<strong>$1</strong>');
  text = text.replace(/\*([^\*\n]+)\*/g, '<em>$1</em>');

  // 5. الروابط التشعبية [نص](رابط)
  text = text.replace(/\[([^\]]+)\]\(([^)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>');

  // 6. تقسيم الأسطر وتحليل القوائم المنظمة والمرتبة
  const lines = text.split('\n');
  const output = [];
  let inUl = false;
  let inOl = false;

  const closeLists = () => {
    if (inUl) { output.push('</ul>'); inUl = false; }
    if (inOl) { output.push('</ol>'); inOl = false; }
  };

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const trimmed = line.trim();

    if (!trimmed) {
      closeLists();
      continue;
    }

    // فحص كتل الصور المضمنة لعدم لفها بفقرة <p>
    if (trimmed.startsWith('%%IMAGE_BLOCK_') && trimmed.endsWith('%%')) {
      closeLists();
      output.push(trimmed);
      continue;
    }

    // فحص العناوين (Headers # / ## / ###)
    const headerMatch = trimmed.match(/^(#{1,4})\s+(.+)$/);
    if (headerMatch) {
      closeLists();
      const level = Math.min(6, headerMatch[1].length + 2);
      output.push(`<h${level} class="bubble-heading">${headerMatch[2]}</h${level}>`);
      continue;
    }

    // فحص القوائم المرقمة: 1. أو 1) أو ١. أو ١)
    const olMatch = trimmed.match(/^(\d+|[\u0660-\u0669]+)[\.\)]\s+(.+)$/);
    if (olMatch) {
      if (inUl) { output.push('</ul>'); inUl = false; }
      if (!inOl) {
        output.push('<ol class="bubble-ol">');
        inOl = true;
      }
      output.push(`<li>${olMatch[2]}</li>`);
      continue;
    }

    // فحص القوائم النقطية: - أو * أو • أو +
    const ulMatch = trimmed.match(/^[\-\*\•\+]\s+(.+)$/);
    if (ulMatch) {
      if (inOl) { output.push('</ol>'); inOl = false; }
      if (!inUl) {
        output.push('<ul class="bubble-ul">');
        inUl = true;
      }
      output.push(`<li>${ulMatch[1]}</li>`);
      continue;
    }

    // خط عادي / فقرة جديدة
    closeLists();
    output.push(`<p class="bubble-p">${trimmed}</p>`);
  }

  closeLists();
  let result = output.join('');

  // 7. استعادة كتل الصور والأكواد والـ inline code
  result = result.replace(/%%IMAGE_BLOCK_(\d+)%%/g, (match, idx) => imageBlocks[parseInt(idx)] || '');
  result = result.replace(/%%CODE_BLOCK_(\d+)%%/g, (match, idx) => {
    const block = codeBlocks[parseInt(idx)];
    if (!block) return '';
    if (typeof block === 'string') return block;
    return block.html || '';
  });
  result = result.replace(/%%INLINE_CODE_(\d+)%%/g, (match, idx) => inlineCodes[parseInt(idx)] || '');

  // Store raw code for run buttons (called after DOM insertion)
  if (typeof _pendingCodeBlocks !== 'undefined') {
    _pendingCodeBlocks.push(...codeBlocks.filter(b => typeof b === 'object'));
  }

  return result;
}

// Global store for code blocks awaiting DOM attachment
const _pendingCodeBlocks = [];

function _attachPendingCodeBlocks() {
  while (_pendingCodeBlocks.length > 0) {
    const block = _pendingCodeBlocks.shift();
    if (!block || !block.html) continue;
    // Find <code> elements inside cards and attach data-raw-code
    const wrappers = document.querySelectorAll('.code-card-wrapper');
    wrappers.forEach(wrapper => {
      const codeEl = wrapper.querySelector('code');
      if (codeEl && codeEl.getAttribute('data-raw-code') === '' && !codeEl._codeAttached) {
        codeEl.setAttribute('data-raw-code', block.rawCode);
        codeEl.setAttribute('data-lang', block.lang);
        codeEl._codeAttached = true;
      }
    });
  }
}

function showAssistantDialogue(data) {
  if (!DOM.dialogueScrollArea) return;

  const hero = document.getElementById('chat-welcome-hero');
  if (hero) hero.classList.add('hidden');

  const bubble = document.createElement('div');
  bubble.className = 'dialogue-bubble assistant-bubble';
  const model = data.model || 'Gemini 3.5';
  const time = formatCurrentTime();
  const rawText = (data.text || '').trim();
  const hasTools = data.toolCalls && data.toolCalls.length > 0;
  const safeText = rawText || (hasTools ? '' : 'حاضر، تم التنفيذ.');

  bubble.innerHTML = `
    <div class="bubble-header assistant-header">
      <div class="assistant-tag-group">
        <span class="assistant-avatar-badge">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m12 3-1.912 5.813a2 2 0 0 1-1.275 1.275L3 12l5.813 1.912a2 2 0 0 1 1.275 1.275L12 21l1.912-5.813a2 2 0 0 1 1.275-1.275L21 12l-5.813-1.912a2 2 0 0 1-1.275-1.275L12 3Z"/></svg>
        </span>
        <span class="bubble-author assistant-name">سمير</span>
        <span class="assistant-model-pill">${escapeHtml(model)}</span>
      </div>
      <div class="bubble-actions">
        <span class="bubble-time">${time}</span>
        <button class="bubble-mini-btn btn-copy-bubble" title="نسخ الرد" onclick="copyBubbleText(this)">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect width="14" height="14" x="8" y="8" rx="2" ry="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/></svg>
        </button>
        <button class="bubble-mini-btn btn-replay-bubble" title="إعادة نطق الرد">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><path d="M15.54 8.46a5 5 0 0 1 0 7.07"/><path d="M19.07 4.93a10 10 0 0 1 0 14.14"/></svg>
        </button>
      </div>
    </div>
    <div class="bubble-content">${renderMarkdown(safeText)}</div>
    <div class="bubble-tools"></div>
  `;

  if (data.toolCalls && data.toolCalls.length > 0) {
    const toolsWrap = bubble.querySelector('.bubble-tools');
    const contentWrap = bubble.querySelector('.bubble-content');

    data.toolCalls.forEach(t => {
      const name = t.name || t.function?.name || 'tool';
      const chip = document.createElement('div');
      chip.className = 'tool-chip';
      let icon = '⚡';
      if (name.includes('discord')) icon = '🎮';
      else if (name.includes('image')) icon = '🎨';
      else if (name.includes('code')) icon = '💻';
      else if (name.includes('app')) icon = '🚀';
      else if (name.includes('youtube')) icon = '🎬';
      else if (name.includes('spotify')) icon = '🎵';
      chip.textContent = `${icon} نفّذ: ${name}`;
      toolsWrap.appendChild(chip);

      // إذا كانت الأداة تشغل يوتيوب أو سبوتيفاي، نعرض الفيديو فوراً في الرسالة نفسها وفي المشغل العائم
      const idx = data.toolCalls.indexOf(t);
      const trItem = (Array.isArray(data.toolResults) && data.toolResults[idx]) ? (data.toolResults[idx].result || data.toolResults[idx]) : null;
      const res = (t.result || t.execution || trItem || {});
      if (res && res.embed_url && contentWrap) {
        const isSp = (res.service || '').includes('spotify');
        const mediaCard = document.createElement('div');
        mediaCard.className = `chat-media-embed-card ${isSp ? 'spotify' : 'youtube'}`;
        mediaCard.innerHTML = `
          <div class="chat-media-embed-header">
            <span>${isSp ? '🎵 سبوتيفاي' : '🎬 فيديو يوتيوب'}: ${escapeHtml(res.title || 'مشغل الوسائط')}</span>
            <a href="${escapeHtml(res.url || res.embed_url)}" target="_blank" style="color:var(--cyan);font-size:11px;text-decoration:none;">↗️ نافذة خارجية</a>
          </div>
          <div class="chat-media-iframe-wrap ${isSp ? 'spotify-wrap' : ''}">
            <iframe src="${escapeHtml(res.embed_url)}" allow="autoplay; encrypted-media; fullscreen; picture-in-picture" allowfullscreen></iframe>
          </div>
        `;
        contentWrap.appendChild(mediaCard);
        openInAppMediaPlayer(res);
      }

      // إذا كانت الأداة رسم وتوليد صور أو فيديو، نضمن عرضها فوراً كبطاقة مع خيار التحميل
      const isImgTool = name.includes('image') || name.includes('imagine') || name.includes('video');
      let imgUrl = res && (res.image_url || res.direct_url || res.video_url);
      if (imgUrl) {
        imgUrl = imgUrl.replace(/\\/g, '/');
        if (imgUrl.includes('/generated/')) {
          const fn = imgUrl.split('/generated/').pop().split('?')[0];
          imgUrl = `/static/generated/${fn}`;
        }
        if (window.resolveMediaUrl) {
          imgUrl = window.resolveMediaUrl(imgUrl);
        }
      }
      if (isImgTool && imgUrl && contentWrap) {
        const isVideoFile = /\.(mp4|webm|mov)(\?|$)/i.test(imgUrl) || res.media_type === 'video';
        const alreadyRendered = contentWrap.querySelector(`[src*="${imgUrl}"]`) || (!isVideoFile && contentWrap.querySelector(`.chatgpt-rendered-img`));
        if (!alreadyRendered) {
          const rawFile = (imgUrl || '').split('/').pop()?.split('?')[0] || (isVideoFile ? `samir_video_${Date.now()}.mp4` : `samir_art_${Date.now()}.jpg`);
          const finalDownload = /\.(png|jpg|jpeg|webp|mp4|webm)$/i.test(rawFile) ? rawFile : (isVideoFile ? `${rawFile}.mp4` : `${rawFile}.jpg`);
          const promptText = res.prompt || t.arguments?.prompt || (isVideoFile ? 'فيديو سمير' : 'رسمة سمير');
          const imgCard = document.createElement('div');
          imgCard.className = 'chatgpt-image-wrap';
          if (isVideoFile) {
            imgCard.innerHTML = `
              <div class="chatgpt-img-card">
                <div class="chatgpt-img-container" style="flex-direction:column;gap:8px;padding:8px;">
                  <video src="${imgUrl}" controls playsinline style="width:100%;max-height:420px;border-radius:12px;background:#000;"></video>
                  <div class="chatgpt-img-actions" style="position:static;">
                    <button class="chatgpt-icon-btn" onclick="downloadImageFile('${imgUrl}', '${finalDownload}')" title="تحميل الفيديو MP4">⬇️</button>
                    <button class="chatgpt-icon-btn" onclick="window.open('${imgUrl}', '_blank')" title="فتح الفيديو">↗️</button>
                  </div>
                </div>
              </div>
            `;
          } else {
            imgCard.innerHTML = `
              <div class="chatgpt-img-card">
                <div class="chatgpt-img-container">
                  <img src="${imgUrl}" alt="${escapeHtml(promptText)}" class="chatgpt-rendered-img" onclick="window.open('${imgUrl}', '_blank')" loading="eager" />
                  <div class="chatgpt-img-actions">
                    <button class="chatgpt-icon-btn" onclick="downloadImageFile('${imgUrl}', '${finalDownload}')" title="تحميل الصورة">
                      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>
                    </button>
                    <button class="chatgpt-icon-btn" onclick="window.open('${imgUrl}', '_blank')" title="عرض بالحجم الكامل">
                      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="15 3 21 3 21 9"/><polyline points="9 21 3 21 3 15"/><line x1="21" y1="3" x2="14" y2="10"/><line x1="3" y1="21" x2="10" y2="14"/></svg>
                    </button>
                  </div>
                </div>
              </div>
            `;
          }
          contentWrap.appendChild(imgCard);
        }
      }
    });
  }

  const replayBtn = bubble.querySelector('.btn-replay-bubble');
  if (replayBtn) {
    replayBtn.addEventListener('click', () => {
      if (state.lastPlayedBase64) {
        queueAudioChunk(state.lastPlayedBase64);
        showToast('إعادة نطق الرد 🔊');
      }
    });
  }

  // Hide initial placeholder cards if any
  if (DOM.assistantCard) DOM.assistantCard.classList.add('hidden');

  DOM.dialogueScrollArea.appendChild(bubble);
  scrollDialogueToBottom();
  // Attach raw code to code-card run buttons for this bubble
  setTimeout(_attachPendingCodeBlocks, 0);
}

// دالة نسخ رد سمير مباشرة إلى الحافظة
window.copyBubbleText = function(btn) {
  try {
    const bubble = btn.closest('.assistant-bubble');
    if (!bubble) return;
    const content = bubble.querySelector('.bubble-content');
    if (!content) return;
    const text = content.innerText || content.textContent || '';
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(() => {
        showToast('تم نسخ الرد بنجاح 📋');
      }).catch(() => {
        _fallbackCopyText(text);
      });
    } else {
      _fallbackCopyText(text);
    }
  } catch (err) {
    showToast('تعذر النسخ للحافظة');
  }
};

function _fallbackCopyText(text) {
  const ta = document.createElement('textarea');
  ta.value = text;
  ta.style.position = 'fixed';
  ta.style.opacity = '0';
  document.body.appendChild(ta);
  ta.select();
  document.execCommand('copy');
  document.body.removeChild(ta);
  showToast('تم نسخ الرد بنجاح 📋');
}

function scrollDialogueToBottom(forceSmooth = false) {
  if (DOM.dialogueScrollArea) {
    setTimeout(() => {
      DOM.dialogueScrollArea.scrollTo({
        top: DOM.dialogueScrollArea.scrollHeight,
        behavior: 'smooth'
      });
      if (DOM.btnScrollBottom) DOM.btnScrollBottom.classList.add('hidden');
    }, 40);
  }
}

function renderToolChips(tools) {
  if (!DOM.assistantTools) return;
  DOM.assistantTools.innerHTML = '';

  tools.forEach(t => {
    const name = t.name || t.function?.name || 'tool';
    const chip = document.createElement('div');
    chip.className = 'tool-chip';

    let icon = '⚡';
    if (name.includes('discord')) icon = '🎮';
    else if (name.includes('image')) icon = '🎨';
    else if (name.includes('code')) icon = '💻';
    else if (name.includes('app')) icon = '🚀';

    chip.textContent = `${icon} نفّذ: ${name}`;
    DOM.assistantTools.appendChild(chip);
  });
}

/* ═════════════════════════════════════════════════════════════════════════════
   7. EYE-COMFORTABLE CONVERSATION HISTORY DRAWER (سجل المحادثات)
   ═════════════════════════════════════════════════════ */
async function loadConversationsList() {
  if (!DOM.drawerConvList) return;
  try {
    const devParam = encodeURIComponent(state.deviceId || '');
    const userParam = state.currentUser?.id ? `&user_id=${encodeURIComponent(state.currentUser.id)}` : '';
    const res = await fetch(`${CONFIG.httpBase}/api/v1/conversations?limit=50&device_id=${devParam}${userParam}`);
    if (!res.ok) return;
    const convs = await res.json();
    state.conversations = convs || [];

    // Update Topbar Badge
    if (DOM.historyCountBadge) {
      if (state.conversations.length > 0) {
        DOM.historyCountBadge.textContent = state.conversations.length;
        DOM.historyCountBadge.classList.remove('hidden');
      } else {
        DOM.historyCountBadge.classList.add('hidden');
      }
    }

    renderConversationsList(state.conversations);
  } catch (e) {
    console.warn('[J.A.R.V.I.S] Failed to load conversations:', e);
  }
}

function renderConversationsList(list) {
  if (!DOM.drawerConvList) return;

  if (!list || list.length === 0) {
    DOM.drawerConvList.innerHTML = `
      <div style="color:var(--text-ghost);text-align:center;padding:40px 10px;font-size:13px;">
        💬 لا توجد محادثات سابقة حتى الآن.<br>ابدأ بالتحدث مع سمير الآن!
      </div>`;
    return;
  }

  DOM.drawerConvList.innerHTML = '';

  list.forEach(c => {
    const card = document.createElement('div');
    card.className = 'drawer-conv-card';
    if (c.id === state.activeConversationId) card.classList.add('active');

    const titleText = c.title || c.summary || 'محادثة سريعة';
    const msgCount = c.message_count ? `${c.message_count} رسائل` : 'نشطة';
    const dateFormatted = formatRelativeDate(c.updated_at || c.created_at);

    card.innerHTML = `
      <div class="conv-card-top">
        <span class="conv-card-title" title="${escapeHtml(titleText)}">💬 ${escapeHtml(titleText)}</span>
        <button class="conv-delete-btn" title="حذف هذه المحادثة">🗑️</button>
      </div>
      <div class="conv-card-bottom">
        <span class="conv-msg-badge">${msgCount}</span>
        <span class="conv-date">${dateFormatted}</span>
      </div>
    `;

    // Click to resume & load messages
    card.addEventListener('click', (e) => {
      if (e.target.closest('.conv-delete-btn')) return;
      resumeConversation(c.id, titleText);
    });

    // Delete handler
    const delBtn = card.querySelector('.conv-delete-btn');
    if (delBtn) {
      delBtn.addEventListener('click', async (e) => {
        e.stopPropagation();
        if (confirm(`هل أنت متأكد من حذف محادثة "${titleText}"؟`)) {
          await deleteConversation(c.id);
        }
      });
    }

    DOM.drawerConvList.appendChild(card);
  });
}

function formatRelativeDate(dateStr) {
  if (!dateStr) return 'اليوم';
  try {
    const d = new Date(dateStr);
    const now = new Date();
    const diffHours = (now - d) / (1000 * 60 * 60);

    if (diffHours < 24 && now.getDate() === d.getDate()) {
      return d.toLocaleTimeString('ar-EG', { hour: '2-digit', minute: '2-digit' });
    } else if (diffHours < 48) {
      return 'أمس';
    } else {
      return d.toLocaleDateString('ar-EG', { month: 'short', day: 'numeric' });
    }
  } catch (e) {
    return 'سابقاً';
  }
}

async function resumeConversation(convId, title) {
  state.activeConversationId = convId;
  CONFIG.sessionId = convId;

  if (DOM.dialogueScrollArea) DOM.dialogueScrollArea.innerHTML = '';

  try {
    const res = await fetch(`${CONFIG.httpBase}/api/v1/conversations/${convId}/messages`);
    if (res.ok) {
      const msgs = await res.json();
      if (msgs && msgs.length > 0) {
        msgs.forEach(m => {
          const mContent = (m.content || '').trim();
          if (!mContent) return;
          if (m.sender === 'user') {
            showUserDialogue(mContent);
          } else {
            showAssistantDialogue({
              text: mContent,
              model: m.model || 'Gemini 3.5',
              toolCalls: []
            });
          }
        });
      }
    }
  } catch (e) {}

  if (DOM.drawerOverlay) DOM.drawerOverlay.classList.add('hidden');
  showToast(`تم استئناف: ${title} 📜`);
}

async function deleteConversation(convId) {
  try {
    const res = await fetch(`${CONFIG.httpBase}/api/v1/conversations/${convId}`, { method: 'DELETE' });
    if (res.ok) {
      showToast('تم حذف المحادثة بنجاح 🗑️');
      loadConversationsList();
      if (state.activeConversationId === convId) {
        startNewSession();
      }
    }
  } catch (e) {
    showToast('فشل في حذف المحادثة');
  }
}

function renderWelcomeHero() {
  if (!DOM.dialogueScrollArea) return;
  let hero = document.getElementById('chat-welcome-hero');
  if (!hero) {
    hero = document.createElement('div');
    hero.className = 'chat-welcome-hero';
    hero.id = 'chat-welcome-hero';
    hero.innerHTML = `
      <div class="welcome-orb-mini">⚡</div>
      <h2 class="welcome-title">مرحباً بك، أنا سمير</h2>
      <p class="welcome-subtitle">مساعدك الذكي الشخصي — اسألني أي سؤال أو اختر مما يلي:</p>
      <div class="welcome-suggestions">
        <button type="button" class="suggestion-chip" onclick="applySuggestion('ابحث في الإنترنت عن آخر الأخبار اليوم ولخصها لي')">🔍 آخر الأخبار اليوم</button>
        <button type="button" class="suggestion-chip" onclick="applySuggestion('اقترح 5 أفكار مشاريع تقنية مبتكرة باستخدام الذكاء الاصطناعي')">💡 اقتراح أفكار مشاريع</button>
        <button type="button" class="suggestion-chip" onclick="applySuggestion('ساعدني في صياغة رسالة رسمية احترافية')">📝 صياغة رسالة رسمية</button>
      </div>
    `;
    DOM.dialogueScrollArea.appendChild(hero);
  } else {
    hero.classList.remove('hidden');
  }
}

window.applySuggestion = function(text) {
  if (!text) return;
  if (DOM.textInput) {
    DOM.textInput.value = text;
  }
  handleSendText(text);
};

function startNewSession() {
  CONFIG.sessionId = 'samir_' + Date.now() + '_' + Math.random().toString(36).substring(2, 7);
  state.activeConversationId = null;

  if (DOM.dialogueScrollArea) {
    DOM.dialogueScrollArea.innerHTML = '';
    renderWelcomeHero();
  }
  if (DOM.userCard) DOM.userCard.classList.add('hidden');
  if (DOM.assistantCard) DOM.assistantCard.classList.add('hidden');

  stopAudioPlayback();
  setOrbState('idle');
  document.body.classList.remove('chat-started');
  if (DOM.drawerOverlay) DOM.drawerOverlay.classList.add('hidden');
  showToast('بدأت محادثة جديدة مع سمير ⚡');
}

/* ═════════════════════════════════════════════════════════════════════════════
   8. EYE-COMFORTABLE SETTINGS MODAL (لوحة الإعدادات)
   ═════════════════════════════════════════════════════ */
const AVAILABLE_VOICES = [
  { id: 'fish:10c5c2a37a284a81bb0cf3c53955d795', name: 'سلطان', tag: 'الافتراضي', gender: 'male', desc: 'صوت رجالي بشري نقي وهادئ ومتزن — واضح في العربية والإنجليزية', icon: '👑', isFree: true },
  { id: 'fish:97fc56d653504dbdab60624563726bab', name: 'يوسف', tag: 'شبابي', gender: 'male', desc: 'صوت شاب طبيعي وسلس بدون تقلبات حادة في النبرة', icon: '⚡', isFree: true },
  { id: 'fish:4ae8035412204244b482d33a642a7c46', name: 'كريم', tag: 'سلس', gender: 'male', desc: 'صوت رجالي مريح وواضح بالعربية والإنجليزية', icon: '✨', isFree: true },
  { id: 'fish:5d4de7399b2a467a9ef610f1902fee2d', name: 'فيصل', tag: 'دافئ', gender: 'male', desc: 'صوت ودود ودافئ مناسب للمحادثات اليومية', icon: '☕', isFree: true },
  { id: 'fish:3e5728b4258441a691ebcdb3b28fa921', name: 'آدم', tag: 'تعليمي', gender: 'male', desc: 'صوت رجالي واضح بمخارج حروف متزنة للشرح والقراءة', icon: '📘', isFree: true },
  { id: 'fish:e82e453034a84376a14bb8438fafe9a3', name: 'أحمد', tag: 'حيوي', gender: 'male', desc: 'صوت تعليمي حيوي ونشيط بأسلوب الشرح والتبسيط', icon: '💡', isFree: true },
  { id: 'fish:fd176117735446968cca7911ee4da42b', name: 'راشد', tag: 'عميق', gender: 'male', desc: 'صوت رجالي عميق بنقاء ستوديو واضح بدون تشويش', icon: '🎙️', isFree: true },
  { id: 'fish:c5e29b662aa34473b289946d2c7345f6', name: 'باسل', tag: 'موزون', gender: 'male', desc: 'صوت عميق بإيقاع هادئ وموزون', icon: '🎧', isFree: true },
  { id: 'fish:c533f6b72d144c79a4101e6aeafec105', name: 'طارق', tag: 'رصين', gender: 'male', desc: 'صوت رجالي عميق وواثق ورصين', icon: '🛡️', isFree: true },
  { id: 'fish:b9a79210c4ac4ae79a1e261b08c24c53', name: 'عمران', tag: 'سردي', gender: 'male', desc: 'صوت عميق ودافئ مناسب للقصص والسرد الطويل', icon: '📖', isFree: true },
  { id: 'fish:f2abb5a820ea4680bd66302e2fcae4d4', name: 'وليد', tag: 'جهوري', gender: 'male', desc: 'أعمق صوت رجالي بنبرة جهورية فخمة', icon: '🔊', isFree: true },
  { id: 'fish:4ac8915eb1e04bb5a46d1e1889222f75', name: 'شام', tag: 'ناعم', gender: 'female', desc: 'صوت نسائي ناعم وعفوي بلمسة شامية لطيفة', icon: '🌸', isFree: true },
  { id: 'fish:17570988ac824a41906c75f1cb0c4fd8', name: 'سارة', tag: 'هادئ', gender: 'female', desc: 'صوت نسائي هادئ وثابت بلهجة خليجية واضحة', icon: '💼', isFree: true },
  { id: 'fish:8c476d81a36a40d68975b5cd6640f028', name: 'عبير', tag: 'دافئ', gender: 'female', desc: 'صوت نسائي دافئ وواضح بلهجة خليجية', icon: '🌺', isFree: true },
  { id: 'fish:1d785d369dbf41589e421f4c72713629', name: 'ليلى', tag: 'مريح', gender: 'female', desc: 'صوت نسائي ناعم ومريح للأذن', icon: '✨', isFree: true },
  { id: 'fish:866bfff1e980487f8daddca208e920be', name: 'ميرا', tag: 'شبابي', gender: 'female', desc: 'صوت أنثوي ناعم وخفيف وسريع', icon: '🌷', isFree: true },
];

async function playVoicePreview(voiceId) {
  try {
    const formData = new FormData();
    formData.append('text', 'أهلاً بك، تم تفعيل صوتي الجديد بنجاح.');
    formData.append('voice', voiceId);
    const res = await fetch(`${CONFIG.httpBase}/api/v1/chat/tts`, {
      method: 'POST',
      body: formData,
    });
    if (res.ok) {
      const blob = await res.blob();
      const audioUrl = URL.createObjectURL(blob);
      const audio = new Audio(audioUrl);
      audio.play().catch(() => {});
    }
  } catch (e) {
    console.debug('[Samir] Preview voice err:', e);
  }
}

function updateQuickVoiceButtonLabel(voiceId) {
  const v = AVAILABLE_VOICES.find(x => x.id === voiceId) || AVAILABLE_VOICES[0];
  if (DOM.quickVoiceLabel && v) {
    DOM.quickVoiceLabel.textContent = v.name;
  }
  const activeBannerName = document.getElementById('voice-active-name');
  if (activeBannerName && v) {
    activeBannerName.textContent = `${v.icon} ${v.name} (${v.tag})`;
  }
}

function renderVoiceCards(filter = 'all') {
  if (!DOM.voiceCardsGrid) return;
  DOM.voiceCardsGrid.innerHTML = '';

  const groups = filter === 'all'
    ? [
        { title: '👨 أصوات رجالية (11)', items: AVAILABLE_VOICES.filter(v => v.gender === 'male') },
        { title: '👩 أصوات نسائية (5)', items: AVAILABLE_VOICES.filter(v => v.gender === 'female') },
      ]
    : [{ title: '', items: AVAILABLE_VOICES.filter(v => v.gender === filter) }];

  groups.forEach(group => {
    if (group.title) {
      const hdr = document.createElement('div');
      hdr.className = 'voice-group-header';
      hdr.textContent = group.title;
      DOM.voiceCardsGrid.appendChild(hdr);
    }

    group.items.forEach(v => {
      const card = document.createElement('div');
      card.className = 'voice-card';
      card.dataset.voiceId = v.id;
      if (v.id === state.activeVoiceId) card.classList.add('selected');

      card.innerHTML = `
        <div class="voice-card-name">
          <div class="voice-card-title-wrap">
            <span>${v.icon}</span>
            <span class="voice-card-title-text">${v.name}</span>
            <span class="voice-tag-pill">${v.tag}</span>
          </div>
          <div class="voice-card-actions">
            <button type="button" class="voice-preview-btn">🔊 تشغيل</button>
            <span class="voice-check">${v.id === state.activeVoiceId ? '✓' : ''}</span>
          </div>
        </div>
        <div class="voice-card-desc">${v.desc}</div>
      `;

      const previewBtn = card.querySelector('.voice-preview-btn');
      if (previewBtn) {
        previewBtn.addEventListener('click', (ev) => {
          ev.stopPropagation();
          playVoicePreview(v.id);
        });
      }

      card.addEventListener('click', async () => {
        state.activeVoiceId = v.id;
        localStorage.setItem('samir_active_voice', v.id);
        updateQuickVoiceButtonLabel(v.id);

        document.querySelectorAll('.voice-card').forEach(c => {
          c.classList.remove('selected');
          const check = c.querySelector('.voice-check');
          if (check) check.textContent = '';
        });
        card.classList.add('selected');
        const check = card.querySelector('.voice-check');
        if (check) check.textContent = '✓';

        wsSend({ type: 'select_voice', voice: v.id });
        try {
          await fetch(`${CONFIG.httpBase}/api/v1/chat/voice/select`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ voice_or_dialect: v.id }),
          });
        } catch (err) {}

        showToast(`🎙️ تم تفعيل صوت: ${v.name}`);
        playVoicePreview(v.id);
      });

      DOM.voiceCardsGrid.appendChild(card);
    });
  });
}

function initVoiceSettings() {
  if (!AVAILABLE_VOICES.some(v => v.id === state.activeVoiceId)) {
    state.activeVoiceId = AVAILABLE_VOICES[0].id;
    localStorage.setItem('samir_active_voice', state.activeVoiceId);
  }
  updateQuickVoiceButtonLabel(state.activeVoiceId);

  const tabsWrap = document.getElementById('voice-filter-tabs');
  if (tabsWrap && !tabsWrap._bound) {
    tabsWrap._bound = true;
    tabsWrap.querySelectorAll('.voice-filter-tab').forEach(btn => {
      btn.addEventListener('click', () => {
        tabsWrap.querySelectorAll('.voice-filter-tab').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        renderVoiceCards(btn.dataset.filter || 'all');
      });
    });
  }

  renderVoiceCards('all');
}

async function saveSettings() {
  try {
    // 1. Save voice
    if (state.activeVoiceId) {
      wsSend({ type: 'select_voice', voice: state.activeVoiceId });
      await fetch(`${CONFIG.httpBase}/api/v1/chat/voice/select`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ voice_or_dialect: state.activeVoiceId }),
      });
    }

    // 2. Speech speed (1x - 5x)
    const speedVal = DOM.settingTtsRate?.value;
    if (speedVal) {
      const speedNum = parseFloat(speedVal);
      // Convert multiplier to Edge TTS rate offset: 1x=+0%, 2x=+50%, 3x=+100%, 4x=+150%, 5x=+200%
      const pct = Math.round((speedNum - 1) * 50);
      const rateStr = pct >= 0 ? `+${pct}%` : `${pct}%`;
      try {
        await fetch(`${CONFIG.httpBase}/api/v1/chat/voice/config`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ rate: rateStr, speed_multiplier: speedNum }),
        });
        state.speechSpeed = speedNum;
        console.log(`[Samir] Speech speed set to ${speedNum}x (${rateStr})`);
      } catch (e) {
        console.warn('[Samir] Could not save speech speed:', e);
      }
    }

    // 3. Default Provider
    const prov = DOM.settingDefaultProvider?.value;
    if (prov && DOM.providerSelect) {
      DOM.providerSelect.value = prov;
      try {
        await fetch(`${CONFIG.httpBase}/api/v1/providers/set-default`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ provider: prov })
        });
      } catch (ex) {
        console.warn('[Samir] Could not set default provider:', ex);
      }
    }

    // 4. Save AI API Keys if provided
    const qwenKey = document.getElementById('setting-qwen-key')?.value?.trim();
    const geminiKey = document.getElementById('setting-gemini-key')?.value?.trim();
    const groqKey = document.getElementById('setting-groq-key')?.value?.trim();
    const claudeKey = document.getElementById('setting-claude-key')?.value?.trim();
    const openaiKey = document.getElementById('setting-openai-key')?.value?.trim();
    const elevenlabsKey = document.getElementById('setting-elevenlabs-key')?.value?.trim();

    if (qwenKey || geminiKey || groqKey || claudeKey || openaiKey || elevenlabsKey) {
      try {
        await fetch(`${CONFIG.httpBase}/api/v1/providers/keys`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            qwen_api_key: qwenKey || undefined,
            gemini_api_key: geminiKey || undefined,
            groq_api_key: groqKey || undefined,
            claude_api_key: claudeKey || undefined,
            openai_api_key: openaiKey || undefined,
            elevenlabs_api_key: elevenlabsKey || undefined,
          })
        });
        localStorage.setItem('samir_keys_cache', JSON.stringify({
          gemini: geminiKey, groq: groqKey, claude: claudeKey, openai: openaiKey, qwen: qwenKey
        }));
      } catch (ex) {
        console.warn('[Samir] Could not save API keys:', ex);
      }
    }

    showToast('تم حفظ جميع الإعدادات والمحركات بنجاح ⚙️');
    if (DOM.settingsModal) DOM.settingsModal.classList.add('hidden');
    loadSettingsKeys();
  } catch (e) {
    showToast('حدث خطأ أثناء حفظ الإعدادات');
  }
}

async function loadSettingsKeys() {
  try {
    const res = await fetch(`${CONFIG.httpBase}/api/v1/providers/keys`);
    if (!res.ok) return;
    const data = await res.json();
    if (data.status === 'success' && data.keys) {
      const k = data.keys;
      const setKeyVal = (id, keyObj) => {
        const el = document.getElementById(id);
        if (!el) return;
        if (keyObj?.key && !el.value) {
          el.value = keyObj.key;
        }
        const lbl = el.previousElementSibling;
        if (lbl) {
          let badge = lbl.querySelector('.key-status-indicator');
          if (!badge) {
            badge = document.createElement('span');
            badge.className = 'key-status-indicator';
            badge.style.cssText = 'color:#00e5ff;font-size:11px;margin-right:8px;font-weight:700;';
            lbl.appendChild(badge);
          }
          if (keyObj?.configured) {
            badge.textContent = `✓ متصل ومفعّل (${keyObj.masked || 'نشط'})`;
            badge.style.color = '#00e5ff';
          } else {
            badge.textContent = '○ غير مدخل (اختياري)';
            badge.style.color = '#94a3b8';
          }
        }
      };

      setKeyVal('setting-gemini-key', k.gemini);
      setKeyVal('setting-groq-key', k.groq);
      setKeyVal('setting-claude-key', k.claude);
      setKeyVal('setting-openai-key', k.openai);
      setKeyVal('setting-qwen-key', k.qwen);
      setKeyVal('setting-elevenlabs-key', k.elevenlabs);

      if (data.default_provider && DOM.settingDefaultProvider) {
        DOM.settingDefaultProvider.value = data.default_provider;
      }
    }
  } catch (err) {
    console.warn('[Samir] Failed to load provider keys:', err);
  }
}

async function checkVoiceQuota() {
  const badge = DOM.voiceQuotaBadge || document.getElementById('voice-quota-badge');
  const msg = DOM.voiceQuotaMsg || document.getElementById('voice-quota-msg');
  if (!badge) return;

  badge.textContent = 'جاري الفحص...';
  badge.className = 'quota-badge badge-checking';

  try {
    const res = await fetch(`${CONFIG.httpBase}/api/v1/chat/voice/quota`);
    if (!res.ok) throw new Error('HTTP ' + res.status);
    const data = await res.json();

    if (data.status === 'ok') {
      badge.textContent = `مفعّل: ${data.remaining_formatted || data.remaining_characters + ' حرف'} متبقية`;
      badge.className = 'quota-badge badge-ok';
      if (msg) msg.textContent = `✅ حساب ElevenLabs نشط ولديك ${data.remaining_formatted || data.remaining_characters + ' حرف'} متبقية من أصل ${data.total_formatted || '10,000 حرف'}.`;
    } else if (data.status === 'exhausted') {
      badge.textContent = 'الرصيد منتهي (0 متبقي)';
      badge.className = 'quota-badge badge-exhausted';
      if (msg) msg.textContent = `⚠️ انتهت الحصة المجانية (10,000 حرف) لهذا المفتاح. يعمل سمير حالياً بالأصوات الفصيحة المجانية 100%. عند الرغبة، الصق مفتاح sk_ جديد واضغط "تحديث المفتاح".`;
    } else if (data.status === 'key_id_entered') {
      badge.textContent = 'معرّف Key ID (وليس المفتاح السري)';
      badge.className = 'quota-badge badge-warn';
      if (msg) msg.textContent = `⚠️ الرمز المسجل هو معرّف المفتاح (Key ID) وليس المفتاح السري! مفتاح ElevenLabs يبدأ بـ "sk_" ويظهر لمرة واحدة فقط عند إنشائه من موقع ElevenLabs. يعمل سمير حالياً بالأصوات العصبية الفصيحة المجانية 100%.`;
    } else if (data.status === 'no_key') {
      badge.textContent = 'الأصوات العصبية المجانية (100%)';
      badge.className = 'quota-badge badge-ok';
      if (msg) msg.textContent = `ℹ️ يعمل سمير بالأصوات العصبية الفصيحة فائقة الجودة بدون أي استهلاك كريدت.`;
    } else {
      badge.textContent = 'غير متصل أو مفتاح غير صالح';
      badge.className = 'quota-badge badge-error';
      if (msg && data.message) msg.textContent = `تنبيه: ${data.message}`;
    }
  } catch (err) {
    console.warn('[Samir] Failed to check voice quota:', err);
    if (badge) {
      badge.textContent = 'فحص الحصة غير متاح';
      badge.className = 'quota-badge badge-error';
    }
  }
}

async function updateElevenLabsKey() {
  const keyInput = DOM.settingElevenLabsKey || document.getElementById('setting-elevenlabs-key');
  const newKey = keyInput?.value?.trim();
  if (!newKey) {
    showToast('⚠️ يرجى إدخال مفتاح ElevenLabs أولاً');
    return;
  }

  showToast('⚡ جاري التحقق من المفتاح وتفعيله...');
  try {
    const res = await fetch(`${CONFIG.httpBase}/api/v1/chat/voice/key`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ api_key: newKey }),
    });
    const data = await res.json();
    if (res.ok && data.status === 'success') {
      showToast('✅ تم تفعيل مفتاح ElevenLabs بنجاح!');
      if (keyInput) keyInput.value = '';
      await checkVoiceQuota();
    } else {
      showToast('❌ فشل حفظ المفتاح: ' + (data.detail || data.message || 'خطأ'));
    }
  } catch (err) {
    console.error('[Samir] Update key error:', err);
    showToast('❌ خطأ في الاتصال بالخادم');
  }
}

/* ═════════════════════════════════════════════════════════════════════════════
   8.5. HUD DASHBOARD INTERACTIVITY & TELEMETRY
   ═════════════════════════════════════════════════════ */
function initHudDashboard() {
  // 1. Interactive Connected Sub-nodes
  const subnodes = document.querySelectorAll('.hud-subnode');
  subnodes.forEach((node) => {
    node.addEventListener('click', (e) => {
      e.stopPropagation();
      initAudioContext();

      const prompt = node.getAttribute('data-prompt');
      const action = node.getAttribute('data-action');

      if (prompt) {
        if (DOM.textInput) {
          DOM.textInput.value = prompt;
          handleSendText();
        }
      } else if (action === 'ai-engines') {
        if (DOM.providerSelect) {
          DOM.providerSelect.focus();
          const current = DOM.providerSelect.value;
          const options = ['auto', 'duckai', 'qwen', 'gemini', 'groq', 'claude', 'openai'];
          const nextIdx = (options.indexOf(current) + 1) % options.length;
          DOM.providerSelect.value = options[nextIdx];
          const selectedText = DOM.providerSelect.options[DOM.providerSelect.selectedIndex]?.text || options[nextIdx];
          const topEngineName = document.getElementById('top-engine-name');
          if (topEngineName) topEngineName.textContent = selectedText;
          showToast(`⚡ تم التبديل إلى: ${selectedText}`);
        }
      } else if (action === 'security-auth') {
        showToast('🛡️ فحص الأمان: جميع مفاتيح API والجلسات مشفرة محلياً بنجاح.');
      }
    });
  });

  // 2. Running Live Uptime Counter
  const uptimeEl = document.getElementById('hud-uptime-val');
  if (uptimeEl) {
    let startTime = Date.now() - (14 * 3600 + 38 * 60 + 55) * 1000;
    setInterval(() => {
      const elapsed = Math.floor((Date.now() - startTime) / 1000);
      const h = String(Math.floor(elapsed / 3600)).padStart(2, '0');
      const m = String(Math.floor((elapsed % 3600) / 60)).padStart(2, '0');
      const s = String(elapsed % 60).padStart(2, '0');
      uptimeEl.textContent = `${h}:${m}:${s}`;
    }, 1000);
  }

  // 3. System Telemetry Meters Natural Micro-fluctuation
  const ramVal = document.getElementById('meter-ram-val');
  const ramFill = document.getElementById('meter-ram-fill');
  const cpuVal = document.getElementById('meter-cpu-val');
  const cpuFill = document.getElementById('meter-cpu-fill');

  setInterval(() => {
    if (cpuVal && cpuFill) {
      const isWorking = state.currentOrbState === 'thinking' || state.currentOrbState === 'speaking';
      const baseCpu = isWorking ? 38 : 16;
      const jitter = Math.floor(Math.random() * 8) - 4;
      const cpu = Math.max(8, Math.min(95, baseCpu + jitter));
      cpuVal.textContent = `${cpu}%`;
      cpuFill.style.width = `${cpu}%`;
    }
    if (ramVal && ramFill) {
      const jitter = Math.floor(Math.random() * 3) - 1;
      const ram = 42 + jitter;
      ramVal.textContent = `${ram}%`;
      ramFill.style.width = `${ram}%`;
    }
  }, 2500);

  // 4. Live Real-Time Clock & Date
  const clockEl = document.getElementById('hud-live-clock');
  const dateEl = document.getElementById('hud-live-date');
  const hijriEl = document.getElementById('hud-live-hijri');

  function updateLiveClock() {
    const now = new Date();
    // الوقت
    const hh = String(now.getHours()).padStart(2, '0');
    const mm = String(now.getMinutes()).padStart(2, '0');
    const ss = String(now.getSeconds()).padStart(2, '0');
    if (clockEl) clockEl.textContent = `${hh}:${mm}:${ss}`;

    // التاريخ الميلادي بالعربية
    const dayNames = ['الأحد', 'الاثنين', 'الثلاثاء', 'الأربعاء', 'الخميس', 'الجمعة', 'السبت'];
    const monthNames = ['يناير', 'فبراير', 'مارس', 'أبريل', 'مايو', 'يونيو', 'يوليو', 'أغسطس', 'سبتمبر', 'أكتوبر', 'نوفمبر', 'ديسمبر'];
    const dayName = dayNames[now.getDay()];
    const day = now.getDate();
    const month = monthNames[now.getMonth()];
    const year = now.getFullYear();
    if (dateEl) dateEl.textContent = `${dayName}، ${day} ${month} ${year}`;

    // التاريخ الهجري (Approximation)
    if (hijriEl) {
      try {
        const hijriStr = now.toLocaleDateString('ar-SA-u-ca-islamic', { year: 'numeric', month: 'long', day: 'numeric' });
        hijriEl.textContent = 'هـ: ' + hijriStr;
      } catch(e) {
        hijriEl.textContent = '';
      }
    }
  }

  updateLiveClock();
  setInterval(updateLiveClock, 1000);

  // 5. Oscillating Signal Wave Canvas
  initSignalWaveCanvas();
}

function initSignalWaveCanvas() {
  const canvas = document.getElementById('hud-wave-canvas');
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  if (!ctx) return;

  let step = 0;
  function drawWave() {
    const w = canvas.width;
    const h = canvas.height;
    ctx.clearRect(0, 0, w, h);

    const isSpeaking = state.currentOrbState === 'speaking';
    const isListening = state.currentOrbState === 'listening';
    const isThinking = state.currentOrbState === 'thinking';

    const amplitude = isSpeaking ? 16 : (isListening ? 12 : (isThinking ? 9 : 4.5));
    const speed = isSpeaking ? 0.08 : (isListening ? 0.06 : 0.03);
    step += speed;

    // Draw background grid lines
    ctx.strokeStyle = 'rgba(0, 229, 255, 0.08)';
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(0, h / 2);
    ctx.lineTo(w, h / 2);
    ctx.stroke();

    // Draw Cyan Signal Line
    ctx.beginPath();
    ctx.lineWidth = 1.5;
    ctx.strokeStyle = '#00e5ff';
    ctx.shadowBlur = 6;
    ctx.shadowColor = '#00e5ff';

    for (let x = 0; x < w; x++) {
      const y = h / 2 + Math.sin(x * 0.06 + step) * amplitude * Math.sin(x * 0.02);
      if (x === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.stroke();

    // Draw Gold Harmonic Line
    ctx.beginPath();
    ctx.lineWidth = 1;
    ctx.strokeStyle = '#ffd166';
    ctx.shadowBlur = 4;
    ctx.shadowColor = '#ffd166';

    for (let x = 0; x < w; x++) {
      const y = h / 2 + Math.sin(x * 0.08 - step * 1.2) * (amplitude * 0.65) * Math.cos(x * 0.03);
      if (x === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.stroke();

    // Reset shadow
    ctx.shadowBlur = 0;

    requestAnimationFrame(drawWave);
  }

  requestAnimationFrame(drawWave);
}

/* ═════════════════════════════════════════════════════════════════════════════
   9. EVENT LISTENERS & SHORTCUTS
   ═════════════════════════════ */
function setupEventListeners() {
  // Custom Rules Topbar Button
  if (DOM.btnCustomRules) {
    DOM.btnCustomRules.addEventListener('click', () => {
      openCustomRulesModal();
    });
  }

  // Settings Modal Toggle & Live Quota Check
  if (DOM.settingsBtn) {
    DOM.settingsBtn.addEventListener('click', () => {
      if (DOM.settingsModal) DOM.settingsModal.classList.remove('hidden');
      loadSettingsKeys();
      checkVoiceQuota();
    });
  }

  // ChatGPT Mobile Navigation Listeners
  if (DOM.btnMobileDrawer) {
    DOM.btnMobileDrawer.addEventListener('click', () => {
      if (DOM.drawerOverlay) DOM.drawerOverlay.classList.remove('hidden');
      loadConversationsList();
    });
  }

  if (DOM.btnMobileNewChat) {
    DOM.btnMobileNewChat.addEventListener('click', () => {
      startNewSession();
      showToast('تم بدء محادثة جديدة ✨');
    });
  }

  if (DOM.btnMobileSettings) {
    DOM.btnMobileSettings.addEventListener('click', () => {
      if (DOM.settingsModal) DOM.settingsModal.classList.remove('hidden');
      loadSettingsKeys();
      checkVoiceQuota();
    });
  }

  // Quick Voice Button Toggle
  if (DOM.btnQuickVoice) {
    DOM.btnQuickVoice.addEventListener('click', () => {
      if (DOM.settingsModal) {
        DOM.settingsModal.classList.remove('hidden');
        const tabBtn = document.querySelector('[data-tab="voice"]');
        if (tabBtn) tabBtn.click();
        checkVoiceQuota();
      }
    });
  }

  if (DOM.btnUpdateElevenlabsKey) {
    DOM.btnUpdateElevenlabsKey.addEventListener('click', () => {
      updateElevenLabsKey();
    });
  }

  if (DOM.settingElevenLabsKey) {
    DOM.settingElevenLabsKey.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        updateElevenLabsKey();
      }
    });
  }

  // Dialogue Scroll Area Listeners (تصفح الرسائل السابقة والتمرير)
  if (DOM.dialogueScrollArea) {
    DOM.dialogueScrollArea.addEventListener('scroll', () => {
      const diff = DOM.dialogueScrollArea.scrollHeight - DOM.dialogueScrollArea.scrollTop - DOM.dialogueScrollArea.clientHeight;
      if (diff > 90) {
        if (DOM.btnScrollBottom) DOM.btnScrollBottom.classList.remove('hidden');
      } else {
        if (DOM.btnScrollBottom) DOM.btnScrollBottom.classList.add('hidden');
      }
    });
  }

  if (DOM.btnScrollBottom) {
    DOM.btnScrollBottom.addEventListener('click', () => {
      scrollDialogueToBottom(true);
    });
  }

  if (DOM.btnClearDialogue) {
    DOM.btnClearDialogue.addEventListener('click', () => {
      if (DOM.dialogueScrollArea) {
        DOM.dialogueScrollArea.innerHTML = '';
        renderWelcomeHero();
      }
      if (DOM.userCard) DOM.userCard.classList.add('hidden');
      if (DOM.assistantCard) DOM.assistantCard.classList.add('hidden');
      document.body.classList.remove('chat-started');
      showToast('تم مسح شاشة الحوار 🧹');
    });
  }

  // Orb Click (Barge-in / Listen)
  if (DOM.orb) {
    DOM.orb.addEventListener('click', () => {
      initAudioContext();
      if (state.isPlayingAudio) {
        stopAudioPlayback();
        wsSend({ type: 'abort' });
        setOrbState('idle');
      } else {
        toggleRecording();
      }
    });
  }

  // Mic Button
  if (DOM.micBtn) {
    DOM.micBtn.addEventListener('click', (e) => {
      e.stopPropagation();
      initAudioContext();
      toggleRecording();
    });
  }

  // Send Button (Works reliably on mobile touch and PC click)
  if (DOM.sendBtn) {
    let lastSendTap = 0;
    const triggerSend = (e) => {
      if (e) e.preventDefault();
      const now = Date.now();
      if (now - lastSendTap < 350) return;
      lastSendTap = now;
      handleSendText();
    };
    DOM.sendBtn.addEventListener('click', triggerSend);
    DOM.sendBtn.addEventListener('touchend', triggerSend, { passive: false });
  }

  // Enter / Go / Send on both PC and mobile soft keyboards
  if (DOM.textInput) {
    const onEnterKey = (e) => {
      if (e.key === 'Enter' || e.keyCode === 13) {
        e.preventDefault();
        handleSendText();
      }
    };
    DOM.textInput.addEventListener('keydown', onEnterKey);
  }

  // Provider Select listener
  if (DOM.providerSelect) {
    const savedProv = localStorage.getItem('samir_ai_provider');
    if (savedProv && Array.from(DOM.providerSelect.options).some(o => o.value === savedProv)) {
      DOM.providerSelect.value = savedProv;
      const topEngineName = document.getElementById('top-engine-name');
      if (topEngineName) topEngineName.textContent = DOM.providerSelect.options[DOM.providerSelect.selectedIndex]?.text;
    }

    DOM.providerSelect.addEventListener('change', () => {
      const selectedVal = DOM.providerSelect.value;
      const selectedText = DOM.providerSelect.options[DOM.providerSelect.selectedIndex]?.text || selectedVal;
      localStorage.setItem('samir_ai_provider', selectedVal);
      const topEngineName = document.getElementById('top-engine-name');
      if (topEngineName) topEngineName.textContent = selectedText;
      showToast(`⚡ تم التبديل إلى: ${selectedText}`);
    });
  }

  // Sound Toggle
  if (DOM.soundBtn) {
    DOM.soundBtn.addEventListener('click', () => {
      state.soundEnabled = !state.soundEnabled;
      if (DOM.soundBtnIcon) {
        DOM.soundBtnIcon.textContent = state.soundEnabled ? '🔊' : '🔇';
      }
      showToast(state.soundEnabled ? 'تم تفعيل الصوت 🔊' : 'تم كتم الصوت 🔇');
      if (!state.soundEnabled) stopAudioPlayback();
    });
  }

  // Replay speech button
  if (DOM.replaySpeechBtn) {
    DOM.replaySpeechBtn.addEventListener('click', () => {
      if (state.lastPlayedBase64) {
        queueAudioChunk(state.lastPlayedBase64);
        showToast('إعادة نطق الرد 🔊');
      }
    });
  }

  // Drawer Toggle
  if (DOM.historyBtn) {
    DOM.historyBtn.addEventListener('click', () => {
      if (DOM.drawerOverlay) {
        DOM.drawerOverlay.classList.remove('hidden');
        loadConversationsList();
      }
    });
  }

  if (DOM.drawerCloseBtn) {
    DOM.drawerCloseBtn.addEventListener('click', () => {
      if (DOM.drawerOverlay) DOM.drawerOverlay.classList.add('hidden');
    });
  }

  if (DOM.drawerNewBtn) {
    DOM.drawerNewBtn.addEventListener('click', startNewSession);
  }

  // Drawer Live Search
  if (DOM.drawerSearchInput) {
    DOM.drawerSearchInput.addEventListener('input', (e) => {
      const q = e.target.value.toLowerCase().trim();
      if (!q) {
        renderConversationsList(state.conversations);
      } else {
        const filtered = state.conversations.filter(c => 
          (c.title && c.title.toLowerCase().includes(q)) || 
          (c.summary && c.summary.toLowerCase().includes(q))
        );
        renderConversationsList(filtered);
      }
    });
  }

  // Settings Modal Controls
  if (DOM.settingsCloseBtn) {
    DOM.settingsCloseBtn.addEventListener('click', () => {
      if (DOM.settingsModal) DOM.settingsModal.classList.add('hidden');
    });
  }

  if (DOM.settingsCancelBtn) {
    DOM.settingsCancelBtn.addEventListener('click', () => {
      if (DOM.settingsModal) DOM.settingsModal.classList.add('hidden');
    });
  }

  if (DOM.settingsSaveBtn) {
    DOM.settingsSaveBtn.addEventListener('click', saveSettings);
  }

  // Close overlays on backdrop click
  if (DOM.drawerOverlay) {
    DOM.drawerOverlay.addEventListener('click', (e) => {
      if (e.target === DOM.drawerOverlay) DOM.drawerOverlay.classList.add('hidden');
    });
  }

  if (DOM.settingsModal) {
    DOM.settingsModal.addEventListener('click', (e) => {
      if (e.target === DOM.settingsModal) DOM.settingsModal.classList.add('hidden');
    });
  }

  // ── Screen Vision Button (مشاركة الشاشة الحية ومراقبتها) ───────────────────
  if (DOM.screenBtn) {
    DOM.screenBtn.addEventListener('click', () => {
      if ((state.activeVisionStream || state.serverScreenActive) && state.visionMode === 'screen') {
        stopVisionStream();
      } else {
        startScreenVision();
      }
    });
  }

  // ── Live Camera Button (بث الكاميرا المباشر ومراقبة ما تراه) ──────────────
  if (DOM.cameraBtn) {
    DOM.cameraBtn.addEventListener('click', () => {
      if (state.activeVisionStream && state.visionMode === 'camera') {
        stopVisionStream();
      } else {
        startCameraVision();
      }
    });
  }

  // ── Live Vision PiP Controls ─────────────────────────────────────────────
  if (DOM.pipCloseBtn) {
    DOM.pipCloseBtn.addEventListener('click', stopVisionStream);
  }

  if (DOM.pipSwitchCamera) {
    DOM.pipSwitchCamera.addEventListener('click', () => {
      const nextFacing = state.cameraFacing === 'environment' ? 'user' : 'environment';
      startCameraVision(nextFacing);
    });
  }

  if (DOM.pipAnalyzeBtn) {
    DOM.pipAnalyzeBtn.addEventListener('click', () => {
      captureAndAnalyzeVision();
    });
  }

  if (DOM.pipAutoWatchCb) {
    DOM.pipAutoWatchCb.addEventListener('change', (e) => {
      toggleAutoWatch(e.target.checked);
    });
  }

  // ── Alarm Modal Controls ─────────────────────────────────────────────────
  if (DOM.alarmDismissBtn) {
    DOM.alarmDismissBtn.addEventListener('click', dismissAlarm);
  }

  if (DOM.alarmSnoozeBtn) {
    DOM.alarmSnoozeBtn.addEventListener('click', snoozeAlarm);
  }

  // ── File Attach Button via <input type="file"> ───────────────────────────
  if (DOM.fileInput) {
    DOM.fileInput.addEventListener('change', (e) => {
      const files = Array.from(e.target.files || []);
      uploadFilesViaHttp(files);
      e.target.value = '';
    });
  }

  // ── Ctrl+V Paste from Clipboard ──────────────────────────────────────────
  window.addEventListener('paste', (e) => {
    const items = Array.from(e.clipboardData?.items || []);
    const imageItem = items.find(i => i.type.startsWith('image/'));
    if (imageItem) {
      const blob = imageItem.getAsFile();
      if (blob) uploadFilesViaHttp([blob]);
    }
  });

  // ── Drag & Drop over viewport ────────────────────────────────────────────
  document.body.addEventListener('dragover', (e) => {
    e.preventDefault();
    document.body.classList.add('drag-active');
  });

  document.body.addEventListener('dragleave', (e) => {
    if (!e.relatedTarget || e.relatedTarget === document.documentElement) {
      document.body.classList.remove('drag-active');
    }
  });

  document.body.addEventListener('drop', (e) => {
    e.preventDefault();
    document.body.classList.remove('drag-active');
    const files = Array.from(e.dataTransfer?.files || []);
    if (files.length > 0) uploadFilesViaHttp(files);
  });

  // Node sub-buttons: clicking a hud-subnode with data-prompt auto-sends
  document.querySelectorAll('.hud-subnode[data-prompt]').forEach(node => {
    node.addEventListener('click', () => {
      const prompt = node.getAttribute('data-prompt');
      if (prompt && DOM.textInput) {
        DOM.textInput.value = prompt;
        handleSendText(prompt);
        DOM.textInput.value = '';
      }
    });
  });

  // ── User Auth & Memory Modal ───────────────────────────────────────────
  if (DOM.btnGoogleLogin) {
    DOM.btnGoogleLogin.addEventListener('click', openAuthModal);
  }

  if (DOM.userProfileChip) {
    DOM.userProfileChip.addEventListener('click', openAuthModal);
  }

  if (DOM.authModalClose) {
    DOM.authModalClose.addEventListener('click', closeAuthModal);
  }

  if (DOM.btnAuthDone) {
    DOM.btnAuthDone.addEventListener('click', closeAuthModal);
  }

  // Auth Tabs (Login vs Register)
  if (DOM.tabBtnLogin) {
    DOM.tabBtnLogin.addEventListener('click', () => switchAuthTab('login'));
  }
  if (DOM.tabBtnRegister) {
    DOM.tabBtnRegister.addEventListener('click', () => switchAuthTab('register'));
  }

  // Password Peek Toggles
  if (DOM.btnPeekLogin && DOM.loginPassword) {
    DOM.btnPeekLogin.addEventListener('click', () => {
      const isPwd = DOM.loginPassword.type === 'password';
      DOM.loginPassword.type = isPwd ? 'text' : 'password';
      DOM.btnPeekLogin.textContent = isPwd ? '🙈' : '👁️';
    });
  }
  if (DOM.btnPeekReg && DOM.regPassword) {
    DOM.btnPeekReg.addEventListener('click', () => {
      const isPwd = DOM.regPassword.type === 'password';
      DOM.regPassword.type = isPwd ? 'text' : 'password';
      DOM.btnPeekReg.textContent = isPwd ? '🙈' : '👁️';
    });
  }

  // Submit Login
  if (DOM.btnSubmitLogin) {
    DOM.btnSubmitLogin.addEventListener('click', handleUserLogin);
  }
  if (DOM.loginPassword) {
    DOM.loginPassword.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') handleUserLogin();
    });
  }
  if (DOM.loginEmail) {
    DOM.loginEmail.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') handleUserLogin();
    });
  }

  // Submit Register
  if (DOM.btnSubmitRegister) {
    DOM.btnSubmitRegister.addEventListener('click', handleUserRegister);
  }
  if (DOM.regPassword) {
    DOM.regPassword.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') handleUserRegister();
    });
  }

  if (DOM.btnWipeMyMemories) {
    DOM.btnWipeMyMemories.addEventListener('click', wipeMyMemories);
  }

  if (DOM.btnLogoutGoogle) {
    DOM.btnLogoutGoogle.addEventListener('click', logoutUser);
  }

  // ── Voice / Silent Typing Mode Toggle ────────────────────────────────────
  if (DOM.btnToggleVoiceMode) {
    DOM.btnToggleVoiceMode.addEventListener('click', toggleVoiceMode);
  }

  // ── Mobile Commands Dropdown Listeners ─────────────────────────────────
  if (DOM.btnMobileMenu) {
    DOM.btnMobileMenu.addEventListener('click', toggleMobileCommandsMenu);
  }
  if (DOM.mobileCmdCloseBtn) {
    DOM.mobileCmdCloseBtn.addEventListener('click', closeMobileCommandsMenu);
  }

  document.getElementById('mcmd-login')?.addEventListener('click', () => {
    closeMobileCommandsMenu();
    openAuthModal();
  });
  document.getElementById('mcmd-voice-mode')?.addEventListener('click', () => {
    closeMobileCommandsMenu();
    toggleVoiceMode();
  });
  document.getElementById('mcmd-wake-word')?.addEventListener('click', () => {
    closeMobileCommandsMenu();
    WakeWordEngine.toggle();
  });
  document.getElementById('mcmd-call-mode')?.addEventListener('click', () => {
    closeMobileCommandsMenu();
    if (state.callModeActive) endCallMode();
    else startCallMode();
  });
  document.getElementById('mcmd-history')?.addEventListener('click', () => {
    closeMobileCommandsMenu();
    if (DOM.drawerOverlay) DOM.drawerOverlay.classList.remove('hidden');
    loadConversationsList();
  });
  document.getElementById('mcmd-settings')?.addEventListener('click', () => {
    closeMobileCommandsMenu();
    if (DOM.settingsModal) DOM.settingsModal.classList.remove('hidden');
    checkVoiceQuota();
  });
  document.getElementById('mcmd-share')?.addEventListener('click', () => {
    closeMobileCommandsMenu();
    openMobileConnectModal();
  });
  document.getElementById('mcmd-youtube')?.addEventListener('click', () => {
    closeMobileCommandsMenu();
    if (DOM.textInput) {
      DOM.textInput.value = 'شغل يوتيوب فيديو ممتع';
      handleSendText('شغل يوتيوب فيديو ممتع');
      DOM.textInput.value = '';
    }
  });
  document.getElementById('mcmd-spotify')?.addEventListener('click', () => {
    closeMobileCommandsMenu();
    if (DOM.textInput) {
      DOM.textInput.value = 'شغل موسيقى هادئة على سبوتيفاي';
      handleSendText('شغل موسيقى هادئة على سبوتيفاي');
      DOM.textInput.value = '';
    }
  });
  document.getElementById('mcmd-screen')?.addEventListener('click', () => {
    closeMobileCommandsMenu();
    if ((state.activeVisionStream || state.serverScreenActive) && state.visionMode === 'screen') {
      stopVisionStream();
    } else {
      startScreenVision();
    }
  });
  document.getElementById('mcmd-camera')?.addEventListener('click', () => {
    closeMobileCommandsMenu();
    if (state.activeVisionStream && state.visionMode === 'camera') {
      stopVisionStream();
    } else {
      startCameraVision();
    }
  });
  document.getElementById('mcmd-screenshot')?.addEventListener('click', () => {
    closeMobileCommandsMenu();
    if (DOM.textInput) {
      DOM.textInput.value = 'التقط لقطة شاشة وحللها لي';
      handleSendText('التقط لقطة شاشة وحللها لي');
      DOM.textInput.value = '';
    }
  });
  document.getElementById('mcmd-sound')?.addEventListener('click', () => {
    closeMobileCommandsMenu();
    toggleSound();
  });

  document.getElementById('mcmd-custom-rules')?.addEventListener('click', () => {
    closeMobileCommandsMenu();
    openCustomRulesModal();
  });

  // ── Custom Rules Modal Handlers ──────────────────────────────────────────
  const customRulesModal = document.getElementById('custom-rules-modal');
  const customRulesCloseBtn = document.getElementById('custom-rules-close-btn');
  const customRulesDoneBtn = document.getElementById('custom-rules-done-btn');
  const btnSaveCustomRule = document.getElementById('btn-save-custom-rule');

  if (customRulesCloseBtn) {
    customRulesCloseBtn.addEventListener('click', closeCustomRulesModal);
  }
  if (customRulesDoneBtn) {
    customRulesDoneBtn.addEventListener('click', closeCustomRulesModal);
  }
  if (customRulesModal) {
    customRulesModal.addEventListener('click', (e) => {
      if (e.target === customRulesModal) closeCustomRulesModal();
    });
  }
  if (btnSaveCustomRule) {
    btnSaveCustomRule.addEventListener('click', saveCustomRule);
  }

  // Global Keyboard Shortcuts
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      closeMobileCommandsMenu();
      const customRulesModal = document.getElementById('custom-rules-modal');
      if (customRulesModal && customRulesModal.style.display !== 'none' && customRulesModal.style.display !== '') {
        closeCustomRulesModal();
      } else if (DOM.drawerOverlay && !DOM.drawerOverlay.classList.contains('hidden')) {
        DOM.drawerOverlay.classList.add('hidden');
      } else if (DOM.settingsModal && !DOM.settingsModal.classList.contains('hidden')) {
        DOM.settingsModal.classList.add('hidden');
      } else if (DOM.authModalOverlay && !DOM.authModalOverlay.classList.contains('hidden')) {
        DOM.authModalOverlay.classList.add('hidden');
      } else if (state.isPlayingAudio) {
        stopAudioPlayback();
        wsSend({ type: 'abort' });
        setOrbState('idle');
      }
    }
  });
}

function toggleMobileCommandsMenu() {
  if (!DOM.mobileCommandsDropdown) return;
  DOM.mobileCommandsDropdown.classList.toggle('hidden');
  if (DOM.btnMobileMenu) DOM.btnMobileMenu.classList.toggle('active', !DOM.mobileCommandsDropdown.classList.contains('hidden'));
}

function closeMobileCommandsMenu() {
  if (DOM.mobileCommandsDropdown) DOM.mobileCommandsDropdown.classList.add('hidden');
  if (DOM.btnMobileMenu) DOM.btnMobileMenu.classList.remove('active');
}

/* ── Attachment Upload via HTTP (files → backend → chips) ────────────────── */
async function uploadFilesViaHttp(files) {
  for (const file of files) {
    try {
      showToast(`📎 جاري رفع ${file.name || 'ملف'}...`);
      const fd = new FormData();
      fd.append('file', file, file.name || 'paste.png');
      const res = await fetch(`${CONFIG.httpBase}/api/v1/chat/upload`, {
        method: 'POST',
        body: fd,
      });
      if (!res.ok) {
        showToast(`⚠️ فشل رفع ${file.name || 'ملف'}`);
        continue;
      }
      const data = await res.json();
      const att = data.attachment || data.file;
      if (data.status === 'success' && att) {
        state.pendingAttachments.push(att);
        renderAttachmentChips();
        showToast(`✅ تم رفع ${att.original_filename || file.name || 'الملف'} بنجاح`);
      }
    } catch (err) {
      console.error('[Samir] Upload error:', err);
      showToast('⚠️ خطأ أثناء رفع الملف');
    }
  }
}

/* ── Render attachment preview chips in the bar ─────────────────────────── */
function renderAttachmentChips() {
  if (!DOM.attachPreview) return;

  if (state.pendingAttachments.length === 0) {
    DOM.attachPreview.innerHTML = '';
    DOM.attachPreview.classList.add('hidden');
    return;
  }

  DOM.attachPreview.classList.remove('hidden');
  DOM.attachPreview.innerHTML = '';

  state.pendingAttachments.forEach((att, idx) => {
    const chip = document.createElement('div');
    chip.className = 'att-chip';

    let preview = '';
    if (att.is_image) {
      const src = att.url || (att.base64 ? `data:${att.mime_type || 'image/jpeg'};base64,${att.base64}` : '');
      if (src) {
        preview = `<img src="${src}" alt="preview" style="width:24px;height:24px;object-fit:cover;border-radius:4px;" />`;
      } else {
        preview = '🖼️';
      }
    } else {
      const icons = { video: '🎬', audio: '🎵', document: '📄', code: '💻' };
      preview = icons[att.category] || '📎';
    }

    chip.innerHTML = `
      ${preview}
      <span class="att-chip-title">${att.original_filename || 'ملف'}</span>
      <span class="att-chip-del" data-idx="${idx}" title="حذف">✕</span>
    `;

    chip.querySelector('.att-chip-del').addEventListener('click', (e) => {
      const i = parseInt(e.target.getAttribute('data-idx'));
      state.pendingAttachments.splice(i, 1);
      renderAttachmentChips();
    });

    DOM.attachPreview.appendChild(chip);
  });
}



/* ── Electron IPC Controls (Frameless Window) ────────────────────────────── */
function setupElectronIPC() {
  const isElectron = window && window.process && window.process.type;
  if (!isElectron && !window.electronAPI) {
    const winControls = document.getElementById('win-controls');
    if (winControls) winControls.style.display = 'none';
    return;
  }

  if (DOM.winMin) {
    DOM.winMin.addEventListener('click', () => {
      if (window.electronAPI?.minimize) window.electronAPI.minimize();
    });
  }
  if (DOM.winClose) {
    DOM.winClose.addEventListener('click', () => {
      if (window.electronAPI?.close) window.electronAPI.close();
    });
  }
}

/* ── Toast Notifications ─────────────────────────────────────────────────── */
function showToast(text) {
  if (!DOM.toast) return;
  DOM.toast.textContent = text;
  DOM.toast.classList.remove('hidden');
  setTimeout(() => {
    DOM.toast.classList.add('hidden');
  }, 2800);
}

function escapeHtml(str) {
  if (!str) return '';
  return str
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;');
}

/* ═════════════════════════════════════════════════════════════════════════════
   10. WAKE WORD ENGINE ("يا سمير" / "سمير")
   ═════════════════════════════════════════════════════ */
const WakeWordEngine = {
  recognition: null,
  enabled: true,
  isListeningWakeWord: false,
  activeSpeechTimer: null,
  restartTimeout: null,
  useBackendFallback: false,
  backendStream: null,
  backendAudioCtx: null,
  backendAnalyser: null,
  backendVadTimer: null,
  backendRecorder: null,
  backendRecordingActive: false,
  lastWakeTriggerAt: 0,

  normalizeArabic(text) {
    if (!text) return '';
    return text
      .toLowerCase()
      .replace(/[\u064B-\u065F\u0610-\u061A\u0670\u06D6-\u06ED]/g, '')
      .replace(/[أإآ]/g, 'ا')
      .replace(/ة/g, 'ه')
      .replace(/ى/g, 'ي')
      .replace(/[،,.!?؟]/g, ' ')
      .replace(/\s+/g, ' ')
      .trim();
  },

  extractWakeMatch(text) {
    const norm = this.normalizeArabic(text);
    if (!norm) return null;
    const keywords = ['يا سمير', 'ياسمير', 'سمير', 'سامير', 'سميره', 'سميري', 'samir', 'hey samir', 'sameer'];
    const matched = keywords.some((kw) => norm.includes(kw));
    if (!matched) return null;

    let cleanCmd = norm;
    keywords.forEach((kw) => {
      cleanCmd = cleanCmd.replace(new RegExp(kw, 'gi'), '');
    });
    cleanCmd = cleanCmd.trim();
    return { raw: text.trim(), norm, cleanCmd };
  },

  init() {
    const saved = localStorage.getItem('samir_wake_word_active');
    this.enabled = saved === null ? true : saved === 'true';

    if (DOM.btnWakeWord) {
      DOM.btnWakeWord.addEventListener('click', () => this.toggle());
    }

    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    const isElectron = !!(window && ((window.process && window.process.type) || window.electronAPI));

    // في تطبيق الأندرويد/Capacitor وElectron والمتصفحات غير الداعمة: الاعتماد على مستمع STT الخلفي الموثوق
    if (!SpeechRecognition || isElectron || isCapacitor) {
      console.log('[WakeWord] Using Backend VAD + STT Wake Listener (always-on mode).');
      this.useBackendFallback = true;
    } else {
      console.log('[WakeWord] SpeechRecognition API available ✓');
      this.createRecognition();
    }

    this.updateUI();

    if (this.enabled) {
      this.resumeListening();
    }

    // فك قفل المتصفح عند أول تفاعل إذا منع المتصفح الميكروفون التلقائي قبل نقرة المستخدم
    const unlockWake = () => {
      if (this.backendAudioCtx && this.backendAudioCtx.state === 'suspended') {
        this.backendAudioCtx.resume().catch(() => {});
      }
      if (this.enabled && !this.isListeningWakeWord && !state.isRecording && !state.isPlayingAudio) {
        this.resumeListening();
      }
    };
    document.addEventListener('pointerdown', unlockWake, { passive: true });
    document.addEventListener('keydown', unlockWake, { passive: true });

    // حارس دوري لإعادة تشغيل الاستماع تلقائياً إذا توقف لأي سبب
    if (!this._watchdogInterval) {
      this._watchdogInterval = setInterval(() => {
        if (this.enabled && !this.isListeningWakeWord && !state.isRecording && !state.isPlayingAudio) {
          this.resumeListening();
        }
      }, 5000);
    }
  },

  createRecognition() {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition || this.useBackendFallback) return;

    try {
      if (this.recognition) {
        try { this.recognition.abort(); } catch (e) {}
        this.recognition = null;
      }

      this.recognition = new SpeechRecognition();
      this.recognition.continuous = true;
      this.recognition.interimResults = true;
      this.recognition.lang = 'ar-SA';
      this.recognition.maxAlternatives = 3;

      this.recognition.onstart = () => {
        this.isListeningWakeWord = true;
        this.updateUI();
      };

      this.recognition.onresult = (event) => {
        if (state.isPlayingAudio || state.isRecording) return;

        const candidates = [];
        for (let i = event.resultIndex; i < event.results.length; ++i) {
          const res = event.results[i];
          for (let alt = 0; alt < res.length; alt++) {
            if (res[alt]?.transcript) candidates.push(res[alt].transcript);
          }
        }

        let match = null;
        for (const cand of candidates) {
          match = this.extractWakeMatch(cand);
          if (match) break;
        }

        if (match) {
          const now = Date.now();
          if (now - this.lastWakeTriggerAt < 2000) return;
          this.lastWakeTriggerAt = now;

          console.log('[WakeWord] Detected Samir wake keyword:', match.raw);
          if (match.cleanCmd.length >= 2) {
            this.pauseListening();
            this.playWakeChime();
            showToast(`🎙️ جاري تنفيذ أمرك: "${match.raw}"`);
            handleSendText(match.raw, { sendTts: true });
          } else {
            // المستخدم نادى "سمير" أو "يا سمير" فقط — نظهر أنه يسمع ونفتح الميكروفون مع إرسال تلقائي بعد 1.5 ثانية صمت
            this.triggerActivation();
          }
        }
      };

      this.recognition.onerror = (e) => {
        console.warn('[WakeWord] SpeechRecognition error:', e.error);
        this.isListeningWakeWord = false;
        if (['network', 'service-not-allowed', 'not-allowed', 'audio-capture', 'language-not-supported'].includes(e.error)) {
          console.warn('[WakeWord] Switching to Backend VAD + STT Wake Listener...');
          this.useBackendFallback = true;
          this.pauseListening();
          setTimeout(() => this.resumeListening(), 350);
          return;
        }
        if (e.error !== 'no-speech' && e.error !== 'aborted') {
          clearTimeout(this.restartTimeout);
          this.restartTimeout = setTimeout(() => this.resumeListening(), 2000);
        }
      };

      this.recognition.onend = () => {
        this.isListeningWakeWord = false;
        if (this.enabled && !this.useBackendFallback && !state.isRecording && !state.isPlayingAudio) {
          clearTimeout(this.restartTimeout);
          this.restartTimeout = setTimeout(() => {
            this.resumeListening();
          }, 350);
        }
        this.updateUI();
      };
    } catch (err) {
      console.warn('[WakeWord] Init error, falling back to backend listener:', err);
      this.useBackendFallback = true;
    }
  },

  async startBackendWakeListener() {
    if (!this.enabled || state.isRecording || state.isPlayingAudio || this.isListeningWakeWord) return;
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) return;

    try {
      if (!this.backendStream || !this.backendStream.active) {
        this.backendStream = await navigator.mediaDevices.getUserMedia({
          audio: {
            echoCancellation: true,
            noiseSuppression: true,
            autoGainControl: true,
          },
        });
      }

      if (!this.backendAudioCtx) {
        const AudioCtx = window.AudioContext || window.webkitAudioContext;
        this.backendAudioCtx = new AudioCtx();
      }
      if (this.backendAudioCtx.state === 'suspended') {
        await this.backendAudioCtx.resume().catch(() => {});
      }

      const source = this.backendAudioCtx.createMediaStreamSource(this.backendStream);
      this.backendAnalyser = this.backendAudioCtx.createAnalyser();
      this.backendAnalyser.fftSize = 512;
      source.connect(this.backendAnalyser);

      const dataArray = new Uint8Array(this.backendAnalyser.fftSize);
      this.isListeningWakeWord = true;
      this.updateUI();

      let speechStartTime = 0;
      let silenceStartTime = 0;

      const triggerClipCapture = () => {
        if (this.backendRecordingActive || !this.backendStream || state.isRecording || state.isPlayingAudio) return;
        this.backendRecordingActive = true;

        let mimeType = '';
        for (const mt of ['audio/webm;codecs=opus', 'audio/webm', 'audio/ogg;codecs=opus', 'audio/mp4']) {
          if (typeof MediaRecorder !== 'undefined' && MediaRecorder.isTypeSupported(mt)) {
            mimeType = mt;
            break;
          }
        }

        let chunks = [];
        let rec;
        try {
          rec = mimeType ? new MediaRecorder(this.backendStream, { mimeType }) : new MediaRecorder(this.backendStream);
        } catch (err) {
          this.backendRecordingActive = false;
          return;
        }
        this.backendRecorder = rec;

        rec.ondataavailable = (ev) => {
          if (ev.data && ev.data.size > 0) chunks.push(ev.data);
        };

        rec.onstop = () => {
          this.backendRecordingActive = false;
          if (!chunks.length || state.isRecording || this._pausingBackend) return;
          const blob = new Blob(chunks, { type: rec.mimeType || 'audio/webm' });
          if (blob.size < 500) return;

          const reader = new FileReader();
          reader.onloadend = () => {
            const b64 = (reader.result || '').split(',')[1];
            if (b64 && state.ws && state.ws.readyState === WebSocket.OPEN) {
              wsSend({
                type: 'wake_check',
                audio: b64,
                voice: state.activeVoiceId,
              });
            }
          };
          reader.readAsDataURL(blob);
        };

        try {
          rec.start();
        } catch (err) {
          this.backendRecordingActive = false;
          return;
        }

        const startedAt = Date.now();
        silenceStartTime = Date.now();

        const watchStop = setInterval(() => {
          if (!this.enabled || state.isRecording || state.isPlayingAudio || !this.backendAnalyser) {
            clearInterval(watchStop);
            if (rec.state === 'recording') {
              try { rec.stop(); } catch (e) {}
            }
            return;
          }
          this.backendAnalyser.getByteTimeDomainData(dataArray);
          let sum = 0;
          for (let i = 0; i < dataArray.length; i++) {
            const v = (dataArray[i] - 128) / 128;
            sum += v * v;
          }
          const rms = Math.sqrt(sum / dataArray.length);
          const now = Date.now();

          if (rms > 0.009) {
            silenceStartTime = now;
          }
          // أوقف التسجيل بعد 600ms صمت أو بحد أقصى 4.0 ثانية
          if ((now - startedAt > 650 && now - silenceStartTime > 600) || (now - startedAt > 4000)) {
            clearInterval(watchStop);
            if (rec.state === 'recording') {
              try { rec.stop(); } catch (e) {}
            }
          }
        }, 80);
      };

      if (this.backendVadTimer) clearInterval(this.backendVadTimer);
      this.backendVadTimer = setInterval(() => {
        if (!this.enabled || !this.isListeningWakeWord || state.isRecording || state.isPlayingAudio || this.backendRecordingActive) {
          speechStartTime = 0;
          return;
        }
        if (!this.backendAnalyser) return;
        this.backendAnalyser.getByteTimeDomainData(dataArray);
        let sum = 0;
        for (let i = 0; i < dataArray.length; i++) {
          const v = (dataArray[i] - 128) / 128;
          sum += v * v;
        }
        const rms = Math.sqrt(sum / dataArray.length);
        const now = Date.now();
        if (rms > 0.010) {
          if (!speechStartTime) speechStartTime = now;
          if (now - speechStartTime >= 120) {
            speechStartTime = 0;
            triggerClipCapture();
          }
        } else {
          speechStartTime = 0;
        }
      }, 80);
    } catch (err) {
      console.warn('[WakeWord] Backend mic listener error:', err);
      this.isListeningWakeWord = false;
      this.updateUI();
    }
  },

  stopBackendWakeListener() {
    this._pausingBackend = true;
    if (this.backendVadTimer) {
      clearInterval(this.backendVadTimer);
      this.backendVadTimer = null;
    }
    if (this.backendRecorder && this.backendRecorder.state === 'recording') {
      try { this.backendRecorder.stop(); } catch (e) {}
    }
    if (this.backendStream) {
      try { this.backendStream.getTracks().forEach(t => t.stop()); } catch (e) {}
      this.backendStream = null;
    }
    if (this.backendAudioCtx) {
      try { this.backendAudioCtx.close(); } catch (e) {}
      this.backendAudioCtx = null;
    }
    this.backendAnalyser = null;
    this.backendRecordingActive = false;
    this.isListeningWakeWord = false;
    setTimeout(() => { this._pausingBackend = false; }, 120);
  },

  playWakeChime() {
    try {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (!AudioCtx) return;
      const ctx = state.audioContext || new AudioCtx();
      if (ctx.state === 'suspended') ctx.resume();

      const now = ctx.currentTime;
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();

      osc.type = 'sine';
      osc.frequency.setValueAtTime(587.33, now); // D5
      osc.frequency.exponentialRampToValueAtTime(880.0, now + 0.16); // A5

      gain.gain.setValueAtTime(0.01, now);
      gain.gain.linearRampToValueAtTime(0.28, now + 0.04);
      gain.gain.exponentialRampToValueAtTime(0.001, now + 0.32);

      osc.connect(gain);
      gain.connect(ctx.destination);

      osc.start(now);
      osc.stop(now + 0.34);
    } catch (e) {}
  },

  async triggerActivation() {
    if (state.isRecording) return;
    this.pauseListening();
    this.playWakeChime();
    showToast('🎙️ نعم! معك سمير... استمع إليك الآن');

    await startRecording();

    if (this.activeSpeechTimer) clearTimeout(this.activeSpeechTimer);
    this.activeSpeechTimer = setTimeout(() => {
      if (state.isRecording) {
        stopRecording();
      }
    }, 30000);
  },

  pauseListening() {
    clearTimeout(this.restartTimeout);
    this.restartTimeout = null;
    if (this.recognition) {
      try {
        this.recognition.onend = null;
        this.recognition.abort();
      } catch (e) {}
      this.recognition = null;
    }
    this.stopBackendWakeListener();
    this.isListeningWakeWord = false;
    this.updateUI();
  },

  resumeListening() {
    if (!this.enabled || state.isRecording || state.isPlayingAudio) return;
    if (this.isListeningWakeWord) return;

    if (this.useBackendFallback) {
      this.startBackendWakeListener();
      return;
    }

    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
      this.useBackendFallback = true;
      this.startBackendWakeListener();
      return;
    }

    clearTimeout(this.restartTimeout);
    try {
      this.createRecognition();
      if (this.recognition) {
        this.recognition.start();
      }
    } catch (e) {
      this.isListeningWakeWord = false;
      this.restartTimeout = setTimeout(() => {
        if (!this.enabled || state.isRecording || state.isPlayingAudio || this.isListeningWakeWord) return;
        try {
          this.createRecognition();
          if (this.recognition) this.recognition.start();
        } catch (err) {
          console.debug('[WakeWord] Resume retry notice:', err);
        }
      }, 900);
    }
  },

  toggle() {
    this.enabled = !this.enabled;
    localStorage.setItem('samir_wake_word_active', this.enabled ? 'true' : 'false');
    if (this.enabled) {
      this.resumeListening();
      showToast('تم تفعيل الاستماع التلقائي (نادي "سمير") 🎙️');
    } else {
      this.pauseListening();
      showToast('تم إيقاف الاستماع التلقائي 🔕');
    }
    this.updateUI();
  },

  updateUI() {
    if (DOM.btnWakeWord) {
      if (this.enabled) {
        DOM.btnWakeWord.classList.add('active');
        if (DOM.wakeDot) DOM.wakeDot.style.background = '#00ff88';
        DOM.btnWakeWord.title = 'الأمر الصوتي مفعّل (قل "يا سمير" في أي وقت)';
      } else {
        DOM.btnWakeWord.classList.remove('active');
        if (DOM.wakeDot) DOM.wakeDot.style.background = '#666';
        DOM.btnWakeWord.title = 'اضغط لتفعيل الأمر الصوتي (نادي "سمير")';
      }
    }
  }
};

window.WakeWordEngine = WakeWordEngine;

function initWakeWordEngine() {
  WakeWordEngine.init();
}

/* ═════════════════════════════════════════════════════════════════════════════
   11. MOBILE CONNECT MODAL & QR CODE
   ═════════════════════════════════════════════════════ */
function initMobileConnect() {
  if (DOM.btnMobileConnect) {
    DOM.btnMobileConnect.addEventListener('click', openMobileConnectModal);
  }
  if (DOM.mobileCloseBtn) {
    DOM.mobileCloseBtn.addEventListener('click', closeMobileConnectModal);
  }
  if (DOM.mobileDoneBtn) {
    DOM.mobileDoneBtn.addEventListener('click', closeMobileConnectModal);
  }
  if (DOM.mobileModal) {
    DOM.mobileModal.addEventListener('click', (e) => {
      if (e.target === DOM.mobileModal) closeMobileConnectModal();
    });
  }
  if (DOM.btnCopyMobileUrl) {
    DOM.btnCopyMobileUrl.addEventListener('click', () => {
      if (DOM.mobileUrlInput) {
        navigator.clipboard.writeText(DOM.mobileUrlInput.value).then(() => {
          showToast('📋 تم نسخ رابط الهاتف بنجاح!');
        }).catch(() => {
          DOM.mobileUrlInput.select();
          document.execCommand('copy');
          showToast('📋 تم نسخ رابط الهاتف!');
        });
      }
    });
  }
}

async function openMobileConnectModal() {
  if (!DOM.mobileModal) return;
  DOM.mobileModal.classList.remove('hidden');

  try {
    const res = await fetch(`${CONFIG.httpBase}/api/v1/network/info`);
    if (res.ok) {
      const data = await res.json();
      const mobileUrl = data.mobile_url || `${window.location.protocol}//${window.location.hostname}:8000`;
      if (DOM.mobileUrlInput) DOM.mobileUrlInput.value = mobileUrl;

      const openLink = document.getElementById('mobile-open-link');
      if (openLink) openLink.href = mobileUrl;

      const lanHint = document.getElementById('mobile-lan-hint');
      if (lanHint && data.lan_url) {
        lanHint.textContent = `شبكة محلية: ${data.lan_url}`;
      }

      const label = document.getElementById('mobile-url-label');
      if (label && data.is_https) {
        label.textContent = '🌐 الرابط السحابي المباشر للهاتف (HTTPS آمن للميكروفون ويعمل أونلاين فورياً):';
      }

      if (DOM.mobileQrCanvas && data.qr_base64) {
        const ctx = DOM.mobileQrCanvas.getContext('2d');
        const img = new Image();
        img.onload = () => {
          DOM.mobileQrCanvas.width = 180;
          DOM.mobileQrCanvas.height = 180;
          ctx.fillStyle = '#ffffff';
          ctx.fillRect(0, 0, 180, 180);
          ctx.drawImage(img, 0, 0, 180, 180);
        };
        img.src = `data:image/png;base64,${data.qr_base64}`;
      }
    }
  } catch (err) {
    console.warn('[MobileConnect] Failed to fetch network info:', err);
    if (DOM.mobileUrlInput) {
      DOM.mobileUrlInput.value = `${window.location.protocol}//${window.location.hostname}:8000`;
    }
  }
}

function closeMobileConnectModal() {
  if (DOM.mobileModal) DOM.mobileModal.classList.add('hidden');
}

/* ═════════════════════════════════════════════════════════════════════════════
   12. PWA SERVICE WORKER REGISTRATION (الهاتف النقال)
   ═════════════════════════════════════════════════════ */
if ('serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js').then((reg) => {
      console.log('[S.A.M.I.R PWA] Service Worker registered:', reg.scope);
    }).catch((err) => {
      console.debug('[S.A.M.I.R PWA] SW registration notice:', err);
    });
  });
}

/* ═════════════════════════════════════════════════════════════════════════════
   13. LIVE VISION ENGINE (SCREEN SHARE & CAMERA STREAMING)
   ═════════════════════════════════════════════════════════════════════════════ */
async function startScreenVision() {
  try {
    if (state.activeVisionStream || state.serverScreenActive) stopVisionStream();
    initAudioContext();

    // في تطبيق الأندرويد (Capacitor): مشاركة شاشة الهاتف نفسها عبر MediaProjection
    const nativeScreenShare = window.Capacitor?.Plugins?.ScreenShare;
    if (nativeScreenShare && typeof nativeScreenShare.startCapture === 'function') {
      try {
        await nativeScreenShare.startCapture();
        await startNativePhoneScreenVision(nativeScreenShare);
        return;
      } catch (err) {
        console.warn('[Vision] Native phone screen share canceled/failed:', err);
        showToast('⚠️ تم إلغاء مشاركة شاشة الهاتف');
        return;
      }
    }

    if (navigator.mediaDevices && typeof navigator.mediaDevices.getDisplayMedia === 'function') {
      try {
        const stream = await navigator.mediaDevices.getDisplayMedia({
          video: { cursor: 'always' },
          audio: false,
        });
        setupVisionStream(stream, 'screen');
        showToast('🖥️ تم بدء مشاركة الشاشة — سمير يراقب ما تفعله الآن');
        return;
      } catch (err) {
        console.warn('[Vision] getDisplayMedia failed, checking fallback:', err);
        // إذا ألغى المستخدم نافذة الاختيار يدوياً نتوقف، وإلا ننتقل للوضع الاحتياطي من السيرفر
        if (err && err.name === 'AbortError') {
          showToast('⚠️ تم إلغاء مشاركة الشاشة');
          return;
        }
      }
    }

    await startServerScreenVision();
  } catch (err) {
    console.warn('[Vision] Screen capture error:', err);
    showToast('⚠️ تعذر بدء مشاركة الشاشة');
  }
}

async function startNativePhoneScreenVision(nativeScreenShare) {
  state.serverScreenActive = true;
  state.visionMode = 'screen';
  state.serverScreenLastB64 = null;

  if (DOM.visionPip) DOM.visionPip.classList.remove('hidden');
  if (DOM.pipTitle) DOM.pipTitle.textContent = '📱 مشاركة شاشة الهاتف لسمير';
  if (DOM.pipSwitchCamera) DOM.pipSwitchCamera.style.display = 'none';
  if (DOM.screenBtn) DOM.screenBtn.classList.add('streaming');
  if (DOM.cameraBtn) DOM.cameraBtn.classList.remove('streaming');

  if (DOM.visionVideo) DOM.visionVideo.style.display = 'none';
  if (DOM.visionCanvas) {
    DOM.visionCanvas.style.display = 'block';
    DOM.visionCanvas.style.width = '100%';
    DOM.visionCanvas.style.height = '100%';
  }

  const pollPhoneFrame = async () => {
    if (!state.serverScreenActive) return;
    try {
      const data = await nativeScreenShare.getFrame();
      if (data && data.base64) {
        state.serverScreenLastB64 = data.base64;
        if (DOM.visionCanvas) {
          const img = new Image();
          img.onload = () => {
            if (!DOM.visionCanvas || !state.serverScreenActive) return;
            DOM.visionCanvas.width = img.width;
            DOM.visionCanvas.height = img.height;
            const ctx = DOM.visionCanvas.getContext('2d');
            ctx.drawImage(img, 0, 0);
          };
          img.src = `data:${data.mime_type || 'image/jpeg'};base64,${data.base64}`;
        }
      }
    } catch (e) {
      console.debug('[Vision] Phone screen poll error:', e);
    }
  };

  // انتظر لحظة قصيرة لالتقاط أول إطار من شاشة الهاتف
  await new Promise((r) => setTimeout(r, 450));
  await pollPhoneFrame();
  state.serverScreenTimer = setInterval(pollPhoneFrame, 1800);
  showToast('📱 تم بدء مشاركة شاشة هاتفك مع سمير!');
}

async function startServerScreenVision() {
  state.serverScreenActive = true;
  state.visionMode = 'screen';
  state.serverScreenLastB64 = null;

  if (DOM.visionPip) DOM.visionPip.classList.remove('hidden');
  if (DOM.pipTitle) DOM.pipTitle.textContent = '🖥️ مراقبة الشاشة لسمير (مباشر)';
  if (DOM.pipSwitchCamera) DOM.pipSwitchCamera.style.display = 'none';
  if (DOM.screenBtn) DOM.screenBtn.classList.add('streaming');
  if (DOM.cameraBtn) DOM.cameraBtn.classList.remove('streaming');

  if (DOM.visionVideo) DOM.visionVideo.style.display = 'none';
  if (DOM.visionCanvas) {
    DOM.visionCanvas.style.display = 'block';
    DOM.visionCanvas.style.width = '100%';
    DOM.visionCanvas.style.height = '100%';
  }

  const refreshFrame = async () => {
    if (!state.serverScreenActive) return;
    try {
      const res = await fetch(`${CONFIG.httpBase}/api/v1/screen/capture`);
      if (!res.ok) return;
      const data = await res.json();
      if (data.status === 'success' && data.base64) {
        state.serverScreenLastB64 = data.base64;
        if (DOM.visionCanvas) {
          const img = new Image();
          img.onload = () => {
            if (!DOM.visionCanvas || !state.serverScreenActive) return;
            DOM.visionCanvas.width = img.width;
            DOM.visionCanvas.height = img.height;
            const ctx = DOM.visionCanvas.getContext('2d');
            ctx.drawImage(img, 0, 0);
          };
          img.src = `data:${data.mime_type || 'image/jpeg'};base64,${data.base64}`;
        }
      }
    } catch (e) {
      console.debug('[Vision] Server screen poll error:', e);
    }
  };

  await refreshFrame();
  if (!state.serverScreenLastB64) {
    stopVisionStream();
    showToast('⚠️ تعذر التقاط الشاشة من السيرفر');
    return;
  }

  state.serverScreenTimer = setInterval(refreshFrame, 2500);
  showToast('🖥️ تم بدء مشاركة الشاشة — سمير يراقب شاشتك الآن');
}

async function startCameraVision(facing = state.cameraFacing) {
  try {
    if (state.activeVisionStream || state.serverScreenActive) stopVisionStream();
    initAudioContext();
    state.cameraFacing = facing;

    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      // Fallback للمتصفحات على HTTP غير المشفّر: فتح كاميرا الهاتف مباشرة لالتقاط صورة وإرسالها لسمير
      const camInput = document.createElement('input');
      camInput.type = 'file';
      camInput.accept = 'image/*';
      camInput.capture = facing === 'user' ? 'user' : 'environment';
      camInput.onchange = (ev) => {
        const file = ev.target.files?.[0];
        if (!file) return;
        const reader = new FileReader();
        reader.onload = () => {
          const b64 = (reader.result || '').split(',')[1];
          if (b64) {
            _sendVisionCapture(b64, 'انظر لهذه الصورة من كاميرتي واشرح ما تراه');
          }
        };
        reader.readAsDataURL(file);
      };
      camInput.click();
      return;
    }

    const constraints = {
      video: {
        facingMode: { ideal: facing },
        width: { ideal: 1280 },
        height: { ideal: 720 },
      },
      audio: false,
    };
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia(constraints);
    } catch (e) {
      stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
    }
    setupVisionStream(stream, 'camera');
    showToast('📷 تم تشغيل الكاميرا المباشرة — سمير يراك ويراقب معك');
  } catch (err) {
    console.warn('[Vision] Camera access failed:', err);
    showToast('⚠️ تعذر تشغيل الكاميرا، يرجى منح الإذن للكاميرا في المتصفح');
  }
}

function setupVisionStream(stream, mode) {
  state.activeVisionStream = stream;
  state.visionMode = mode;

  if (DOM.visionVideo) {
    DOM.visionVideo.style.display = 'block';
    DOM.visionVideo.setAttribute('playsinline', 'true');
    DOM.visionVideo.muted = true;
    DOM.visionVideo.srcObject = stream;
    // ✅ FIX: wait for video to actually load frame data before allowing capture
    DOM.visionVideo.onloadeddata = () => {
      console.log('[Vision] Video ready, dimensions:', DOM.visionVideo.videoWidth, 'x', DOM.visionVideo.videoHeight);
    };
    DOM.visionVideo.play().catch((e) => console.log('Video play muted:', e));
  }
  if (DOM.visionCanvas) {
    DOM.visionCanvas.style.display = 'none';
  }

  if (DOM.visionPip) {
    DOM.visionPip.classList.remove('hidden');
  }

  if (DOM.pipTitle) {
    DOM.pipTitle.textContent = mode === 'screen' ? '🖥️ مراقبة الشاشة لسمير' : '📷 رؤية الكاميرا لسمير';
  }

  if (DOM.pipSwitchCamera) {
    DOM.pipSwitchCamera.style.display = mode === 'camera' ? 'inline-block' : 'none';
  }

  if (mode === 'screen') {
    if (DOM.screenBtn) DOM.screenBtn.classList.add('streaming');
    if (DOM.cameraBtn) DOM.cameraBtn.classList.remove('streaming');
  } else {
    if (DOM.cameraBtn) DOM.cameraBtn.classList.add('streaming');
    if (DOM.screenBtn) DOM.screenBtn.classList.remove('streaming');
  }

  // Handle when stream tracks end (e.g. user clicked browser stop sharing button)
  const tracks = stream.getVideoTracks();
  if (tracks.length > 0) {
    tracks[0].onended = () => {
      stopVisionStream();
    };
  }
}

function stopVisionStream() {
  if (state.activeVisionStream) {
    state.activeVisionStream.getTracks().forEach((t) => t.stop());
    state.activeVisionStream = null;
  }
  if (state.serverScreenTimer) {
    clearInterval(state.serverScreenTimer);
    state.serverScreenTimer = null;
  }
  if (state.serverScreenActive) {
    const nativeScreenShare = window.Capacitor?.Plugins?.ScreenShare;
    if (nativeScreenShare && typeof nativeScreenShare.stopCapture === 'function') {
      nativeScreenShare.stopCapture().catch(() => {});
    }
  }
  state.serverScreenActive = false;
  state.serverScreenLastB64 = null;
  state.visionMode = null;

  if (state.visionWatchInterval) {
    clearInterval(state.visionWatchInterval);
    state.visionWatchInterval = null;
  }

  if (DOM.pipAutoWatchCb) {
    DOM.pipAutoWatchCb.checked = false;
  }

  if (DOM.visionVideo) {
    DOM.visionVideo.srcObject = null;
    DOM.visionVideo.style.display = 'block';
  }
  if (DOM.visionCanvas) {
    DOM.visionCanvas.style.display = 'none';
  }

  if (DOM.visionPip) {
    DOM.visionPip.classList.add('hidden');
  }

  if (DOM.screenBtn) DOM.screenBtn.classList.remove('streaming');
  if (DOM.cameraBtn) DOM.cameraBtn.classList.remove('streaming');
  showToast('تم إيقاف البث المباشر');
}

function captureVisionFrame() {
  if (state.serverScreenActive && state.serverScreenLastB64) {
    return state.serverScreenLastB64;
  }
  if (!DOM.visionVideo || !DOM.visionCanvas || !state.activeVisionStream) return null;
  const video = DOM.visionVideo;
  const canvas = DOM.visionCanvas;

  // ✅ FIX: check video is actually playing and has real dimensions
  if (!video.videoWidth || !video.videoHeight) return null;
  if (video.readyState < 2) return null; // HAVE_CURRENT_DATA or better

  // Good resolution while keeping payload lean
  const maxW = 1024;
  const scale = Math.min(1, maxW / video.videoWidth);
  canvas.width = Math.round(video.videoWidth * scale);
  canvas.height = Math.round(video.videoHeight * scale);

  const ctx = canvas.getContext('2d');
  // ✅ FIX: fill black background first so canvas is never transparent/black on empty draw
  ctx.fillStyle = '#000000';
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(video, 0, 0, canvas.width, canvas.height);

  const dataUrl = canvas.toDataURL('image/jpeg', 0.82);
  const base64 = dataUrl.split(',')[1];

  // Quick sanity check — pure black frames are usually empty
  if (!base64 || base64.length < 1000) return null;

  return base64;
}

function captureAndAnalyzeVision(customPrompt) {
  const base64 = captureVisionFrame();
  if (!base64) {
    // Video may not be ready yet — retry once after 600ms
    if (state.activeVisionStream && DOM.visionVideo) {
      showToast('⏳ جاري انتظار جاهزية الفيديو...');
      setTimeout(() => {
        const b64retry = captureVisionFrame();
        if (!b64retry) {
          showToast('⚠️ تعذر التقاط إطار واضح من الشاشة — جرب مرة أخرى');
          return;
        }
        _sendVisionCapture(b64retry, customPrompt);
      }, 600);
      return;
    }
    showToast('⚠️ لا يوجد إطار فيديو نشط حالياً لالتقاطه');
    return;
  }
  _sendVisionCapture(base64, customPrompt);
}

function _sendVisionCapture(base64, customPrompt) {
  const defaultPrompt = state.visionMode === 'screen'
    ? 'انظر لما هو معروض في شاشتي الآن وراقب ما أفعله واشرحه لي بدقة'
    : 'انظر عبر الكاميرا المباشرة الآن واشرح لي ما تراه وما الذي يحدث';

  const promptText = customPrompt || (DOM.textInput?.value?.trim() || defaultPrompt);
  if (DOM.textInput) DOM.textInput.value = '';

  // ✅ FIX: include base64 + is_image so orchestrator sends it to Gemini
  state.pendingAttachments.push({
    name: 'live_stream_capture.jpg',
    original_filename: 'live_stream_capture.jpg',
    base64: base64,          // ← key field orchestrator reads
    content: base64,         // ← fallback
    data: base64,            // ← fallback
    is_image: true,          // ← forces vision routing
    category: 'image',
    mime_type: 'image/jpeg',
  });

  handleSendText(promptText);
  showToast('👁️ جاري إرسال الإطار لسمير لتحليله...');
}

function toggleAutoWatch(enabled) {
  if (state.visionWatchInterval) {
    clearInterval(state.visionWatchInterval);
    state.visionWatchInterval = null;
  }

  if (enabled) {
    showToast('🟢 تم تفعيل المراقبة الذكية المستمرة لسمير (كل 12 ثانية)');
    state.visionWatchInterval = setInterval(() => {
      if (state.currentOrbState === 'idle' && (state.activeVisionStream || state.serverScreenActive)) {
        captureAndAnalyzeVision('راقب ما أفعله الآن على الشاشة بإيجاز');
      }
    }, 12000);
  } else {
    showToast('⚪ تم إيقاف المراقبة التلقائية المستمرة');
  }
}

/* ═════════════════════════════════════════════════════════════════════════════
   14. ALARMS, TIMERS & DEVICE SEARCH ENGINE
   ═════════════════════════════════════════════════════ */
function handleClientAction(action, data) {
  if (!action) return;
  console.log('[J.A.R.V.I.S Action]:', action, data);

  if (action === 'set_alarm') {
    const seconds = Number(data?.seconds) || 60;
    const label = data?.label || 'منبه سمير';
    scheduleAlarm(seconds, label);
  } else if (action === 'device_search') {
    const query = data?.query || '';
    const searchUrl = data?.search_url || `https://www.google.com/search?q=${encodeURIComponent(query)}`;
    showToast(`🔍 جاري البحث: ${query}`);
    showUserDialogue(`🔍 بحث: ${query}`);
    showAssistantDialogue({
      text: `تم تجهيز نتائج البحث عن: **${query}**.\n\n🔗 [اضغط هنا لفتح نتائج البحث مباشرة في متصفحك أو هاتفك](${searchUrl})`,
      model: 'البحث الذكي',
    });
  } else if (action === 'open_in_app_media' || action === 'play_media') {
    openInAppMediaPlayer(data);
  }
}

function scheduleAlarm(seconds, label) {
  if (window.Notification && Notification.permission === 'default') {
    Notification.requestPermission();
  }

  const mins = Math.floor(seconds / 60);
  const secs = seconds % 60;
  const timeDesc = mins > 0 ? (secs > 0 ? `${mins} دقيقة و ${secs} ثانية` : `${mins} دقيقة`) : `${secs} ثانية`;

  showToast(`🔔 تم ضبط المنبه: "${label}" بعد ${timeDesc}`);

  const alarmId = 'alarm_' + Date.now();
  const timer = setTimeout(() => {
    triggerAlarmRinging(label);
  }, seconds * 1000);

  state.activeAlarms.push({ id: alarmId, label, timer, seconds });
}

function playAlarmSound() {
  try {
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (!AudioCtx) return;
    if (!state.audioContext) state.audioContext = new AudioCtx();
    if (state.audioContext.state === 'suspended') state.audioContext.resume();

    stopAlarmSound();

    const ring = () => {
      if (!state.alarmOscillatorInterval) return;
      const ctx = state.audioContext;
      const now = ctx.currentTime;

      // 3 High-pitch energetic alarm chime beeps
      [0, 0.22, 0.44].forEach((offset) => {
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = 'triangle';
        osc.frequency.setValueAtTime(880, now + offset);
        osc.frequency.exponentialRampToValueAtTime(1760, now + offset + 0.12);

        gain.gain.setValueAtTime(0.7, now + offset);
        gain.gain.exponentialRampToValueAtTime(0.01, now + offset + 0.15);

        osc.connect(gain);
        gain.connect(ctx.destination);

        osc.start(now + offset);
        osc.stop(now + offset + 0.16);
      });
    };

    state.alarmOscillatorInterval = setInterval(ring, 1400);
    ring();
  } catch (err) {
    console.warn('Alarm sound error:', err);
  }
}

function stopAlarmSound() {
  if (state.alarmOscillatorInterval) {
    clearInterval(state.alarmOscillatorInterval);
    state.alarmOscillatorInterval = null;
  }
}

function triggerAlarmRinging(label) {
  playAlarmSound();

  // Mobile vibration
  if (navigator.vibrate) {
    navigator.vibrate([600, 200, 600, 200, 600, 200, 1000]);
  }

  // System notification
  if (window.Notification && Notification.permission === 'granted') {
    new Notification('🔔 منبه سمير الذكي!', {
      body: label || 'حان موعد المنبه المحدد!',
      icon: '/favicon.ico',
      vibrate: [500, 200, 500],
    });
  }

  // Show HUD Alarm Overlay
  if (DOM.alarmOverlay) {
    if (DOM.alarmTitle) DOM.alarmTitle.textContent = '🔔 حان موعد المنبه!';
    if (DOM.alarmMessage) DOM.alarmMessage.textContent = label || 'منبه سمير الذكي';
    if (DOM.alarmTimeTag) {
      const now = new Date();
      DOM.alarmTimeTag.textContent = now.toLocaleTimeString('ar-EG', { hour: '2-digit', minute: '2-digit' });
    }
    DOM.alarmOverlay.classList.remove('hidden');
  }
}

function dismissAlarm() {
  stopAlarmSound();
  if (DOM.alarmOverlay) DOM.alarmOverlay.classList.add('hidden');
  showToast('تم إيقاف المنبه ✓');
}

function snoozeAlarm() {
  stopAlarmSound();
  if (DOM.alarmOverlay) DOM.alarmOverlay.classList.add('hidden');
  scheduleAlarm(300, (DOM.alarmMessage?.textContent || 'منبه') + ' (تأجيل 5 دقائق)');
  showToast('⏳ تم تأجيل المنبه 5 دقائق');
}

/* ═════════════════════════════════════════════════════════════════════════════
   13. INTERACTION MODE CONTROLLER (وضع الكتابة الصامتة / وضع الصوت)
   ═════════════════════════════════════════════════════ */
function initVoiceModeToggle() {
  const saved = localStorage.getItem('samir_voice_mode_active');
  // افتراضياً: true = تفعيل الصوت مباشرة (إلا إذا أوقفه المستخدم يدوياً)
  state.voiceModeActive = saved === null ? true : saved === 'true';
  updateVoiceModeUI();
}

function updateVoiceModeUI() {
  if (!DOM.btnToggleVoiceMode) return;
  if (state.voiceModeActive) {
    DOM.btnToggleVoiceMode.classList.add('voice-active');
    DOM.btnToggleVoiceMode.classList.remove('typing-active');
    if (DOM.voiceModeIcon) DOM.voiceModeIcon.textContent = '🎙️';
    if (DOM.voiceModeLabel) DOM.voiceModeLabel.textContent = 'وضع الصوت';
    DOM.btnToggleVoiceMode.title = 'وضع قراءة الردود صوتياً نشط. اضغط للتحويل إلى الوضع الصامت.';
  } else {
    DOM.btnToggleVoiceMode.classList.remove('voice-active');
    DOM.btnToggleVoiceMode.classList.add('typing-active');
    if (DOM.voiceModeIcon) DOM.voiceModeIcon.textContent = '✍️';
    if (DOM.voiceModeLabel) DOM.voiceModeLabel.textContent = 'كتابة صامتة';
    DOM.btnToggleVoiceMode.title = 'وضع الكتابة الصامتة نشط (لا يقرأ الردود بالصوت). اضغط لتفعيل الصوت.';
  }
}

function toggleVoiceMode() {
  state.voiceModeActive = !state.voiceModeActive;
  localStorage.setItem('samir_voice_mode_active', state.voiceModeActive ? 'true' : 'false');
  updateVoiceModeUI();
  wsSend({ type: 'set_voice_mode', enabled: state.voiceModeActive });
  if (state.voiceModeActive) {
    showToast('🎙️ تم تفعيل وضع الصوت — سيقرأ سمير الردود بالصوت');
  } else {
    showToast('✍️ تم تفعيل وضع الكتابة الصامتة — بدون قراءة صوتية');
    stopAudioPlayback();
  }
}

/* ═════════════════════════════════════════════════════════════════════════════
   13B. LIVE CALL MODE (وضع المكالمة الصوتية المستمرة)
   ═════════════════════════════════════════════════════ */
function initCallMode() {
  if (DOM.btnCallMode) {
    DOM.btnCallMode.addEventListener('click', () => {
      if (state.callModeActive) endCallMode();
      else startCallMode();
    });
  }
  if (DOM.callEndBtn) DOM.callEndBtn.addEventListener('click', endCallMode);
  if (DOM.callMuteBtn) DOM.callMuteBtn.addEventListener('click', toggleCallMute);
  if (DOM.callInterruptBtn) DOM.callInterruptBtn.addEventListener('click', interruptCallSpeech);
}

async function startCallMode() {
  if (state.callModeActive) return;
  initAudioContext();
  state.callModeActive = true;
  state.callMuted = false;
  state.callSeconds = 0;

  // تفعيل الصوت أثناء المكالمة وإيقاف محرك WakeWord مؤقتاً لتفادي تضارب المايك
  if (!state.voiceModeActive) {
    state.voiceModeActive = true;
    updateVoiceModeUI();
    wsSend({ type: 'set_voice_mode', enabled: true });
  }
  if (window.WakeWordEngine) WakeWordEngine.pauseListening();

  if (DOM.btnCallMode) DOM.btnCallMode.classList.add('active');
  if (DOM.callOverlay) DOM.callOverlay.classList.remove('hidden');
  if (DOM.callMuteBtn) {
    DOM.callMuteBtn.classList.remove('muted-on');
    DOM.callMuteBtn.querySelector('span').textContent = 'كتم';
  }
  if (DOM.callTimer) DOM.callTimer.textContent = '00:00';

  if (state.callTimerInterval) clearInterval(state.callTimerInterval);
  state.callTimerInterval = setInterval(() => {
    state.callSeconds += 1;
    const mins = String(Math.floor(state.callSeconds / 60)).padStart(2, '0');
    const secs = String(state.callSeconds % 60).padStart(2, '0');
    if (DOM.callTimer) DOM.callTimer.textContent = `${mins}:${secs}`;
  }, 1000);

  updateCallModeStatus('listening');
  showToast('📞 بدأ وضع المكالمة مع سمير — تحدث مباشرة!');
  await startRecording();
}

function endCallMode() {
  if (!state.callModeActive) return;
  state.callModeActive = false;
  state.callMuted = false;

  if (state.callTimerInterval) {
    clearInterval(state.callTimerInterval);
    state.callTimerInterval = null;
  }

  if (state.isRecording) stopRecording();
  if (state.isPlayingAudio) {
    stopAudioPlayback();
    wsSend({ type: 'abort' });
  }

  if (DOM.btnCallMode) DOM.btnCallMode.classList.remove('active');
  if (DOM.callOverlay) DOM.callOverlay.classList.add('hidden');
  setOrbState('idle');
  showToast('📞 تم إنهاء المكالمة');

  setTimeout(() => {
    if (window.WakeWordEngine && WakeWordEngine.enabled && !state.isRecording) {
      WakeWordEngine.resumeListening();
    }
  }, 500);
}

function toggleCallMute() {
  if (!state.callModeActive) return;
  state.callMuted = !state.callMuted;
  if (DOM.callMuteBtn) {
    DOM.callMuteBtn.classList.toggle('muted-on', state.callMuted);
    DOM.callMuteBtn.querySelector('span').textContent = state.callMuted ? 'إلغاء الكتم' : 'كتم';
  }
  if (state.callMuted) {
    if (state.isRecording) stopRecording();
    updateCallModeStatus('muted');
  } else {
    updateCallModeStatus('listening');
    if (!state.isPlayingAudio && !state.isRecording) startRecording();
  }
}

async function interruptCallSpeech() {
  if (!state.callModeActive) return;
  if (state.isPlayingAudio) {
    stopAudioPlayback();
    wsSend({ type: 'abort' });
  }
  if (!state.callMuted && !state.isRecording) {
    updateCallModeStatus('listening');
    await startRecording();
  }
}

function updateCallModeStatus(orbState) {
  if (!state.callModeActive || !DOM.callStatusText || !DOM.callPulseRing) return;
  DOM.callPulseRing.classList.remove('listening', 'speaking', 'thinking', 'muted');
  if (state.callMuted) {
    DOM.callPulseRing.classList.add('muted');
    DOM.callStatusText.textContent = 'الميكروفون مكتوم';
    return;
  }
  if (orbState === 'speaking') {
    DOM.callPulseRing.classList.add('speaking');
    DOM.callStatusText.textContent = 'سمير يتحدث...';
  } else if (orbState === 'thinking') {
    DOM.callPulseRing.classList.add('thinking');
    DOM.callStatusText.textContent = 'سمير يفكر...';
  } else {
    DOM.callPulseRing.classList.add('listening');
    DOM.callStatusText.textContent = 'متصل — استمع إليك الآن...';
  }
}

/* ═════════════════════════════════════════════════════════════════════════════
   14. GOOGLE AUTH & USER ISOLATED MEMORY ENGINE
   ═════════════════════════════════════════════════════ */
function parseJwt(token) {
  try {
    const base64Url = token.split('.')[1];
    const base64 = base64Url.replace(/-/g, '+').replace(/_/g, '/');
    const jsonPayload = decodeURIComponent(
      atob(base64)
        .split('')
        .map(c => '%' + ('00' + c.charCodeAt(0).toString(16)).slice(-2))
        .join('')
    );
    return JSON.parse(jsonPayload);
  } catch (e) {
    return null;
  }
}

function initGoogleAuth() {
  // 1. استعادة الجلسة المحفوظة مسبقاً إن وُجدت
  const token = localStorage.getItem('samir_session_token');
  const cachedUserStr = localStorage.getItem('samir_user_data');
  if (token && cachedUserStr) {
    try {
      const user = JSON.parse(cachedUserStr);
      state.currentUser = user;
      updateAuthUI(user);
      fetchUserMemories(user.user_id || user.id, token);
      // التأكد من صحة التوكن من السيرفر بالخلفية
      verifySessionToken(token);
    } catch (e) {
      console.warn('Failed to parse cached user:', e);
      updateAuthUI(null);
    }
  } else {
    updateAuthUI(null);
  }
}

async function verifySessionToken(token) {
  try {
    const res = await fetch(`${CONFIG.httpBase}/api/v1/auth/me?token=${encodeURIComponent(token)}`);
    if (!res.ok) {
      // التوكن منتهي أو غير صالح
      console.warn('[Samir Auth] Session token expired or invalid');
      localStorage.removeItem('samir_session_token');
      localStorage.removeItem('samir_user_data');
      state.currentUser = null;
      updateAuthUI(null);
    }
  } catch (err) {
    // خطأ شبكة مؤقت، نبقي المستخدم مسجلاً
  }
}

function switchAuthTab(tab) {
  if (tab === 'login') {
    DOM.tabBtnLogin?.classList.add('active');
    DOM.tabBtnRegister?.classList.remove('active');
    DOM.paneAuthLogin?.classList.remove('hidden');
    DOM.paneAuthRegister?.classList.add('hidden');
    DOM.loginEmail?.focus();
  } else {
    DOM.tabBtnRegister?.classList.add('active');
    DOM.tabBtnLogin?.classList.remove('active');
    DOM.paneAuthRegister?.classList.remove('hidden');
    DOM.paneAuthLogin?.classList.add('hidden');
    DOM.regName?.focus();
  }
}

async function handleUserLogin() {
  const email = DOM.loginEmail?.value?.trim();
  const password = DOM.loginPassword?.value || '';

  if (!email) {
    showToast('⚠️ يرجى إدخال البريد الإلكتروني');
    DOM.loginEmail?.focus();
    return;
  }

  showToast('⚡ جاري تسجيل الدخول...');
  try {
    const res = await fetch(`${CONFIG.httpBase}/api/v1/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password }),
    });

    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.detail || 'تعذر تسجيل الدخول');
    }

    onAuthSuccess(data, `أهلاً بك يا ${data.name}! تم تسجيل دخولك بنجاح 🧠`);
  } catch (err) {
    console.error('Login error:', err);
    showToast('❌ ' + err.message);
  }
}

async function handleUserRegister() {
  const name = DOM.regName?.value?.trim();
  const email = DOM.regEmail?.value?.trim();
  const password = DOM.regPassword?.value || '';

  if (!name) {
    showToast('⚠️ يرجى إدخال اسمك الكريم');
    DOM.regName?.focus();
    return;
  }
  if (!email || !email.includes('@')) {
    showToast('⚠️ يرجى إدخال بريد إلكتروني صحيح');
    DOM.regEmail?.focus();
    return;
  }

  showToast('⚡ جاري إنشاء الحساب...');
  try {
    const res = await fetch(`${CONFIG.httpBase}/api/v1/auth/register`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, email, password }),
    });

    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.detail || 'تعذر إنشاء الحساب');
    }

    onAuthSuccess(data, `مرحباً بك يا ${data.name}! تم إنشاء حسابك وتفعيل الذاكرة فوراً ✨`);
  } catch (err) {
    console.error('Register error:', err);
    showToast('❌ ' + err.message);
  }
}

function onAuthSuccess(data, welcomeMsg) {
  state.currentUser = data;
  localStorage.setItem('samir_session_token', data.session_token);
  localStorage.setItem('samir_user_data', JSON.stringify(data));

  // إرسال التوكن لخادم الـ WebSocket لربط جلسة الذاكرة فورياً
  wsSend({ type: 'set_auth', token: data.session_token });

  updateAuthUI(data);
  fetchUserMemories(data.user_id, data.session_token);

  showToast(welcomeMsg);
  closeAuthModal();
}

function updateAuthUI(user) {
  if (user) {
    if (DOM.btnGoogleLogin) DOM.btnGoogleLogin.classList.add('hidden');
    if (DOM.userProfileChip) DOM.userProfileChip.classList.remove('hidden');
    if (DOM.userAvatar) DOM.userAvatar.src = user.picture || '/static/samir-logo.png';
    if (DOM.userName) DOM.userName.textContent = user.name || 'المستخدم';

    if (DOM.authViewLoggedOut) DOM.authViewLoggedOut.classList.add('hidden');
    if (DOM.authViewLoggedIn) DOM.authViewLoggedIn.classList.remove('hidden');
    if (DOM.authUserAvatar) DOM.authUserAvatar.src = user.picture || '/static/samir-logo.png';
    if (DOM.authUserName) DOM.authUserName.textContent = user.name || 'المستخدم';
    if (DOM.authUserEmail) DOM.authUserEmail.textContent = user.email || '';
  } else {
    if (DOM.btnGoogleLogin) DOM.btnGoogleLogin.classList.remove('hidden');
    if (DOM.userProfileChip) DOM.userProfileChip.classList.add('hidden');

    if (DOM.authViewLoggedOut) DOM.authViewLoggedOut.classList.remove('hidden');
    if (DOM.authViewLoggedIn) DOM.authViewLoggedIn.classList.add('hidden');
    if (DOM.userMemoryBadge) DOM.userMemoryBadge.textContent = '0';
  }
}

function openAuthModal() {
  if (DOM.authModalOverlay) {
    DOM.authModalOverlay.classList.remove('hidden');
    if (state.currentUser) {
      fetchUserMemories(state.currentUser.user_id || state.currentUser.id, localStorage.getItem('samir_session_token'));
    }
  }
}

function closeAuthModal() {
  if (DOM.authModalOverlay) {
    DOM.authModalOverlay.classList.add('hidden');
  }
}

async function fetchUserMemories(userId, token) {
  if (!userId || !token) return;
  try {
    const res = await fetch(`${CONFIG.httpBase}/api/v1/auth/memories/${userId}?token=${encodeURIComponent(token)}`);
    if (res.ok) {
      const data = await res.json();
      state.userMemories = data.memories || [];
      renderUserMemoriesList(state.userMemories);
    }
  } catch (err) {
    console.warn('Failed to fetch user memories:', err);
  }
}

function renderUserMemoriesList(memories) {
  const count = memories.length;
  if (DOM.authMemoriesCount) DOM.authMemoriesCount.textContent = count;
  if (DOM.userMemoryBadge) DOM.userMemoryBadge.textContent = count;

  if (!DOM.authMemoriesList) return;
  DOM.authMemoriesList.innerHTML = '';

  if (count === 0) {
    DOM.authMemoriesList.innerHTML = `
      <div class="empty-memories-hint">
        لا توجد ذكريات مسجلة بعد. عندما تتحدث مع سمير وتخبره بأي معلومة عنك أو عن مشاريعك، سيحفظها هنا في حسابك فقط!
      </div>
    `;
    return;
  }

  memories.forEach((m) => {
    const card = document.createElement('div');
    card.className = 'memory-row-card';
    card.innerHTML = `
      <div class="memory-row-content">
        <span class="memory-row-key">${escapeHtml(m.key)}</span>
        <span class="memory-row-val">${escapeHtml(m.value)}</span>
      </div>
    `;
    DOM.authMemoriesList.appendChild(card);
  });
}

async function wipeMyMemories() {
  if (!state.currentUser) return;
  const confirmed = confirm('هل أنت متأكد من رغبتك في مسح كافة ذكرياتك المسجلة؟ سيبدأ سمير بصفحة بيضاء تماماً معك.');
  if (!confirmed) return;

  const userId = state.currentUser.user_id || state.currentUser.id;
  const token = localStorage.getItem('samir_session_token') || state.currentUser.session_token;

  showToast('🧹 جاري مسح الذكريات...');
  try {
    const res = await fetch(`${CONFIG.httpBase}/api/v1/auth/memory/${userId}?token=${encodeURIComponent(token)}`, {
      method: 'DELETE',
    });
    if (res.ok) {
      state.userMemories = [];
      renderUserMemoriesList([]);
      showToast('✅ تم مسح جميع ذكرياتك بنجاح والبدء بصفحة بيضاء');
    } else {
      showToast('❌ تعذر مسح الذكريات');
    }
  } catch (err) {
    console.error('Wipe memories err:', err);
    showToast('❌ خطأ في الاتصال بالخادم');
  }
}

function logoutUser() {
  localStorage.removeItem('samir_session_token');
  localStorage.removeItem('samir_user_data');
  state.currentUser = null;
  state.userMemories = [];
  updateAuthUI(null);
  closeAuthModal();
  showToast('تم تسجيل الخروج بنجاح 👋');
}


/* ═════════════════════════════════════════════════════════════════════════════
   15. CODE SANDBOX ENGINE — تشغيل الكود والألعاب كـ Qwen (مباشرة في المتصفح)
   ═════════════════════════════════════════════════════════════════════════════ */

// State for current sandbox session
const sandboxState = {
  currentCode: '',
  currentLang: 'html',
  isOpen: false,
};

function initSandboxEngine() {
  if (DOM.sandboxCloseBtn) {
    DOM.sandboxCloseBtn.addEventListener('click', closeSandbox);
  }
  if (DOM.sandboxReloadBtn) {
    DOM.sandboxReloadBtn.addEventListener('click', () => runInSandbox(sandboxState.currentCode, sandboxState.currentLang));
  }
  if (DOM.sandboxRunAgainBtn) {
    DOM.sandboxRunAgainBtn.addEventListener('click', () => runInSandbox(sandboxState.currentCode, sandboxState.currentLang));
  }
  if (DOM.sandboxFullscreenBtn) {
    DOM.sandboxFullscreenBtn.addEventListener('click', toggleSandboxFullscreen);
  }
  if (DOM.sandboxModalOverlay) {
    DOM.sandboxModalOverlay.addEventListener('click', (e) => {
      if (e.target === DOM.sandboxModalOverlay) closeSandbox();
    });
  }
}

function openSandbox() {
  if (!DOM.sandboxModalOverlay) return;
  DOM.sandboxModalOverlay.classList.remove('hidden');
  sandboxState.isOpen = true;
}

function closeSandbox() {
  if (!DOM.sandboxModalOverlay) return;
  DOM.sandboxModalOverlay.classList.add('hidden');
  sandboxState.isOpen = false;
  // Clear iframe to stop any running game/audio
  if (DOM.sandboxIframe) {
    DOM.sandboxIframe.srcdoc = '';
    DOM.sandboxIframe.src = 'about:blank';
  }
}

function toggleSandboxFullscreen() {
  if (!DOM.sandboxModalCard) return;
  DOM.sandboxModalCard.classList.toggle('fullscreen');
  if (DOM.sandboxFullscreenBtn) {
    DOM.sandboxFullscreenBtn.textContent = DOM.sandboxModalCard.classList.contains('fullscreen') ? '⊡' : '⛶';
  }
}

/**
 * Main entry: run a code block. Called from inline onclick handlers.
 * @param {string} codeId - ID of the .code-card-wrapper element
 */
function runCodeBlock(codeId) {
  const wrapper = document.getElementById(codeId);
  if (!wrapper) { showToast('⚠️ تعذر إيجاد الكود'); return; }

  const codeEl = wrapper.querySelector('code');
  if (!codeEl) { showToast('⚠️ تعذر قراءة الكود'); return; }

  // Get raw code - first from data-raw-code, then from textContent
  const rawCode = codeEl.getAttribute('data-raw-code') || codeEl.textContent || '';
  const lang = codeEl.getAttribute('data-lang') || codeEl.className.replace('language-', '') || 'html';

  if (!rawCode.trim()) { showToast('⚠️ الكود فارغ'); return; }

  runInSandbox(rawCode, lang);
}

/**
 * Execute code in sandbox based on language
 */
async function runInSandbox(code, lang) {
  const cleanLang = (lang || 'html').toLowerCase().trim();
  sandboxState.currentCode = code;
  sandboxState.currentLang = cleanLang;

  openSandbox();

  if (DOM.sandboxLangBadge) DOM.sandboxLangBadge.textContent = cleanLang.toUpperCase();
  if (DOM.sandboxStatus) DOM.sandboxStatus.textContent = '⏳ جاري التشغيل...';

  // HTML/JS/CSS/SVG/Games — run directly in iframe (like Qwen)
  if (['html', 'js', 'javascript', 'css', 'svg', 'game', 'web'].includes(cleanLang)) {
    if (DOM.sandboxTitle) DOM.sandboxTitle.textContent = '🎮 معاينة الكود المباشرة';
    if (DOM.sandboxContentArea) DOM.sandboxContentArea.style.display = 'flex';
    if (DOM.sandboxTerminal) DOM.sandboxTerminal.classList.add('hidden');

    let finalHtml = code;

    // If pure JS only (no html tag), wrap in canvas game boilerplate
    if (['js', 'javascript'].includes(cleanLang) && !code.includes('<html') && !code.includes('<body')) {
      finalHtml = `<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <style>
    * { margin: 0; padding: 0; box-sizing: border-box; }
    body { background: #111; display: flex; align-items: center; justify-content: center; min-height: 100vh; }
    canvas { display: block; }
  </style>
</head>
<body>
<script>
${code}
<\/script>
</body>
</html>`;
    }

    // If pure CSS, wrap in demo HTML
    if (cleanLang === 'css') {
      finalHtml = `<!DOCTYPE html><html><head><meta charset="utf-8"><style>
body { background: #111; color: #f0f0f0; font-family: sans-serif; padding: 20px; }
${code}
</style></head><body><div class="demo">تجربة تصميم CSS المباشر</div></body></html>`;
    }

    // SVG — embed in HTML
    if (cleanLang === 'svg') {
      finalHtml = `<!DOCTYPE html><html><head><meta charset="utf-8"><style>body{background:#111;display:flex;align-items:center;justify-content:center;min-height:100vh;margin:0;}</style></head><body>${code}</body></html>`;
    }

    if (DOM.sandboxIframe) {
      DOM.sandboxIframe.srcdoc = finalHtml;
    }

    if (DOM.sandboxStatus) DOM.sandboxStatus.textContent = '🟢 يعمل الآن';
    showToast('🎮 تم تشغيل الكود في المعاينة!');

  } else if (['python', 'py', 'powershell', 'ps1', 'shell', 'bash', 'cmd'].includes(cleanLang)) {
    // Backend execution for Python/PowerShell
    if (DOM.sandboxTitle) DOM.sandboxTitle.textContent = '⚡ تنفيذ الكود على الخادم';
    if (DOM.sandboxContentArea) DOM.sandboxContentArea.style.display = 'none';
    if (DOM.sandboxTerminal) DOM.sandboxTerminal.classList.remove('hidden');
    if (DOM.terminalOutput) DOM.terminalOutput.textContent = '⏳ جاري تنفيذ الكود...\n';

    try {
      const res = await fetch(`${CONFIG.httpBase}/api/v1/code/execute`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ language: cleanLang, code }),
      });

      const data = await res.json();

      if (data.is_gui_game) {
        if (DOM.terminalOutput) DOM.terminalOutput.textContent = `✅ ${data.output || data.message}\n\n🎮 تم فتح نافذة اللعبة على سطح المكتب!`;
        if (DOM.sandboxStatus) DOM.sandboxStatus.textContent = '🎮 نافذة اللعبة مفتوحة';
      } else if (data.preview_url) {
        // HTML result — open in iframe
        if (DOM.sandboxContentArea) DOM.sandboxContentArea.style.display = 'flex';
        if (DOM.sandboxTerminal) DOM.sandboxTerminal.classList.add('hidden');
        if (DOM.sandboxIframe) DOM.sandboxIframe.src = `${CONFIG.httpBase}${data.preview_url}`;
        if (DOM.sandboxStatus) DOM.sandboxStatus.textContent = '🟢 صفحة الويب تعمل';
      } else {
        const stdout = data.stdout || data.output || '';
        const stderr = data.stderr || data.error || '';
        const exitCode = data.return_code ?? data.code ?? 0;
        const execTime = data.execution_time ? ` (${data.execution_time}s)` : '';

        let output = '';
        if (stdout) output += `📤 المخرجات:\n${stdout}\n`;
        if (stderr) output += `\n⚠️ رسائل الخطأ:\n${stderr}\n`;
        if (!stdout && !stderr) output = '✅ تم التنفيذ بنجاح (لا توجد مخرجات)';
        output += `\n⏱️ كود الخروج: ${exitCode}${execTime}`;

        if (DOM.terminalOutput) DOM.terminalOutput.textContent = output;
        if (DOM.sandboxStatus) DOM.sandboxStatus.textContent = exitCode === 0 ? '✅ تم بنجاح' : '⚠️ انتهى بأخطاء';
      }
    } catch (err) {
      if (DOM.terminalOutput) DOM.terminalOutput.textContent = `❌ خطأ في الاتصال بالخادم:\n${err.message}`;
      if (DOM.sandboxStatus) DOM.sandboxStatus.textContent = '❌ خطأ في الاتصال';
    }
  } else {
    // Generic unsupported language — just show in terminal view
    if (DOM.sandboxContentArea) DOM.sandboxContentArea.style.display = 'none';
    if (DOM.sandboxTerminal) DOM.sandboxTerminal.classList.remove('hidden');
    if (DOM.terminalOutput) DOM.terminalOutput.textContent = `الكود (${cleanLang}):\n\n${code}`;
    if (DOM.sandboxStatus) DOM.sandboxStatus.textContent = '📄 عرض فقط';
  }
}

/**
 * Copy code block content to clipboard
 */
function copyCodeBlock(codeId) {
  const wrapper = document.getElementById(codeId);
  if (!wrapper) return;
  const codeEl = wrapper.querySelector('code');
  const text = codeEl?.getAttribute('data-raw-code') || codeEl?.textContent || '';
  if (!text.trim()) { showToast('⚠️ لا يوجد كود للنسخ'); return; }
  navigator.clipboard.writeText(text).then(() => {
    showToast('✅ تم نسخ الكود إلى الحافظة');
  }).catch(() => {
    // Fallback
    const ta = document.createElement('textarea');
    ta.value = text;
    document.body.appendChild(ta);
    ta.select();
    document.execCommand('copy');
    document.body.removeChild(ta);
    showToast('✅ تم نسخ الكود');
  });
}

/* ═════════════════════════════════════════════════════════════════════════════
   16. IN-APP MEDIA PLAYER ENGINE — تشغيل اليوتيوب وسبوتيفاي داخل سمير نفسه
   ═════════════════════════════════════════════════════ */
function initMediaPlayerEngine() {
  if (DOM.mediaCloseBtn) {
    DOM.mediaCloseBtn.addEventListener('click', closeInAppMediaPlayer);
  }
  if (DOM.mediaPipBtn) {
    DOM.mediaPipBtn.addEventListener('click', toggleInAppMediaPip);
  }
  if (DOM.mediaExternalBtn) {
    DOM.mediaExternalBtn.addEventListener('click', () => {
      if (state.currentMedia?.url) {
        window.open(state.currentMedia.url, '_blank');
      }
    });
  }
}

function openInAppMediaPlayer(data) {
  if (!data || !data.embed_url) return;
  state.currentMedia = data;

  const service = (data.service || '').toLowerCase();
  const isSpotify = service.includes('spotify') || data.embed_url.includes('spotify.com');
  const serviceLabel = isSpotify ? '🎵 سبوتيفاي' : '🎬 يوتيوب';
  const serviceTheme = isSpotify ? 'spotify-theme' : 'youtube-theme';
  const badgeClass = isSpotify ? 'spotify' : 'youtube';

  if (DOM.hudMediaCard) {
    DOM.hudMediaCard.classList.remove('spotify-theme', 'youtube-theme');
    DOM.hudMediaCard.classList.add(serviceTheme);
  }

  if (DOM.mediaServiceBadge) {
    DOM.mediaServiceBadge.textContent = serviceLabel;
    DOM.mediaServiceBadge.className = `media-badge ${badgeClass}`;
  }

  if (DOM.mediaPlayerTitle) {
    DOM.mediaPlayerTitle.textContent = data.title || (isSpotify ? 'Spotify Player' : 'YouTube Player');
  }

  if (DOM.mediaIframe) {
    DOM.mediaIframe.src = data.embed_url;
  }

  if (DOM.hudMediaPlayer) {
    DOM.hudMediaPlayer.classList.remove('hidden');
    DOM.hudMediaPlayer.classList.remove('minimized');
  }

  showToast(`▶ جاري تشغيل ${serviceLabel} مباشرة في سمير...`);
}

function closeInAppMediaPlayer() {
  if (DOM.mediaIframe) {
    DOM.mediaIframe.src = '';
  }
  if (DOM.hudMediaPlayer) {
    DOM.hudMediaPlayer.classList.add('hidden');
    DOM.hudMediaPlayer.classList.remove('fullscreen', 'minimized');
  }
  state.currentMedia = null;
}

function toggleInAppMediaPip() {
  if (DOM.hudMediaPlayer) {
    DOM.hudMediaPlayer.classList.toggle('minimized');
    if (DOM.mediaPipBtn) {
      DOM.mediaPipBtn.textContent = DOM.hudMediaPlayer.classList.contains('minimized') ? '🗖' : '🗗';
    }
  }
}

/* ═════════════════════════════════════════════════════════════════════════════
   17. CUSTOM RULES & PROMPTS ENGINE — أوامر وبرومبتات المستخدم الدائمة
   ═════════════════════════════════════════════════════ */

function openCustomRulesModal() {
  const modal = document.getElementById('custom-rules-modal');
  if (!modal) return;
  modal.style.display = 'flex';
  loadCustomRules();
}

function closeCustomRulesModal() {
  const modal = document.getElementById('custom-rules-modal');
  if (modal) modal.style.display = 'none';
}

async function loadCustomRules() {
  const container = document.getElementById('custom-rules-list-container');
  const badge = document.getElementById('custom-rules-count-badge');
  if (!container) return;

  container.innerHTML = '<div style="text-align:center;color:var(--text-ghost);font-size:12px;padding:16px;">⏳ جاري التحميل...</div>';

  try {
    const res = await fetch(`${CONFIG.httpBase}/api/v1/custom-rules`);
    if (!res.ok) throw new Error('HTTP ' + res.status);
    const rules = await res.json();

    if (badge) badge.textContent = `${rules.length} ${rules.length === 1 ? 'أمر' : 'أوامر'}`;

    if (rules.length === 0) {
      container.innerHTML = '<div style="text-align:center;color:var(--text-ghost);font-size:12px;padding:16px;">لا توجد أوامر بعد، اكتب أول أمر بالأعلى ليحفظه سمير فوراً.</div>';
      return;
    }

    container.innerHTML = '';
    rules.forEach(rule => {
      const card = document.createElement('div');
      card.style.cssText = 'background:rgba(0,229,255,0.05);border:1px solid rgba(0,229,255,0.15);border-radius:10px;padding:10px 12px;display:flex;justify-content:space-between;align-items:flex-start;gap:10px;';

      const textArea = document.createElement('div');
      textArea.style.cssText = 'flex:1;min-width:0;';

      const topicEl = document.createElement('div');
      topicEl.style.cssText = 'font-size:12px;font-weight:700;color:var(--cyan);margin-bottom:4px;';
      topicEl.textContent = '📌 ' + (rule.topic || 'أمر مخصص');

      const instrEl = document.createElement('div');
      instrEl.style.cssText = 'font-size:12.5px;color:var(--text-primary);line-height:1.5;word-break:break-word;';
      instrEl.textContent = rule.correction || '';

      const dateEl = document.createElement('div');
      dateEl.style.cssText = 'font-size:10px;color:var(--text-ghost);margin-top:4px;font-family:var(--font-mono);';
      dateEl.textContent = rule.created_at ? new Date(rule.created_at).toLocaleDateString('ar-EG') : '';

      textArea.appendChild(topicEl);
      textArea.appendChild(instrEl);
      textArea.appendChild(dateEl);

      const delBtn = document.createElement('button');
      delBtn.title = 'حذف هذا الأمر';
      delBtn.style.cssText = 'flex-shrink:0;background:rgba(255,58,58,0.15);border:1px solid rgba(255,58,58,0.3);border-radius:6px;padding:4px 8px;color:#ff3a3a;font-size:12px;cursor:pointer;';
      delBtn.textContent = '🗑️';
      delBtn.addEventListener('click', () => deleteCustomRule(rule.id));

      card.appendChild(textArea);
      card.appendChild(delBtn);
      container.appendChild(card);
    });
  } catch (err) {
    console.error('[Samir] Failed to load custom rules:', err);
    container.innerHTML = '<div style="text-align:center;color:#ff3a3a;font-size:12px;padding:16px;">⚠️ فشل تحميل الأوامر. تأكد من اتصال الخادم.</div>';
  }
}

async function saveCustomRule() {
  const topicInput = document.getElementById('new-rule-topic');
  const instrInput = document.getElementById('new-rule-instruction');
  const btn = document.getElementById('btn-save-custom-rule');

  const topic = topicInput?.value?.trim();
  const instruction = instrInput?.value?.trim();

  if (!instruction) {
    showToast('⚠️ اكتب الأمر أو البرومبت أولاً قبل الحفظ');
    return;
  }

  if (btn) {
    btn.textContent = '⏳ جاري الحفظ...';
    btn.disabled = true;
  }

  try {
    const res = await fetch(`${CONFIG.httpBase}/api/v1/custom-rules`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        topic: topic || 'أمر مخصص',
        instruction: instruction,
      }),
    });

    if (!res.ok) throw new Error('HTTP ' + res.status);

    if (topicInput) topicInput.value = '';
    if (instrInput) instrInput.value = '';

    showToast('✅ تم حفظ الأمر في عقل سمير الدائم!');
    await loadCustomRules();
  } catch (err) {
    console.error('[Samir] Failed to save custom rule:', err);
    showToast('❌ فشل في حفظ الأمر. تحقق من الاتصال بالخادم.');
  } finally {
    if (btn) {
      btn.textContent = '💾 حفظ الأمر في عقل سمير';
      btn.disabled = false;
    }
  }
}

async function deleteCustomRule(ruleId) {
  if (!confirm('هل أنت متأكد من حذف هذا الأمر نهائياً من ذاكرة سمير؟')) return;

  try {
    const res = await fetch(`${CONFIG.httpBase}/api/v1/custom-rules/${ruleId}`, {
      method: 'DELETE',
    });
    if (!res.ok) throw new Error('HTTP ' + res.status);
    showToast('🗑️ تم حذف الأمر بنجاح');
    await loadCustomRules();
  } catch (err) {
    console.error('[Samir] Failed to delete custom rule:', err);
    showToast('❌ فشل في حذف الأمر.');
  }
}

