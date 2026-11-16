#!/usr/bin/env python
"""把 ECHO logo 的三种形态导出为通用格式（SVG / 多尺寸 PNG / ICO）。

给项目外的软件（设计工具、其它项目、文档）直接使用。

形态定义见 `comfyui_echo/core/brand.py`（色值与尺寸常量的唯一来源）：
  full     白色圆角填充 + 银边 + 字标 —— 图标场合（托盘 / exe 图标）
  outline  摘掉白色填充、保留银边 + 字标 —— 界面内嵌默认
  none     连银边也摘掉，只剩字标

SVG 变体用与 `ui/widgets.logo_renderer` 相同的标记摘除法生成，
不另写一份几何 —— 改 `resources/echo_logo.svg` 后重跑本脚本即可。

用法：
    python tools/export_logo_pack.py [目标目录]
默认目标目录：<用户主目录>/logo_pack/ECHO
输出结构：<目标目录>/<形态>/ 各含 echo-<形态>.svg + 11 档 PNG + 1 个 ICO

注意：echo_logo.svg 里没有任何 <text>（字标全是几何图元），
所以 offscreen 平台渲染不存在字体度量失真问题，可以安全使用。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from comfyui_echo.core import brand  # noqa: E402

SRC_SVG = PROJECT_ROOT / "resources" / brand.LOGO_SVG

# 位图尺寸（沿用项目内的既有一组档位）
PNG_SIZES = [16, 20, 24, 32, 40, 48, 64, 96, 128, 256, 512]
# ICO 内嵌帧尺寸。⚠ Pillow 写 ICO 时会丢弃 20/40 这类非标准帧
# （实测只保留 16/24/32/48/64/128/256），所以这里直接按实际输出列。
ICO_SIZES = [16, 24, 32, 48, 64, 128, 256]

FRAME_DESC = {
    "full": "白底圆角方块 + 银边 + ECHO 字标",
    "outline": "无白底，只留银边 + ECHO 字标",
    "none": "仅 ECHO 字标，无底无边",
}


def strip_block(text: str, begin: str, end: str) -> str:
    """整段摘除 begin/end 标记之间的内容（与 ui/widgets._strip 同逻辑）。"""
    i = text.find(begin)
    if i < 0:
        return text
    j = text.find(end, i)
    if j < 0:
        return text
    return text[:i] + text[j + len(end):]


def frame_svg(frame: str) -> str:
    text = SRC_SVG.read_text(encoding="utf-8")
    if frame != "full":
        text = strip_block(text, brand.TILE_BG_BEGIN, brand.TILE_BG_END)
    if frame == "none":
        text = strip_block(text, brand.TILE_BORDER_BEGIN, brand.TILE_BORDER_END)
    return text


def render_png(svg_text: str, size: int, out: Path) -> None:
    from PySide6.QtCore import QByteArray
    from PySide6.QtGui import QGuiApplication, QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer

    app = QGuiApplication.instance() or QGuiApplication([])
    renderer = QSvgRenderer(QByteArray(svg_text.encode("utf-8")))
    if not renderer.isValid():
        raise RuntimeError(f"SVG 渲染器无效（frame 文本损坏？）")
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(0)  # 全透明底
    painter = QPainter(img)
    renderer.render(painter)
    painter.end()
    if not img.save(str(out), "PNG"):
        raise RuntimeError(f"PNG 保存失败: {out}")


def make_ico(png_paths: list[Path], out: Path) -> None:
    import time

    from PIL import Image

    imgs = [Image.open(p).convert("RGBA") for p in png_paths]
    # Windows 上偶发 open("w+b") 报 Errno 22（多为文件刚被移动/索引器短暂占用），
    # 2026-10-21 实测遇到一次；重试即可，不必改写法。
    for attempt in range(3):
        try:
            imgs[-1].save(out, format="ICO", append_images=imgs[:-1])
            return
        except OSError:
            if attempt == 2:
                raise
            time.sleep(0.3)


def main() -> None:
    default_out = Path.home() / "logo_pack" / "ECHO"
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else default_out
    out_dir.mkdir(parents=True, exist_ok=True)

    for frame, desc in FRAME_DESC.items():
        sub = out_dir / frame
        sub.mkdir(parents=True, exist_ok=True)
        svg_text = frame_svg(frame)
        (sub / f"echo-{frame}.svg").write_text(svg_text, encoding="utf-8")
        for size in PNG_SIZES:
            render_png(svg_text, size, sub / f"echo-{frame}-{size}.png")
        make_ico(
            [sub / f"echo-{frame}-{s}.png" for s in ICO_SIZES],
            sub / f"echo-{frame}.ico",
        )
        print(f"[ok] {frame:8s} -> {sub}  ({desc})")
    print(f"完成 -> {out_dir}")


if __name__ == "__main__":
    main()
