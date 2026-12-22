"""
Smart container entrypoint that logs everything and uploads diagnostic logs to GitHub
so we can see exactly what happens inside Render's Docker container.
"""
import os
import sys
import time
import traceback
import base64
import json
import urllib.request
from pathlib import Path

GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "")
REPO_OWNER = "Altabet77"
REPO_NAME = "-"

log_lines = []

def log(msg):
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line, flush=True)
    log_lines.append(line)

def upload_log():
    try:
        content = "\n".join(log_lines).encode("utf-8")
        b64 = base64.b64encode(content).decode("ascii")
        url = f"https://api.github.com/repos/{REPO_OWNER}/{REPO_NAME}/contents/container_startup.log"
        
        # Check if file exists to get sha
        sha = None
        req = urllib.request.Request(url, headers={
            "Authorization": f"Bearer {GITHUB_TOKEN}",
            "User-Agent": "Samir-Diagnostic"
        })
        try:
            with urllib.request.urlopen(req) as r:
                sha = json.loads(r.read().decode()).get("sha")
        except Exception:
            pass

        data = {
            "message": "Update container_startup.log from Render container",
            "content": b64
        }
        if sha:
            data["sha"] = sha

        req_put = urllib.request.Request(
            url,
            data=json.dumps(data).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {GITHUB_TOKEN}",
                "User-Agent": "Samir-Diagnostic",
                "Content-Type": "application/json"
            },
            method="PUT"
        )
        with urllib.request.urlopen(req_put) as r_put:
            print(f">> Uploaded startup log to GitHub! Status: {r_put.status}", flush=True)
    except Exception as ex:
        print(f">> Failed to upload log to GitHub: {ex}", flush=True)

def main():
    log("=== SAMIR CLOUD CONTAINER STARTING ===")
    log(f"Python: {sys.version}")
    log(f"Working directory: {os.getcwd()}")
    log(f"Directory listing: {os.listdir('.')}")
    log(f"PORT env: {os.environ.get('PORT')}")
    log(f"DEFAULT_AI_PROVIDER env: {os.environ.get('DEFAULT_AI_PROVIDER')}")

    # Test importing app.main
    log("Testing import app.main...")
    try:
        import app.main
        log("✅ Import app.main succeeded!")
    except Exception as e:
        log("❌ FATAL: Failed to import app.main!")
        log(traceback.format_exc())
        upload_log()
        sys.exit(1)

    port = int(os.environ.get("PORT", 10000))
    host = "0.0.0.0"
    log(f"Starting uvicorn on {host}:{port}...")
    upload_log()

    try:
        import uvicorn
        uvicorn.run("app.main:app", host=host, port=port, log_level="info")
    except Exception as e:
        log("❌ FATAL: Uvicorn crashed!")
        log(traceback.format_exc())
        upload_log()
        sys.exit(1)

if __name__ == "__main__":
    main()
