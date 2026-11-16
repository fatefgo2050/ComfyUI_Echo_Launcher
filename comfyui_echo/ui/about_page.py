"""「关于」页 —— **页头左对齐 + 品牌块与介绍整体垂直居中**（v13）。

## 版式（三层）

    页面标题      「关于」在**左上角**，钉在滚动区外（widgets.page_header 默认左对齐版式，
                  和其它页一致；v11 曾把它去掉，结果整页没有读法）
    ─ 以下几项在滚动区内，**作为一个整体垂直居中** ─
    品牌块        LogoBadge(72) + 名称 + 版本徽标 + 副标题，**水平居中**
    软件介绍      1 段定位 + 若干条「● 能力」，卡片正文居中，紧贴品牌块

上下两条 `addStretch(1)` **夹住「品牌块 + 卡片」这一整块**。视口高时整块落在
垂直中线；内容高过视口时两条 stretch 归零，自然从顶部开始滚。

## 1 节（2026-11-16 用户要求）

    品牌块      LogoBadge(72) + 名称 + 版本徽标 + 副标题，居中
    软件介绍    1 段定位 + 若干条「● 能力」，居中

**更新记录已移出软件**：原先「版本更新」那一节把 5 个版本、35 条改动全塞在页面上，
用户反馈「看着有些臃肿」。现在历史写在项目根的 `CHANGELOG.md`，
`release/publish_to_github.py` 从那里抽对应版本的内容当作 GitHub Release 正文。
⚠ **别再把 CHANGELOG 塞回这个文件** —— 软件里的「关于」只回答「这是什么」。

历史：v1 撑满大卡 → v2 居中悬浮面板 → v3 贴左网格 → v4 整页居中 → v5 单一居中大框 →
v6/v7 手绘稿「大框 + 多节、正文居中」→ v8 照搬旧窗口 → v9 卡片栈（作废「居中特例」）→
v9.1 去掉 `page_header`（「品牌即页头」）→ v10 正文精简为两节 →
v11 删掉版本更新、只给卡片夹 stretch（品牌块留在顶部 → 中间空一大片）→
v12 补回左上角页标题，但把两条 stretch 全删了（**变成顶部对齐**）→
**v13（现在，品牌块进滚动区，整块上下夹 stretch 真正垂直居中）**。

⚠ **垂直居中这件事已经来回错了两版，改之前先看清 `__init__` 里那两条 stretch
夹的到底是哪一段**：夹「品牌块 + 卡片」= 对的；只夹卡片 = 中间空一大片；
一条不夹 = 顶部对齐。

## 关键实现（踩过的坑，别改）

- **小节标题一律用 `widgets.card(title=...)` 生成的 `#CardTitle`**，不要再自己造标题 QLabel。
  这一页额外把它 `setAlignment(Qt.AlignHCenter)`（居中版式才这么干）。
- **「●」条目是内联的**：直接 `_para("●   " + text)` 一段居中文字，**不要**改回
  「QHBoxLayout + 固定宽圆点列 + 左对齐文字」—— 那样圆点被推到卡片左缘、正文居中，
  两者错位得像两块不相干的东西。`QLabel#Bullet` 的 QSS 规则保留（`ui_smoke` 守着），
  但这一页已经不再产生 `#Bullet` 控件。
- **卡片必须 `setFixedWidth(CARD_W)`**，不能只 `setMaximumWidth` + 两侧 `addStretch`：
  卡片里的 `wordWrap` QLabel `sizeHint()` 宽度是**废数**，`QHBoxLayout` 里
  `addWidget(frame, 0)` 会让整张卡塌到那个废数上（实测 168px，一行正文被切成三四个字）。
  固定宽度后 sizeHint 才被正确遵守；窗口变窄时由 `resizeEvent` 下调。
- **容器一律 `plain_box()`**（否则被全局 `QWidget{background}` 刷出色带）；
  滚动区用 `QScrollArea#PlainScroll`（横向滚动条恒关）。
- 文案里**不许出现其它启动器 / 工具链的名字**（`ui_smoke` [10] 守着）。
- **增删节只改 `SECTIONS` 这张表**，版式不用动。
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QScrollArea, QVBoxLayout,
                               QWidget)

from comfyui_echo import APP_TITLE, __version__
from . import style
from .widgets import LogoBadge, card, page_header, plain_box

BRAND_LOGO = 72         # 品牌块 logo 边长（原窗口 84；用户要求「适当缩小」，取 72）
TAGLINE = "本地 ComfyUI 管理面板"
DOT_W = 10              # 「●」标记列宽（#Bullet 的 QSS 用；当前条目已内联，保留常量兼容）
CARD_GAP = 12           # 卡片之间的间距
CARD_W = 760            # 卡片最大宽度（限宽后居中；整页视觉宽度统一）

INTRO = [
    "纯本地运行的 ComfyUI 管理面板：在一台机器上管理多套 ComfyUI 环境，"
    "把启动、插件、工作流、模型、媒体与内核版本这些日常运维收进一个窗口。",
]

#: 软件功能（精简到最常打交道的几类；更细的说明见各页面内的提示）
CAPABILITIES = [
    "多路径管理：多套 ComfyUI 根目录与各自的 Python 解释器",
    "模式与插件启停：按工作流切换插件集，`.disabled` 就地重命名，不改 ComfyUI 源码",
    "启动与停止：端口占用清理、子进程树终止、控制台实时输出",
    "插件市场与内核版本：`GitHub` 直连，安装 / 检查更新 / 切换提交",
    "模型与媒体：模型查重与 Civitai 反查、缩略图浏览、图片分割对比",
    "环境救援：插件目录 + 依赖清单双备份，一键还原",
]


def _esc(text: str) -> str:
    """HTML 转义（Qt 富文本用，只认这三个字符）。"""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _rich(text: str) -> str:
    """转义 + 把 `` `行内代码` `` 变成着色 span（正文里只有这一种行内标记）。

    颜色取自 `style` 的色板常量（规范 Pale Blue 的底 + 文字色），别硬编码十六进制。
    """
    out = _esc(text)
    while "`" in out:
        out = out.replace("`", "<span style='color:%s; background-color:%s;'>"
                               % (style.ACCENT, style.ACCENT_SOFT), 1)
        if "`" in out:
            out = out.replace("`", "</span>", 1)
    return out


def _para(text: str, object_name: str = "AboutText", center: bool = True) -> QLabel:
    """正文段落。**默认居中对齐**（这一页整页居中）。含行内代码的走富文本。"""
    lab = QLabel()
    lab.setObjectName(object_name)
    lab.setWordWrap(True)
    if "`" in text:
        lab.setTextFormat(Qt.RichText)
        lab.setText(_rich(text))
    else:
        lab.setText(text)
    if center:
        lab.setAlignment(Qt.AlignHCenter)
    lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
    return lab


def _bullet(parent, text: str):
    """「● + 文字」条目 —— **整行居中**，圆点直接内联在文字前面。

    居中版式别再搞「固定宽圆点列 + 左对齐文字」：那样圆点被推到卡片左缘、
    而正文居中，两者错位得像两块不相干的东西。这里把「●」并进同一段文字里，
    整行（含圆点）以页面中线为轴，折行时续行也居中。

    ⚠ 不用 `QHBoxLayout + 固定宽圆点` 的原因还有一个：`wordWrap` 的 QLabel
    `sizeHint()` 宽度是废数，放进 QHBoxLayout 给 stretch=0 会被压成 144px
    （实测一条能力折成三四行窄条）。
    """
    parent.addWidget(_para("●   " + text))


# --------------------------------------------------------------------------- #
# 各节的正文构造器：签名都是 (layout) -> None
def _sec_intro(lay):
    for t in INTRO:
        lay.addWidget(_para(t))
    for t in CAPABILITIES:
        _bullet(lay, t)


#: (节标题, 正文构造器)。**增删节只改这张表**，版式不用动。
SECTIONS = [
    ("软件介绍", _sec_intro),
]


def _brand_row() -> QWidget:
    """品牌块 —— **竖排居中**：logo 在上，名称 / 版本徽标 + 副标题依次在下。

    它钉在滚动区**外面**，滚到哪一屏都在。**它不再兼任页头**：v11 曾把
    `widgets.page_header()` 去掉、让品牌块顶替页标题，结果整页没有读法
    （用户 2026-11-16 反馈「排版格式不对」）。现在左上角有正常的「关于」
    标题行，品牌块只负责居中展示 logo 与名称。"""
    box = plain_box()
    v = QVBoxLayout(box)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(8)

    v.addWidget(LogoBadge(BRAND_LOGO), 0, Qt.AlignHCenter)

    # ⚠ APP_TITLE 本身已含「启动器」，别再加一遍
    name = QLabel(APP_TITLE)
    name.setObjectName("AboutTitle")
    name.setAlignment(Qt.AlignHCenter)
    name.setTextInteractionFlags(Qt.TextSelectableByMouse)
    v.addWidget(name, 0, Qt.AlignHCenter)

    # 版本徽标 + 副标题：单独一行，整体居中
    line_box = plain_box()
    line = QHBoxLayout(line_box)
    line.setContentsMargins(0, 0, 0, 0)
    line.setSpacing(8)
    line.addStretch(1)
    ver = QLabel(f"v{__version__}")
    ver.setObjectName("Pill")
    line.addWidget(ver, 0, Qt.AlignVCenter)
    tag = QLabel(TAGLINE)
    tag.setObjectName("AboutNote")
    line.addWidget(tag, 0, Qt.AlignVCenter)
    line.addStretch(1)
    v.addWidget(line_box, 0, Qt.AlignHCenter)
    return box


class AboutPage(QWidget):
    """「关于」页。版式 = 页标题（左上）+ 品牌块（居中）+ 单节卡片（见文件头）。"""

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx

        v = QVBoxLayout(self)
        v.setContentsMargins(16, 14, 16, 12)
        v.setSpacing(10)

        # 页标题：**左上角**，和插件 / 市场 / 模型 / 媒体 / 内核 / 设置各页同一套
        # `widgets.page_header()` 默认（左对齐）版式。v11 曾把这一行省掉、
        # 让品牌块顶替页标题，用户反馈「排版格式不对」——没有标题行整页就没有读法。
        page_header(v, "关于", "软件定位与能力概览")

        # 正文：品牌块 + 单节卡片，**作为一个整体垂直居中**（见下方 stretch）。
        # 品牌块从 v13 起进滚动区：v12 把它钉在滚动区外、卡片贴顶往下排，
        # 结果整页看着像「顶部对齐」，用户要的是「logo 和软件介绍作为一个整体居中」。
        scroll = QScrollArea()
        scroll.setObjectName("PlainScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        inner = plain_box()         # ⛔ 别用裸 QWidget：会被全局底色刷出色带
        lv = QVBoxLayout(inner)
        lv.setContentsMargins(0, 0, 8, 0)       # 右侧留出滚动条的位置
        lv.setSpacing(CARD_GAP)

        # 上下各一条 stretch：视口比内容高时，**整块内容（品牌块 + 卡片）一起
        # 落在视口垂直中线**；内容高过视口时两条 stretch 归零，自然从顶部开始滚。
        # ⚠ 这两条 stretch 必须夹住「品牌块 + 所有卡片」这一整块，不能只夹卡片：
        # v11 只夹卡片 → 品牌块留在顶部、卡片飘到中间，中间空出一大片（用户
        # 2026-11-16 两次反馈同一个现象）；v12 干脆把两条都删了 → 整页顶部对齐。
        lv.addStretch(1)
        lv.addWidget(_brand_row())
        self._cards = []
        for title, body in SECTIONS:
            frame, lay = card(title)
            # 卡片**定宽** + 居中：卡片跟着页面整宽铺开会让正文长行读起来很累。
            # ⚠ 必须 `setFixedWidth`，不能只 `setMaximumWidth` + 两侧 addStretch：
            # 卡片里的 `wordWrap` QLabel `sizeHint()` 宽度是废数，QHBoxLayout
            # 里 `addWidget(frame, 0)` 会让整张卡塌到那个废数上（实测 168px，
            # 一行正文被切成三四个字）。固定宽度后 sizeHint 才被正确遵守。
            # 窗口变窄时由 `resizeEvent` 下调。
            frame.setFixedWidth(CARD_W)
            # 卡片标题也跟着居中（居中版式下左对齐的小标题会显得孤零零）
            _t = frame.findChild(QLabel, "CardTitle")
            if _t is not None:
                _t.setAlignment(Qt.AlignHCenter)
            body(lay)
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            row.addStretch(1)
            row.addWidget(frame, 0)
            row.addStretch(1)
            lv.addLayout(row)
            self._cards.append(frame)
        lv.addStretch(1)

        scroll.setWidget(inner)
        v.addWidget(scroll, 1)

    def resizeEvent(self, event):  # noqa: N802（Qt 命名）
        # 卡片是定宽的（见上面 `setFixedWidth` 的注释），窗口窄到装不下时要跟着缩，
        # 否则最小窗口下会横向溢出（`tests/ui_min_size.py` 守着「横向滚动量 0」）。
        super().resizeEvent(event)
        if not hasattr(self, "_cards"):
            return                      # 构造期间可能先来一次 resize
        avail = max(320, self.width() - 16 - 16 - 8 - 24)   # 页边距 + 滚动条 + 余量
        for frame in self._cards:
            frame.setFixedWidth(min(CARD_W, avail))
