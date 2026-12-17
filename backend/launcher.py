from __future__ import annotations

import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path

import uvicorn

# 确保非 frozen 环境下直接运行也能导入 app
if not getattr(sys, "frozen", False):
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.main import app


def find_free_port(start: int = 8000) -> int:
    for port in range(start, start + 50):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    return start


def main() -> None:
    port = find_free_port(8000)
    url = f"http://127.0.0.1:{port}"
    print("==============================================")
    print("  Editorial AI · 出版编校与权威核验工作台")
    print(f"  本地地址: {url}")
    print("  关闭此窗口即可退出程序")
    print("==============================================")

    def open_browser() -> None:
        time.sleep(1.3)
        webbrowser.open(url)

    threading.Thread(target=open_browser, daemon=True).start()
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
