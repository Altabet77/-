# Samir Desktop (Electron)

The desktop window hosts Samir's existing local web console and starts the Python FastAPI backend on loopback. The Windows installer and portable executable are produced by `npm run build:win`.

## Requirements

- Windows 10/11 (the configured release targets Windows x64)
- Python 3.11–3.13 installed on the machine
- Samir's Python dependencies installed in either the source `core_server/.venv`, or `%APPDATA%\\Samir AI\\.venv` for the installed desktop app
- Provider keys configured from Samir's Settings page; they are stored under the current user's app-data folder

## Run from the repository

```bat
cd core_server
py -3.11 -m venv .venv
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt
cd ..\electron_app
npm ci
npm start
```

For development, the Electron app launches `../core_server/run_server.py`, binds the backend to `127.0.0.1`, stores its database/uploads/generated files under Electron's user-data directory, and writes the backend log to `samir-server.log` there. API keys are stored in the user-data `.env`; the packaged app resources are not used as a writable data directory.

## Build a Windows desktop package

```bat
cd electron_app
npm ci
npm run build:win
```

Artifacts are written to `electron_app/dist/`: `Samir-Setup-2.0.0-x64.exe` (NSIS installer) and `Samir-Portable-2.0.0-x64.exe` (portable executable). The installer bundles Samir's Python source but intentionally does not bundle Python itself or install Python dependencies automatically. On a clean machine, install Python 3.11–3.13 and create the app-data environment, then install the packaged backend requirements (adjust the install path if you chose another folder):

```bat
py -3.11 -m venv "%APPDATA%\Samir AI\.venv"
"%APPDATA%\Samir AI\.venv\Scripts\python.exe" -m pip install --upgrade pip
"%APPDATA%\Samir AI\.venv\Scripts\python.exe" -m pip install -r "%LOCALAPPDATA%\Programs\Samir AI\resources\core_server\requirements.txt"
```

If the backend doesn't start, the loading screen points to the per-user `samir-server.log`.

The app only stops the Python process it launched; it never kills an unrelated service that happens to be listening on port 8000. External links open in the system browser, Electron's Node integration stays disabled, and microphone permission is limited to the local Samir origin.
