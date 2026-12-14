#!/usr/bin/env python3
"""打出 macOS / Windows 分享 zip。不启动护眼程序。"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

COMMON = (
    "启动说明.txt",
    "README.md",
    "VERSION",
    "requirements.txt",
    "config.json",
    "eye_care.py",
)
MAC_SCRIPTS = (
    "start_eye_care.sh",
    "stop_eye_care.sh",
    "start_eye_care.command",
)
WIN_SCRIPTS = (
    "start_eye_care.bat",
    "start_eye_care.ps1",
    "stop_eye_care.ps1",
)


def read_version() -> str:
    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise SystemExit(f"VERSION 格式不对: {version}")
    source = (ROOT / "eye_care.py").read_text(encoding="utf-8")
    match = re.search(r'^APP_VERSION = "([^"]+)"$', source, re.M)
    if not match or match.group(1) != version:
        raise SystemExit("APP_VERSION 与 VERSION 不一致")
    return version


def assert_config_unpaused() -> None:
    data = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise SystemExit("config.json 根节点必须是对象")
    if "pause_kind" in data or "pause_until" in data:
        raise SystemExit("config.json 不能写死暂停")


def git_commit() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return os.environ.get("GITHUB_SHA", "unknown")


def git_time() -> tuple[int, int, int, int, int, int]:
    try:
        stamp = subprocess.check_output(
            ["git", "log", "-1", "--format=%ci"], cwd=ROOT, text=True
        ).strip()
        date, clock, *_rest = stamp.split()
        year, month, day = (int(part) for part in date.split("-"))
        hour, minute, second = (int(part) for part in clock.split(":"))
        return (year, month, day, hour, minute, second)
    except (subprocess.CalledProcessError, FileNotFoundError, ValueError):
        return (1980, 1, 1, 0, 0, 0)


def check_tag(version: str) -> None:
    if os.environ.get("GITHUB_REF_TYPE") != "tag":
        return
    tag = os.environ.get("GITHUB_REF_NAME", "")
    if tag != f"v{version}":
        raise SystemExit(f"标签 {tag} 与 VERSION {version} 不一致")


def mac_notes(version: str, commit: str, folder: str) -> str:
    return f"""护眼锁屏助手（macOS）{version}

这个压缩包来自提交 {commit}。
版本见 VERSION：{version}。

config.json 只写了默认的 20 分钟 / 20 秒，没有写暂停。
要暂停时，启动之后在菜单里选「暂停 8 小时」「暂停 1 天」「暂停 3 天」或「永久暂停」。

需要本机已经有：
- macOS 12 或更新
- Python 3.11 或更新，并且能 import tkinter
  建议安装 python.org 的安装包，或在终端执行：brew install python-tk
- 不需要管理员权限。默认也不需要 pip

一步启动：
1. 解压这个 zip
2. 打开「终端」，cd 到解压出来的 {folder} 文件夹
3. 执行：

   ./start_eye_care.sh

出现「已通过 LaunchAgent 后台启动」就成功了。
菜单栏会显示剩余分钟，屏幕右下角还有悬浮倒计时。
这一步同时会写入登录后自动启动。

如果提示 Permission denied，先执行：

   chmod +x start_eye_care.sh stop_eye_care.sh start_eye_care.command

然后再执行 ./start_eye_care.sh。

如果系统提示文件来自未识别的开发者，在这个文件夹里执行：

   xattr -dr com.apple.quarantine .

然后再启动。

停止：菜单栏图标里选「退出」，或在同一文件夹执行 ./stop_eye_care.sh
更多选项见 README.md。
"""


def win_notes(version: str, commit: str, folder: str) -> str:
    text = f"""护眼锁屏助手（Windows）{version}

这个压缩包来自提交 {commit}。
版本见 VERSION：{version}。

config.json 只写了默认的 20 分钟 / 20 秒，没有写暂停。
要暂停时，启动之后在托盘菜单里选「暂停 8 小时」「暂停 1 天」「暂停 3 天」或「永久暂停」。

需要本机已经有：
- Windows 10 或更新，或 Windows Server 2022
- Python 3.11 或更新，并且能 import tkinter
  请安装 python.org 的官方安装包，安装时勾选 tcl/tk，并勾选 Add python.exe to PATH
  不要只用 Microsoft Store 里的 Python 占位符
