#!/usr/bin/env python3
"""
launcher.py — Standalone desktop launcher for PyInstaller builds (Windows & macOS Apple Silicon).
Finds an available localhost port, starts FastAPI/Uvicorn, and opens the default browser automatically.
"""

import os
import socket
import sys
import threading
import time
import webbrowser

import uvicorn

from app import app


def find_free_port(preferred: int = 8000) -> int:
    for port in (preferred, 8001, 8080, 8765, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return s.getsockname()[1]
            except OSError:
                continue
    return 8000


def open_browser_when_ready(host: str, port: int, timeout: float = 15.0) -> None:
    url = f"http://{host}:{port}"
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection((host, port), timeout=0.4):
                time.sleep(0.25)
                webbrowser.open(url)
                return
        except OSError:
            time.sleep(0.2)


def main() -> None:
    host = "127.0.0.1"
    port = find_free_port(int(os.environ.get("PORT", "8000")))
    url = f"http://{host}:{port}"

    print("========================================================")
    print("  ⚡ GLITCH_CORE STUDIO v2.0 (Standalone)")
    print(f"  🌐 Abriendo en: {url}")
    print("  ⏹️  Cierra esta ventana (o pulsa Ctrl+C) para salir.")
    print("========================================================", flush=True)

    threading.Thread(
        target=open_browser_when_ready,
        args=(host, port),
        daemon=True,
    ).start()

    try:
        uvicorn.run(
            app,
            host=host,
            port=port,
            log_level="warning",
            access_log=False,
        )
    except KeyboardInterrupt:
        pass
    except Exception as exc:
        print(f"\n[ERROR] No se pudo iniciar el servidor: {exc}", file=sys.stderr)
        if sys.stdin and sys.stdin.isatty():
            input("Pulsa Enter para cerrar...")


if __name__ == "__main__":
    main()
