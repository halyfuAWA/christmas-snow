"""程序入口：日志、单实例、Qt 应用初始化。"""
from __future__ import annotations

import ctypes
import getpass
import hashlib
import logging
import sys
from logging.handlers import RotatingFileHandler

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMessageBox

from . import APP_NAME, __version__
from .icons import app_icon
from .paths import data_dir, is_frozen, log_dir

log = logging.getLogger(__name__)


def setup_logging() -> None:
    root = logging.getLogger()
    if getattr(root, "_christmas_snow_configured", False):
        return
    root.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
    try:
        fh = RotatingFileHandler(log_dir() / "app.log", maxBytes=512 * 1024, backupCount=2, encoding="utf-8")
        fh.setFormatter(fmt)
        root.addHandler(fh)
    except OSError:
        pass
    if sys.stderr is not None:
        sh = logging.StreamHandler(sys.stderr)
        sh.setFormatter(fmt)
        root.addHandler(sh)
    root._christmas_snow_configured = True  # type: ignore[attr-defined]


def _set_windows_app_id() -> None:
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ChristmasSnow.Desktop.1")
        except Exception:
            pass


def _instance_server_name() -> str:
    try:
        user = getpass.getuser() or "user"
    except Exception:
        user = "user"
    digest = hashlib.md5(user.encode("utf-8", errors="ignore")).hexdigest()[:8]
    return f"ChristmasSnow_SingleInstance_v2_{digest}"


def _wake_existing_instance(name: str) -> bool:
    probe = QLocalSocket()
    probe.connectToServer(name)
    if not probe.waitForConnected(250):
        return False
    try:
        probe.write(b"show\n")
        probe.flush()
        probe.waitForBytesWritten(300)
        probe.disconnectFromServer()
    except Exception:
        pass
    return True


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv if argv is None else argv)
    if "--version" in args:
        try:
            print(f"ChristmasSnow {__version__}")
        except Exception:
            pass
        return 0

    _set_windows_app_id()
    setup_logging()
    log.info("========== 启动 %s v%s (frozen=%s, data=%s) ==========", APP_NAME, __version__, is_frozen(), data_dir())

    try:
        QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    except Exception:
        pass

    app = QApplication(args)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setOrganizationName("ChristmasSnow")
    app.setApplicationVersion(__version__)
    app.setWindowIcon(app_icon())
    app.setQuitOnLastWindowClosed(False)
    try:
        app.setStyle("Fusion")
    except Exception:
        pass

    server_name = _instance_server_name()
    if _wake_existing_instance(server_name):
        log.info("检测到已运行的实例，已唤醒其控制面板，本次启动退出")
        return 0

    QLocalServer.removeServer(server_name)
    server = QLocalServer()
    try:
        server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
    except Exception:
        pass
    if not server.listen(server_name):
        log.warning("单实例服务监听失败：%s，将不启用单实例保护", server.errorString())

    controller = None
    try:
        from .application import ChristmasSnowApplication

        controller = ChristmasSnowApplication(app, local_server=server)
        if server.isListening():
            server.newConnection.connect(controller._on_second_instance)
        return int(app.exec())
    except Exception as exc:  # pragma: no cover - 启动期致命错误
        log.exception("应用运行失败")
        try:
            QMessageBox.critical(
                None,
                APP_NAME,
                f"圣诞雪夜启动失败：{exc}\n\n详细信息已写入日志：\n{log_dir() / 'app.log'}",
            )
        except Exception:
            pass
        return 1
    finally:
        if controller is not None:
            controller._cleanup()
        try:
            server.close()
        except Exception:
            pass


if __name__ == "__main__":
    raise SystemExit(main())
