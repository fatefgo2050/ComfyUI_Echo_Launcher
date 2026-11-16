"""ComfyUI Echo 启动器入口（PySide6 图形界面）。

    python main.py            启动图形界面
    python main_cli.py --help 查看无界面子命令（自检 / 扫描 / 连通性 …）
"""
from __future__ import annotations

import os
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)


def main() -> int:
    # 隐藏入口：在独立进程里做「节点映射」全量扫描，供 core/nodemap 子进程调用。
    # 必须放在 import Qt 之前 —— 子进程不该为了一次扫描去加载 Qt。
    # 大插件源码（如 1.1MB 的 Comfly.py）单次 ast.parse 会独占 GIL ~1.7 秒，
    # 放主进程会把 GUI 卡住，所以扫描整体挪到这里跑。
    if len(sys.argv) >= 3 and sys.argv[1] == "--nodemap-scan":
        import json
        from comfyui_echo.core import nodemap
        mapping, failed = nodemap._scan_nodes_parallel(sys.argv[2])
        # ensure_ascii=True（默认）→ 纯 ASCII 传输，跨进程/跨控制台编码都不怕中文节点名
        print(nodemap._SCAN_SENTINEL + json.dumps([mapping, failed]))
        return 0

    from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication

    from comfyui_echo import APP_TITLE
    from comfyui_echo.ui import style
    from comfyui_echo.ui.main_window import MainWindow

    app = QApplication(sys.argv)
    app.setApplicationName(APP_TITLE)
    # 注意：**不要** setApplicationDisplayName —— Windows 会把它拼到每个对话框标题后面，
    # 变成「确认删除 - ComfyUI Echo 启动器 v0.1.1」。主窗口标题自己 setWindowTitle 即可。

    # Windows 任务栏身份（AppUserModelID）。
    # 不设的话，onefile 启动器解压出的子进程会被 Windows 并到「宿主进程」名下分组，
    # 任务栏/固定到任务栏用的是那个身份对应的图标，而不是我们自己的。
    # ⚠ 这个 ID 必须**跨版本固定**（不带版本号），否则用户固定的任务栏项每次更新都会失效。
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "ComfyUI.Echo.Launcher")
        except Exception:
            pass

    # Qt 的官方中文翻译**必须显式加载**，否则 Qt 标准控件的文字全是英文 ——
    # 行编辑右键菜单（撤销 / 复制 / 粘贴…）、QMessageBox 的 Yes/No、文件对话框都算。
    # ⚠ Qt6 已把基础翻译合并进 `qt_zh_CN.qm`（Qt5 时代的 `qtbase_zh_CN` 已不存在），
    #   所以是 load(..., "qt", "_", <translations 目录>)。
    # ⚠ 必须留着这个引用（这里挂在 app 上）—— QTranslator 一旦被回收，翻译就失效。
    qt_zh = QTranslator(app)
    if qt_zh.load(QLocale(QLocale.Chinese, QLocale.China), "qt", "_",
                  QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
        app.installTranslator(qt_zh)

    style.apply(app)

    # 图标复用 Echo 的资源（蓝底白字标）。
    # ⚠ 路径**必须**取 echo_launcher.RESOURCE_DIR，不能用上面的 BASE_DIR ——
    #   冻结态（PyInstaller onefile）下 __file__ 指向临时解压目录 _MEIPASS，
    #   而 resources/ 是**外置**在 exe 旁边的（见 build_release.copy_resources，
    #   打包参数里没有 --add-data，包里只有代码）。用 BASE_DIR 时两次 isfile 全 False，
    #   setWindowIcon 一次都没执行 —— 主窗口、所有二级对话框、任务栏按钮于是
    #   一起退回系统默认图标（用户 2026-10-22 报「任务栏图标不显示」）。
    #   RESOURCE_DIR 的解析顺序：exe 旁 resources/ → 包内 payload（源码态=项目根）。
    from echo_launcher import RESOURCE_DIR

    for name in ("echo_white.ico", "echo_logo.png"):
        icon_path = os.path.join(RESOURCE_DIR, name)
        if os.path.isfile(icon_path):
            app.setWindowIcon(QIcon(icon_path))
            break

    win = MainWindow()

    # 退出兜底：closeEvent 里已经收敛过一遍后台线程，但事件循环也可能从
    # 别的路径退出（app.quit() / 最后一个窗口没了 / 托盘菜单）。QThread 在
    # run() 还没返回时被 Python 回收 → Windows 上直接 abort（0xC0000409），
    # 所以这里再兜一次，成本几乎为零（_workers 通常已经空了）。
    def _shutdown():
        try:
            return win.ctx.shutdown_workers()
        except Exception:
            return []

    app.aboutToQuit.connect(lambda: _shutdown())

    win.show()
    rc = app.exec()
    # exec() 返回后事件循环已经停了，closeEvent 不一定跑过（比如 quit()），
    # 再收一次。
    left = _shutdown()
    if left:
        # 还有线程在跑（协作式 stop() 挡不住的在途系统调用，比如卡住的网络读）。
        # 此时**绝对不能**让解释器正常退出：Python 收尾会析构 QThread，而
        # Qt 对"销毁运行中的 QThread"的处理是 abort（0xC0000409），用户看到
        # 的就是"关窗口后闪退"。os._exit 跳过所有析构器与 atexit，直接交还
        # 操作系统 —— 这些线程本来就已无 UI、无落盘，杀掉它们没有副作用。
        try:
            sys.stdout.flush()
            sys.stderr.flush()
        except Exception:
            pass
        os._exit(rc)
    return rc


if __name__ == "__main__":
    sys.exit(main())
