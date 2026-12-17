from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import Path
from typing import Any

import httpx

from app.config import APP_VERSION, DATA_DIR, GITHUB_REPO, ROOT_DIR, settings


def _parse_ver(tag: str) -> tuple[int, ...]:
    nums = re.findall(r"\d+", tag)
    return tuple(int(n) for n in nums) if nums else (0,)


async def check_latest_release() -> dict[str, Any]:
    """通过 GitHub Releases 重定向获取最新版本号（不消耗 REST API 限流配额）。"""
    latest_url = f"https://github.com/{GITHUB_REPO}/releases/latest"
    try:
        async with httpx.AsyncClient(timeout=12.0, follow_redirects=True) as client:
            resp = await client.get(latest_url, headers={"User-Agent": "Editorial-AI-Updater"})
            final_url = str(resp.url)
        m = re.search(r"/releases/tag/(v?[\d.]+)", final_url)
        if not m:
            return {
                "ok": False,
                "current_version": APP_VERSION,
                "error": "未检测到已发布的 Release 版本",
            }
        latest_tag = m.group(1)
        raw_download = f"https://github.com/{GITHUB_REPO}/releases/download/{latest_tag}/Editorial-AI-{latest_tag}-win64.zip"
        mirror = settings.update_mirror.strip()
        download_url = f"{mirror.rstrip('/')}/{raw_download}" if mirror else raw_download
        has_update = _parse_ver(latest_tag) > _parse_ver(APP_VERSION)
        return {
            "ok": True,
            "current_version": APP_VERSION,
            "latest_version": latest_tag,
            "has_update": has_update,
            "release_url": final_url,
            "download_url": download_url,
            "is_frozen": bool(getattr(sys, "frozen", False)),
        }
    except Exception as e:
        return {"ok": False, "current_version": APP_VERSION, "error": f"检查更新失败: {e}"}


async def download_and_apply_update(download_url: str, target_version: str) -> dict[str, Any]:
    """下载最新 Release zip，保留 data/ 与已有规则，后台替换程序本体并自动重启。"""
    if not getattr(sys, "frozen", False):
        return {
            "ok": False,
            "error": "当前为源码开发模式，请直接 git pull 更新（打包版 Editorial-AI.exe 支持一键自动更新）",
        }

    tmp_dir = DATA_DIR / "update_tmp"
    if tmp_dir.exists():
        shutil.rmtree(tmp_dir, ignore_errors=True)
    tmp_dir.mkdir(parents=True, exist_ok=True)
    zip_path = tmp_dir / f"Editorial-AI-{target_version}.zip"
    extract_dir = tmp_dir / "extracted"

    try:
        async with httpx.AsyncClient(timeout=300.0, follow_redirects=True) as client:
            async with client.stream("GET", download_url, headers={"User-Agent": "Editorial-AI-Updater"}) as resp:
                resp.raise_for_status()
                with zip_path.open("wb") as f:
                    async for chunk in resp.aiter_bytes(chunk_size=1024 * 256):
                        f.write(chunk)

        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extractall(extract_dir)

        src_root = extract_dir / "Editorial-AI"
        if not (src_root / "Editorial-AI.exe").exists():
            # 兼容压缩包直接根目录即为 exe 的情况
            src_root = extract_dir
        if not (src_root / "Editorial-AI.exe").exists():
            return {"ok": False, "error": "下载的压缩包中未找到 Editorial-AI.exe"}

        # 生成脱离主进程的 Windows 替换并重启脚本（100% 保留 data\）
        bat_path = tmp_dir / "apply_update.bat"
        pid = os.getpid()
        bat_content = f"""@echo off
chcp 65001 >nul
timeout /t 2 /nobreak >nul
taskkill /F /PID {pid} >nul 2>&1
timeout /t 1 /nobreak >nul
xcopy /E /Y /I "{src_root}\\_internal" "{ROOT_DIR}\\_internal" >nul
copy /Y "{src_root}\\Editorial-AI.exe" "{ROOT_DIR}\\Editorial-AI.exe" >nul
if exist "{src_root}\\skills" xcopy /E /Y /I /D "{src_root}\\skills" "{ROOT_DIR}\\skills" >nul
if exist "{src_root}\\knowledge" xcopy /E /Y /I /D "{src_root}\\knowledge" "{ROOT_DIR}\\knowledge" >nul
start "" "{ROOT_DIR}\\Editorial-AI.exe"
"""
        bat_path.write_text(bat_content, encoding="utf-8")

        subprocess.Popen(
            ["cmd", "/c", str(bat_path)],
            creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0),
        )

        # 延迟 1 秒优雅退出当前进程，确保 HTTP 响应已发回前端
        def _exit_soon() -> None:
            time.sleep(1.0)
            os._exit(0)

        threading.Thread(target=_exit_soon, daemon=True).start()
        return {"ok": True, "message": f"已下载 {target_version}，正在自动替换并重启（约 5 秒后自动刷新）..."}
    except Exception as e:
        return {"ok": False, "error": f"自动更新失败: {e}"}
