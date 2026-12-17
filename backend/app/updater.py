from __future__ import annotations

import asyncio
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import zipfile
from typing import Any

import httpx

from app.config import APP_VERSION, DATA_DIR, GITHUB_REPO, ROOT_DIR, settings

UPDATE_STATE: dict[str, Any] = {
    "phase": "idle",  # idle | downloading | extracting | restarting | error
    "percent": 0,
    "downloaded_mb": 0.0,
    "total_mb": 0.0,
    "target_version": "",
    "message": "",
    "error": "",
}


def _parse_ver(tag: str) -> tuple[int, ...]:
    nums = re.findall(r"\d+", tag)
    return tuple(int(n) for n in nums) if nums else (0,)


def get_update_progress() -> dict[str, Any]:
    return dict(UPDATE_STATE)


async def check_latest_release() -> dict[str, Any]:
    """通过 GitHub Releases 重定向获取最新版本号（不消耗 REST API 限流配额）。"""
    latest_url = f"https://github.com/{GITHUB_REPO}/releases/latest"
    try:
        async with httpx.AsyncClient(timeout=12.0, follow_redirects=True) as client:
            resp = await client.get(latest_url, headers={"User-Agent": "Editorial-AI-Updater"})
            final_url = str(resp.url)
        m = re.search(r"/releases/tag/(v?[\d.]+)", final_url)
        if not m:
            return {"ok": False, "current_version": APP_VERSION, "error": "未检测到已发布的 Release 版本"}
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


async def start_update_background(download_url: str, target_version: str) -> dict[str, Any]:
    """异步启动下载与更新任务并立刻返回，前端通过 /api/update/progress 实时显示进度条。"""
    if not getattr(sys, "frozen", False):
        return {
            "ok": False,
            "error": "当前为源码开发模式，请直接 git pull 更新（打包版 Editorial-AI.exe 支持一键自动更新）",
        }
    if UPDATE_STATE["phase"] in ("downloading", "extracting", "restarting"):
        return {"ok": True, "message": "更新任务已在后台进行中"}

    UPDATE_STATE.update({
        "phase": "downloading",
        "percent": 1,
        "downloaded_mb": 0.0,
        "total_mb": 0.0,
        "target_version": target_version,
        "message": f"开始连接下载 {target_version}...",
        "error": "",
    })
    asyncio.create_task(_run_update_task(download_url, target_version))
    return {"ok": True, "message": "已开始后台下载更新"}


async def _run_update_task(download_url: str, target_version: str) -> None:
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
                total_bytes = int(resp.headers.get("content-length") or 0)
                downloaded = 0
                UPDATE_STATE["total_mb"] = round(total_bytes / (1024 * 1024), 1)
                with zip_path.open("wb") as f:
                    async for chunk in resp.aiter_bytes(chunk_size=1024 * 256):
                        f.write(chunk)
                        downloaded += len(chunk)
                        dl_mb = round(downloaded / (1024 * 1024), 1)
                        pct = min(84, int((downloaded / total_bytes) * 84)) if total_bytes > 0 else min(80, int(dl_mb))
                        UPDATE_STATE.update({
                            "phase": "downloading",
                            "percent": max(1, pct),
                            "downloaded_mb": dl_mb,
                            "message": f"下载中 {dl_mb} / {UPDATE_STATE['total_mb'] or '?'} MB",
                        })

        UPDATE_STATE.update({"phase": "extracting", "percent": 86, "message": "下载完成，正在解压..."})
        with zipfile.ZipFile(zip_path, "r") as zf:
            members = zf.infolist()
            total_m = max(1, len(members))
            for idx, m in enumerate(members, start=1):
                zf.extract(m, extract_dir)
                if idx % 40 == 0 or idx == total_m:
                    UPDATE_STATE["percent"] = 86 + int((idx / total_m) * 11)
                    UPDATE_STATE["message"] = f"解压中 ({idx}/{total_m})..."

        src_root = extract_dir / "Editorial-AI"
        if not (src_root / "Editorial-AI.exe").exists():
            src_root = extract_dir
        if not (src_root / "Editorial-AI.exe").exists():
            raise RuntimeError("下载的压缩包中未找到 Editorial-AI.exe")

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

        UPDATE_STATE.update({"phase": "restarting", "percent": 100, "message": "正在替换程序并重启，马上自动刷新..."})
        subprocess.Popen(
            ["cmd", "/c", str(bat_path)],
            creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0),
        )

        def _exit_soon() -> None:
            time.sleep(1.5)
            os._exit(0)

        threading.Thread(target=_exit_soon, daemon=True).start()
    except Exception as e:
        UPDATE_STATE.update({
            "phase": "error",
            "error": f"自动更新失败: {e}",
            "message": f"更新失败: {e}",
        })
