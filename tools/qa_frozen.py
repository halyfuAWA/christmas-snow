"""临时 QA：对打包后的 dist/ChristmasSnow.exe 做真实桌面端到端验证。"""
from __future__ import annotations

import atexit
import ctypes
import ctypes.wintypes as wt
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from PIL import ImageGrab

ROOT = Path(__file__).resolve().parent.parent
EXE = ROOT / "dist" / "ChristmasSnow.exe"
OUT = ROOT / ".testdata" / "frozen"
OUT.mkdir(parents=True, exist_ok=True)

user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.SetProcessDPIAware()

GWL_STYLE = -16
GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000
WS_EX_NOACTIVATE = 0x08000000
WM_CLOSE = 0x0010

user32.GetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int]
user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.restype = ctypes.c_int
user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetClassNameW.restype = ctypes.c_int
user32.IsWindowVisible.argtypes = [wt.HWND]
user32.IsWindowVisible.restype = wt.BOOL
user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
user32.GetWindowRect.restype = wt.BOOL
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindowThreadProcessId.restype = wt.DWORD
user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.PostMessageW.restype = wt.BOOL
user32.GetForegroundWindow.restype = wt.HWND
user32.WindowFromPoint.argtypes = [wt.POINT]
user32.WindowFromPoint.restype = wt.HWND
WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)


class POINT(ctypes.Structure):
    _fields_ = [("x", wt.LONG), ("y", wt.LONG)]


def win_title(h: int) -> str:
    buf = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(h, buf, 512)
    return buf.value


def win_class(h: int) -> str:
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(h, buf, 256)
    return buf.value


def win_rect(h: int) -> tuple[int, int, int, int]:
    r = wt.RECT()
    user32.GetWindowRect(h, ctypes.byref(r))
    return (r.left, r.top, r.right - r.left, r.bottom - r.top)


def win_pid(h: int) -> int:
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
    return int(pid.value)


def enum_windows() -> list[int]:
    out: list[int] = []

    @WNDENUMPROC
    def cb(h, _l):
        out.append(h)
        return True

    user32.EnumWindows(cb, 0)
    return out


def find_overlays() -> list[int]:
    res = []
    for h in enum_windows():
        if user32.IsWindowVisible(h) and win_title(h).startswith("ChristmasSnowOverlay"):
            res.append(h)
    return res


def find_panels() -> list[int]:
    res = []
    for h in enum_windows():
        if user32.IsWindowVisible(h) and win_title(h) == "圣诞雪夜" and "ChristmasSnowOverlay" not in win_title(h):
            cls = win_class(h)
            if "Qt" in cls:
                res.append(h)
    return res


def snap(name: str, bbox: tuple[int, int, int, int]) -> None:
    ImageGrab.grab(bbox=bbox).save(OUT / name)


def read_log(data_dir: Path) -> str:
    p = data_dir / "logs" / "app.log"
    return p.read_text(encoding="utf-8", errors="replace") if p.exists() else ""


def wait_until(fn, timeout: float, interval: float = 0.15):
    end = time.time() + timeout
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(interval)
    return None


def fresh_dir(name: str) -> Path:
    d = OUT / name
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    return d


_PROCS: list[subprocess.Popen] = []


def _cleanup_procs() -> None:
    for _p in list(_PROCS):
        if _p.poll() is None:
            kill_tree(_p)


atexit.register(_cleanup_procs)


