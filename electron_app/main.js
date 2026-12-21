const { app, BrowserWindow, Tray, Menu, nativeImage, ipcMain, shell, session } = require('electron');
const path = require('path');
const { spawn, execFile } = require('child_process');
const http = require('http');
const fs = require('fs');

const PORT = Number(process.env.SAMIR_PORT || 8000);
const SERVER_URL = `http://127.0.0.1:${PORT}`;
const DEV_ROOT = path.resolve(__dirname, '..');
// Stable writable location for the database, models, uploads, credentials, and logs.
app.setPath('userData', path.join(app.getPath('appData'), 'Samir AI'));
const ICON_PATH = app.isPackaged
  ? path.join(process.resourcesPath, 'samir.ico')
  : path.join(DEV_ROOT, 'samir.ico');
let mainWindow = null;
let tray = null;
let serverProcess = null;
let ownsServer = false;
let isQuitting = false;
let serverLog = null;

function getCoreDir() {
  return app.isPackaged
    ? path.join(process.resourcesPath, 'core_server')
    : path.join(DEV_ROOT, 'core_server');
}

function getUserDataDir() {
  return path.join(app.getPath('userData'), 'data');
}

function isServerReady() {
  return new Promise((resolve) => {
    const req = http.get(`${SERVER_URL}/health`, (res) => {
      let body = '';
      res.setEncoding('utf8');
      res.on('data', chunk => { body += chunk; });
      res.on('end', () => {
        try {
          const health = JSON.parse(body);
          const assistant = String(health.assistant || '').toLowerCase();
          resolve(res.statusCode === 200 && assistant.includes('samir') &&
            ['ok', 'healthy'].includes(String(health.status || '').toLowerCase()));
        } catch (_) {
          resolve(false);
        }
      });
    });
    req.on('error', () => resolve(false));
    req.setTimeout(1600, () => { req.destroy(); resolve(false); });
  });
}

function getPythonCommand(coreDir) {
  const venvRoots = [coreDir, path.dirname(getUserDataDir())];
  for (const root of venvRoots) {
    const venvPython = process.platform === 'win32'
      ? path.join(root, '.venv', 'Scripts', 'python.exe')
      : path.join(root, '.venv', 'bin', 'python');
    if (fs.existsSync(venvPython)) return { command: venvPython, args: [] };
  }
  const configured = process.env.SAMIR_PYTHON;
  return {
    command: configured || (process.platform === 'win32' ? 'python' : 'python3'),
    args: [],
  };
}

async function startServer() {
  if (await isServerReady()) {
    console.log('[Samir] A Samir backend is already running.');
    ownsServer = false;
    return true;
  }

  const coreDir = getCoreDir();
  const runServer = path.join(coreDir, 'run_server.py');
  const dataDir = getUserDataDir();
  const userDir = path.dirname(dataDir);
  fs.mkdirSync(dataDir, { recursive: true });
  fs.mkdirSync(userDir, { recursive: true });
  if (!fs.existsSync(runServer)) {
    console.error(`[Samir] Backend files not found: ${runServer}`);
    return false;
  }

  const { command, args } = getPythonCommand(coreDir);
  const logPath = path.join(userDir, 'samir-server.log');
  serverLog = fs.createWriteStream(logPath, { flags: 'a' });
  console.log(`[Samir] Starting backend with ${command}; logs: ${logPath}`);

  try {
    serverProcess = spawn(command, [...args, runServer], {
      cwd: userDir,
      env: {
        ...process.env,
        SAMIR_DESKTOP: '1',
        SAMIR_DATA_DIR: dataDir,
        SAMIR_ENV_FILE: path.join(userDir, '.env'),
        DB_PATH: path.join(dataDir, 'samir.db'),
        HOST: '127.0.0.1',
        PORT: String(PORT),
        ENABLE_TUNNEL: process.env.SAMIR_ENABLE_TUNNEL || 'false',
        PYTHONPATH: [coreDir, process.env.PYTHONPATH || ''].filter(Boolean).join(path.delimiter),
        PYTHONIOENCODING: 'utf-8',
      },
      detached: true,
      stdio: ['ignore', serverLog, serverLog],
      windowsHide: true,
    });
  } catch (error) {
    console.error('[Samir] Could not spawn Python backend:', error);
    serverLog.end();
    serverLog = null;
    return false;
  }

  ownsServer = true;
  const child = serverProcess;
  child.on('error', (error) => {
    console.error('[Samir] Backend process error:', error);
    if (serverLog && !serverLog.destroyed) serverLog.write(`${error.stack || error}\n`);
  });
  child.on('exit', (code) => {
    console.log(`[Samir] Backend exited with code ${code}`);
    if (serverProcess === child) {
      serverProcess = null;
      ownsServer = false;
      if (serverLog && !serverLog.destroyed) serverLog.end();
      serverLog = null;
    }
  });
  child.unref();

  for (let i = 0; i < 60; i++) {
    await new Promise(resolve => setTimeout(resolve, 500));
    if (await isServerReady()) {
      console.log('[Samir] Backend is ready.');
      return true;
    }
    if (child.exitCode !== null) break;
  }
  console.error(`[Samir] Backend did not become ready. Check ${logPath}`);
  return false;
}