- 不需要管理员权限。默认也不需要 pip

一步启动：
解压后进入 {folder}，双击 start_eye_care.bat

出现「已在后台启动护眼锁屏助手」就成功了。
任务栏托盘（有时在「隐藏的图标」里）会显示倒计时。
这一步同时会写入当前用户的登录自启，下次登录才再生效，不会立刻再开一份。

停止：托盘图标右键选「退出」。
也可以在本文件夹打开 PowerShell，执行 .\\stop_eye_care.ps1

更多选项见 README.md。
"""
    return text.replace("\n", "\r\n")


def release_notes(version: str, commit: str) -> str:
    return f"""护眼锁屏助手 **{version}**。

- 标签：`v{version}`
- 提交：`{commit}`
- 暂停已包含在程序里。安装包的 `config.json` 只有默认的 20 分钟 / 20 秒，没有预先暂停。

需要本机 Python 3.11 或更新，并且带 tkinter。不需要管理员权限，默认也不需要 pip。

- macOS：解压 `eye-care-pc-lock-macos-v{version}.zip`，进入该目录后执行 `./start_eye_care.sh`
- Windows：解压 `eye-care-pc-lock-windows-v{version}.zip`，双击 `start_eye_care.bat`

每个 zip 里有 `启动说明.txt`。
"""


def add_bytes(
    archive: zipfile.ZipFile,
    name: str,
    data: bytes,
    mode: int,
    when: tuple[int, int, int, int, int, int],
) -> None:
    info = zipfile.ZipInfo(filename=name, date_time=when)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.create_system = 3
    info.external_attr = (mode & 0xFFFF) << 16
    info.flag_bits |= 0x800
    archive.writestr(info, data)


def build_zip(
    dest: Path,
    folder: str,
    names: tuple[str, ...],
    payloads: dict[str, bytes],
    executable: set[str],
    when: tuple[int, int, int, int, int, int],
) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        dest.unlink()
    with zipfile.ZipFile(dest, "w") as archive:
        add_bytes(archive, folder + "/", b"", 0o40755, when)
        for name in names:
            mode = 0o100755 if name in executable else 0o100644
            add_bytes(archive, f"{folder}/{name}", payloads[name], mode, when)
    return dest


def package(dest_dir: Path) -> tuple[Path, Path, Path]:
    version = read_version()
    assert_config_unpaused()
    check_tag(version)
    commit = git_commit()
    when = git_time()
    mac_folder = f"eye-care-pc-lock-macos-v{version}"
    win_folder = f"eye-care-pc-lock-windows-v{version}"
    shared = {
        name: (ROOT / name).read_bytes()
        for name in ("README.md", "VERSION", "requirements.txt", "config.json", "eye_care.py")
    }
    mac_payload = dict(shared)
    win_payload = dict(shared)
    mac_payload["启动说明.txt"] = mac_notes(version, commit, mac_folder).encode("utf-8")
    win_payload["启动说明.txt"] = win_notes(version, commit, win_folder).encode("utf-8")
    for name in MAC_SCRIPTS:
        mac_payload[name] = (ROOT / name).read_bytes()
    for name in WIN_SCRIPTS:
        win_payload[name] = (ROOT / name).read_bytes()

    dest_dir.mkdir(parents=True, exist_ok=True)
    mac_zip = build_zip(
        dest_dir / f"{mac_folder}.zip",
        mac_folder,
        COMMON + MAC_SCRIPTS,
        mac_payload,
        set(MAC_SCRIPTS),
        when,
    )
    win_zip = build_zip(
        dest_dir / f"{win_folder}.zip",
        win_folder,
        COMMON + WIN_SCRIPTS,
        win_payload,
        set(),
        when,
    )
    notes = dest_dir / "release-notes.md"
    notes.write_text(release_notes(version, commit), encoding="utf-8")
    return mac_zip, win_zip, notes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="打出 macOS 和 Windows 分享 zip")
    parser.add_argument("--dest", default="dist", help="输出目录，默认 dist/")
    args = parser.parse_args(argv)
    mac_zip, win_zip, notes = package(Path(args.dest).resolve())
    print(mac_zip)
    print(win_zip)
    print(notes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