def launch(data_dir: Path) -> subprocess.Popen:
    env = dict(os.environ)
    env["CHRISTMAS_SNOW_DATA_DIR"] = str(data_dir)
    p = subprocess.Popen([str(EXE)], env=env, cwd=str(EXE.parent), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    _PROCS.append(p)
    return p


def kill_tree(p: subprocess.Popen) -> None:
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        p.wait(timeout=8)
    except Exception:
        pass


def dump_log_highlights(log: str) -> None:
    for line in log.splitlines():
        if any(k in line for k in ("启动", "设备", "雪花层", "载入曲目", "播放状态：", "启动完成", "实例", "隐藏到托盘", "显示控制面板", "ERROR", "WARNING", "退出")):
            print("   LOG|", line[20:])


def main() -> None:
    fails: list[str] = []

    def check(name: str, cond: bool, detail: str = "") -> None:
        print(("PASS " if cond else "FAIL ") + name + ((" | " + detail) if detail else ""))
        if not cond:
            fails.append(name)

    print("EXE:", EXE, f"{EXE.stat().st_size / 1e6:.1f} MB")
    leftovers = find_overlays() + find_panels()
    if leftovers:
        print("WARN 发现残留窗口，先清理：", [(hex(h), win_title(h), win_pid(h)) for h in leftovers])
        for h in leftovers:
            user32.PostMessageW(h, WM_CLOSE, 0, 0)
        time.sleep(1.0)

    # ---------- 场景 1：默认配置首次启动 ----------
    d1 = fresh_dir("default")
    t0 = time.time()
    p1 = launch(d1)
    panel = wait_until(lambda: (find_panels() or [None])[0], 30.0)
    t_panel = time.time() - t0
    check("首次启动出现控制面板", panel is not None, f"耗时 {t_panel:.2f}s")
    if panel is None:
        print(read_log(d1))
        raise SystemExit(1)
    overlay = wait_until(lambda: (find_overlays() or [None])[0], 8.0)
    check("出现全屏雪花层", overlay is not None)
    check("面板与雪花层属于同一进程", bool(overlay) and win_pid(panel) == win_pid(overlay), f"pid={win_pid(panel)}")

    time.sleep(4.2)  # 等待完成自动播放与渲染

    # 1.1 雪花层窗口属性
    ex = user32.GetWindowLongPtrW(overlay, GWL_EXSTYLE)
    style = user32.GetWindowLongPtrW(overlay, GWL_STYLE)
    print(f"   overlay hwnd={hex(overlay)} class={win_class(overlay)} style={hex(style & 0xFFFFFFFF)} exstyle={hex(ex & 0xFFFFFFFF)} rect={win_rect(overlay)}")
    check("雪花层 点击穿透(WS_EX_TRANSPARENT)", bool(ex & WS_EX_TRANSPARENT))
    check("雪花层 分层(WS_EX_LAYERED)", bool(ex & WS_EX_LAYERED))
    check("雪花层 工具窗(WS_EX_TOOLWINDOW)", bool(ex & WS_EX_TOOLWINDOW))
    check("雪花层 不激活(WS_EX_NOACTIVATE)", bool(ex & WS_EX_NOACTIVATE))
    check("雪花层 不出现在任务栏(无 WS_EX_APPWINDOW)", not (ex & WS_EX_APPWINDOW))
    check("雪花层 置顶(WS_EX_TOPMOST)", bool(ex & WS_EX_TOPMOST))
    check("雪花层 覆盖全屏 2560x1440", win_rect(overlay) == (0, 0, 2560, 1440), str(win_rect(overlay)))

    # 1.2 面板属性
    pr = win_rect(panel)
    print(f"   panel hwnd={hex(panel)} class={win_class(panel)} rect={pr}")
    check("控制面板尺寸合理(约 512 宽)", 500 <= pr[2] <= 530 and 320 <= pr[3] <= 420, str(pr))

    # 1.3 鼠标命中测试：雪花层不拦截任何点击
    pts = [(80, 80), (640, 360), (1280, 720), (1920, 1080), (2400, 200), (2500, 1380), (1280, 40)]
    hits = []
    for x, y in pts:
        h = user32.WindowFromPoint(wt.POINT(x, y))
        hits.append((x, y, hex(h) if h else "0", win_title(h), bool(h) and (h == overlay or win_pid(h) == win_pid(panel))))
    leak = [t for t in hits if t[4]]
    check("鼠标命中测试均不落在雪花层/本程序窗口", not leak, str(hits))
    check("前台窗口不是雪花层", user32.GetForegroundWindow() != overlay, f"fg={hex(user32.GetForegroundWindow())}")

    # 1.4 截图与日志
    snap("01_default_screen.png", (0, 0, 2560, 1440))
    snap("01_default_panel.png", (max(0, pr[0] - 16), max(0, pr[1] - 16), min(2560, pr[0] + pr[2] + 16), min(1440, pr[1] + pr[3] + 16)))
    log1 = read_log(d1)
    dump_log_highlights(log1)
    check("日志标记 frozen=True", "frozen=True" in log1)
    check("启动完成 tracks=4 custom=False", bool(re.search(r"启动完成：.*tracks=4 start=0 custom=False snow=True", log1)))
    check("已自动开始播放", "播放状态：playing" in log1)
    check("已载入内置曲目 01_jingle_bells", "01_jingle_bells.mp3" in log1)
    check("检测到真实音频输出设备", "音频输出设备：" in log1 and "未检测到" not in log1)
    check("首次启动控制面板成为前台窗口(可用快捷键)", user32.GetForegroundWindow() == panel, f"fg={win_title(user32.GetForegroundWindow())!r}")

    # ---------- 场景 1.5：拖动面板标题区移动窗口，应合并保存配置 ----------
    if not (d1 / "config.json").exists():
        sx, sy = pr[0] + 200, pr[1] + 18
        user32.SetCursorPos(sx, sy)
        time.sleep(0.1)
        user32.mouse_event(0x0002, 0, 0, 0, 0)  # LEFTDOWN
        time.sleep(0.08)
        for i in range(1, 13):
            user32.SetCursorPos(sx - 25 * i, sy - 17 * i)
            time.sleep(0.02)
        time.sleep(0.1)
        user32.mouse_event(0x0004, 0, 0, 0, 0)  # LEFTUP
        time.sleep(1.0)
    pr_after = win_rect(panel)
    print("   panel rect after drag:", pr_after)
    check("拖动面板后位置发生移动", (pr_after[0], pr_after[1]) != (pr[0], pr[1]), f"{pr[:2]} -> {pr_after[:2]}")
    cfg = d1 / "config.json"
    cfg_ok = cfg.exists() and f'"panel_x": {pr_after[0]}' in cfg.read_text(encoding="utf-8") and f'"panel_y": {pr_after[1]}' in cfg.read_text(encoding="utf-8")
    check("拖动后自动保存面板坐标到 config.json", cfg_ok, cfg.read_text(encoding="utf-8").replace("\n", " ")[:170] if cfg.exists() else "config.json 不存在")
    check("拖动后雪花层仍覆盖全屏且穿透", bool(find_overlays()) and win_rect(find_overlays()[0]) == (0, 0, 2560, 1440))
    pr = pr_after

    # ---------- 场景 2：第二实例唤醒 ----------
    t2 = time.time()
    p2 = launch(d1)
    try:
        rc2 = p2.wait(timeout=25)
    except subprocess.TimeoutExpired:
        kill_tree(p2)
        rc2 = -999
    dt2 = time.time() - t2
    log2 = read_log(d1)
    check("第二实例自动退出(rc=0)", rc2 == 0, f"rc={rc2} 耗时 {dt2:.2f}s")
    check("第二实例日志提示唤醒已有实例", "检测到已运行的实例" in log2)
    check("仍只有一个雪花层", len(find_overlays()) == 1, str(len(find_overlays())))
    check("仍只有一个控制面板", len(find_panels()) == 1, str(len(find_panels())))
    check("第一实例仍在运行", p1.poll() is None)

    # ---------- 场景 3：关闭面板=隐藏到托盘，雪花继续；再次启动唤回 ----------
    user32.PostMessageW(panel, WM_CLOSE, 0, 0)
    hidden = wait_until(lambda: not user32.IsWindowVisible(panel), 4.0)
    time.sleep(0.8)
    check("点击关闭后面板隐藏到托盘", bool(hidden) and not user32.IsWindowVisible(panel))
    check("隐藏后雪花层仍显示", bool(find_overlays()) and user32.IsWindowVisible(overlay))
    log3 = read_log(d1)
    check("日志记录 隐藏到系统托盘", "隐藏到系统托盘" in log3)
    snap("02_tray_hidden_screen.png", (0, 0, 2560, 1440))

    p3 = launch(d1)
    try:
        rc3 = p3.wait(timeout=25)
    except subprocess.TimeoutExpired:
        kill_tree(p3)
        rc3 = -999
    shown = wait_until(lambda: user32.IsWindowVisible(panel), 6.0)
    time.sleep(1.2)
    check("再次启动可唤回并显示面板", rc3 == 0 and bool(shown), f"rc={rc3} visible={bool(shown)}")
    log4 = read_log(d1)
    check("日志记录 显示控制面板", "显示控制面板" in log4)
    snap("03_restored_screen.png", (0, 0, 2560, 1440))
    pr2 = win_rect(panel)
    snap("03_restored_panel.png", (max(0, pr2[0] - 16), max(0, pr2[1] - 16), min(2560, pr2[0] + pr2[2] + 16), min(1440, pr2[1] + pr2[3] + 16)))

    # 面板置顶属性
    pex = user32.GetWindowLongPtrW(panel, GWL_EXSTYLE)
    print(f"   panel exstyle={hex(pex & 0xFFFFFFFF)}")
    check("控制面板置顶显示", bool(pex & WS_EX_TOPMOST))
    check("再次启动唤回后面板位于前台(雪花层不抢焦点)", user32.GetForegroundWindow() == panel, f"fg={win_title(user32.GetForegroundWindow())!r}")

    # 托盘图标窗口（Qt 的 QSystemTrayIcon 消息窗口，类名含 TrayIconMessageWindow）
    tray_hits = [h for h in enum_windows() if "TrayIconMessageWindow" in win_class(h) and win_pid(h) == win_pid(panel)]
    print("   tray windows:", [(win_class(h), win_title(h)) for h in tray_hits])
    check("已创建系统托盘图标窗口", len(tray_hits) > 0)

    # ---------- 场景 4：结束进程，确认窗口清理 ----------
    kill_tree(p1)
    time.sleep(1.0)
    check("结束后窗口全部消失", not find_overlays() and not find_panels(), f"overlays={find_overlays()} panels={find_panels()}")
    print("---- full log tail ----")
    print("\n".join(log4.splitlines()[-14:]))

    # ---------- 场景 5：配置持久化（预设自定义音量/浓度/关闭雪花/面板位置）重启 ----------
    d5 = fresh_dir("preset")
    (d5 / "config.json").write_text(
        '{"volume": 17, "muted": true, "snow_enabled": false, "snow_density": "heavy", "playlist": [], "track_index": 0, "panel_x": 240, "panel_y": 180, "last_music_dir": ""}',
        encoding="utf-8",
    )
    t5 = time.time()
    p5 = launch(d5)
    panel5 = wait_until(lambda: (find_panels() or [None])[0], 30.0)
    time.sleep(3.0)
    check("预设配置启动出现面板", panel5 is not None, f"耗时 {time.time() - t5:.2f}s")
    if panel5:
        r5 = win_rect(panel5)
        print("   preset panel rect:", r5)
        # 预设坐标为逻辑坐标（dpr=1.0），容许窗口管理器少量偏差
        check("面板恢复到保存的位置(240,180 附近)", abs(r5[0] - 240) <= 24 and abs(r5[1] - 180) <= 24, str(r5[:2]))
    overlays5 = find_overlays()
    check("snow_enabled=false 时不创建雪花层", len(overlays5) == 0, str(len(overlays5)))
    log5 = read_log(d5)
    dump_log_highlights(log5)
    check("预设配置下仍自动开始播放", "播放状态：playing" in log5)
    snap("04_preset_screen.png", (0, 0, 2560, 1440))
    if panel5:
        r5b = win_rect(panel5)
        snap("04_preset_panel.png", (max(0, r5b[0] - 16), max(0, r5b[1] - 16), min(2560, r5b[0] + r5b[2] + 16), min(1440, r5b[1] + r5b[3] + 16)))
    kill_tree(p5)
    time.sleep(0.8)

    print("\n==== 冻结版 QA 结果：", "ALL PASS" if not fails else f"{len(fails)} FAILED: {fails}")
    if fails:
        sys.exit(2)


if __name__ == "__main__":
    main()