function stopServer() {
  if (!serverProcess || !ownsServer || !serverProcess.pid) {
    console.log('[Samir] No backend process owned by this desktop app to stop.');
    return;
  }
  const pid = serverProcess.pid;
  console.log(`[Samir] Stopping its own backend process ${pid}.`);
  if (process.platform === 'win32') {
    execFile('taskkill', ['/pid', String(pid), '/t', '/f'], (error) => {
      if (error) console.warn('[Samir] taskkill:', error.message);
    });
  } else {
    try { process.kill(-pid, 'SIGTERM'); }
    catch (_) { try { process.kill(pid, 'SIGTERM'); } catch (_) {} }
  }
}

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1440,
    height: 940,
    minWidth: 920,
    minHeight: 620,
    frame: false,
    backgroundColor: '#060b16',
    hasShadow: true,
    resizable: true,
    titleBarStyle: 'hidden',
    icon: ICON_PATH,
    show: false,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      webSecurity: true,
    },
  });

  const isSamirOrigin = (value) => {
    try { return new URL(value).origin === SERVER_URL; }
    catch (_) { return false; }
  };
  session.defaultSession.setPermissionCheckHandler((_wc, permission, requestingOrigin) =>
    permission === 'media' && isSamirOrigin(requestingOrigin));
  session.defaultSession.setPermissionRequestHandler((_wc, permission, callback, details = {}) =>
    callback(permission === 'media' && isSamirOrigin(details.requestingUrl || '')));

  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    if (/^https?:\/\//i.test(url) && !isSamirOrigin(url)) shell.openExternal(url);
    return { action: 'deny' };
  });
  mainWindow.webContents.on('will-navigate', (event, url) => {
    if (!isSamirOrigin(url)) {
      event.preventDefault();
      if (/^https?:\/\//i.test(url)) shell.openExternal(url);
    }
  });

  mainWindow.loadURL(SERVER_URL);
  mainWindow.once('ready-to-show', () => {
    if (mainWindow) { mainWindow.show(); mainWindow.focus(); }
  });
  setTimeout(() => {
    if (mainWindow && !mainWindow.isVisible()) { mainWindow.show(); mainWindow.focus(); }
  }, 1500);

  mainWindow.on('close', (event) => {
    if (!isQuitting) {
      event.preventDefault();
      mainWindow.hide();
      if (tray && tray.displayBalloon) tray.displayBalloon({
        title: 'سمير في الخلفية',
        content: 'سمير ما زال يعمل. اضغط على أيقونته في شريط المهام لإظهاره.',
        iconType: 'info',
      });
    }
  });
  mainWindow.on('closed', () => { mainWindow = null; });
  if (process.argv.includes('--dev')) mainWindow.webContents.openDevTools({ mode: 'detach' });
  return mainWindow;
}

function showWindow() {
  if (!mainWindow) createWindow();
  else {
    if (mainWindow.isMinimized()) mainWindow.restore();
    mainWindow.show();
    mainWindow.focus();
  }
}

function createTray() {
  let icon;
  try {
    icon = nativeImage.createFromPath(ICON_PATH);
    if (icon.isEmpty()) throw new Error('icon unavailable');
    icon = icon.resize({ width: 16, height: 16 });
  } catch (_) { icon = nativeImage.createEmpty(); }

  tray = new Tray(icon);
  tray.setToolTip('سمير — المساعد الذكي');
  tray.setContextMenu(Menu.buildFromTemplate([
    { label: 'فتح سمير', click: showWindow, bold: true },
    { type: 'separator' },
    { label: 'إعادة تشغيل الخادم', click: async () => {
      stopServer();
      await new Promise(resolve => setTimeout(resolve, 1200));
      await startServer();
      if (mainWindow) mainWindow.reload();
    } },
    { label: 'فتح مجلد بيانات سمير', click: () => shell.openPath(app.getPath('userData')) },
    { type: 'separator' },
    { label: 'إغلاق الواجهة (يبقى الخادم بالخلفية)', click: () => { isQuitting = true; app.quit(); } },
    { label: 'إيقاف سمير والخادم', click: () => { stopServer(); isQuitting = true; app.quit(); } },
  ]));
  tray.on('double-click', showWindow);
  tray.on('click', showWindow);
}

ipcMain.on('window-minimize', () => mainWindow && mainWindow.minimize());
ipcMain.on('window-maximize', () => {
  if (!mainWindow) return;
  mainWindow.isMaximized() ? mainWindow.unmaximize() : mainWindow.maximize();
});
ipcMain.on('window-close', () => mainWindow && mainWindow.hide());
ipcMain.on('window-hide-tray', () => mainWindow && mainWindow.hide());
ipcMain.handle('is-maximized', () => mainWindow ? mainWindow.isMaximized() : false);

app.whenReady().then(async () => {
  const lock = app.requestSingleInstanceLock();
  if (!lock) { app.quit(); return; }
  app.on('second-instance', showWindow);

  const ready = await startServer();
  createTray();
  createWindow();
  if (!ready && mainWindow) {
    mainWindow.loadFile(path.join(__dirname, 'loading.html'));
    const retry = setInterval(async () => {
      if (!mainWindow) { clearInterval(retry); return; }
      if (await isServerReady()) {
        clearInterval(retry);
        mainWindow.loadURL(SERVER_URL);
      }
    }, 3000);
  }
  app.on('activate', showWindow);
});

app.on('window-all-closed', () => {
  // Keep the desktop assistant available from the system tray.
});
app.on('before-quit', () => { isQuitting = true; });
app.on('will-quit', () => {
  console.log('[Samir] Desktop UI closed; its background service stays available until explicitly stopped.');
});
