"""救援还原点对话框（Echo 的「救援模式」）。

一个还原点 = 插件目录的文件级备份 + `pip freeze` 环境快照。
出问题时可以一键回滚，可选连依赖环境一起还原。
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QDialog,
                               QHBoxLayout, QHeaderView, QLabel,
                               QPushButton, QTableWidget, QTableWidgetItem,
                               QVBoxLayout)

from .dialogs import MessageBox as QMessageBox

from ..core import rescue as rescuemod
from .workers import Worker

COLS = ["还原点", "创建时间", "包含插件", "备注"]


class RescueDialog(QDialog):
    def __init__(self, parent, ctx):
        super().__init__(parent)
        self.ctx = ctx
        self.setWindowTitle("救援还原点")
        self.resize(760, 460)

        v = QVBoxLayout(self)

        # 说明写全「是什么 / 谁建 / 怎么用」—— 用户 2026-10-22 问「新建还原点是什么意思」，
        # 原来的两行只讲了成分，没说它为什么存在、什么时候会自动建。
        tip = QLabel(
            "还原点 = 一份「当时能跑」的存档：已启用插件目录的副本 + Python 依赖清单（pip freeze）。\n"
            "更新 / 卸载插件时程序会自动建一个"
            "（可在插件管理页顶栏的「自动建还原点」开关关掉）；想手动留档就点左边按钮，"
            "备份范围是当前全部已启用的插件（.disabled 的不算）。\n"
            "出问题后在下面选中一行点「还原选中」，插件目录会被覆盖回去"
            "（勾上开关可连依赖环境一起还原）。")
        tip.setObjectName("VersionHint")
        tip.setWordWrap(True)
        v.addWidget(tip)

        bar = QHBoxLayout()
        bar.setSpacing(6)
        btn_new = QPushButton("新建还原点（当前全部启用插件）")
        btn_new.setObjectName("Primary")
        btn_new.setToolTip(
            "把当前已启用的插件目录各复制一份到 data/rescue/<时间戳>/，"
            "并导出 Python 依赖清单（pip freeze）。\n"
            "备份**不含** .git 与 __pycache__：还原回来的插件目录不再是 git 仓库，"
            "「检查更新」会认不出它（要更新得删掉重装）。")
        btn_restore = QPushButton("还原选中")
        btn_restore.setObjectName("GhostLg")
        btn_del = QPushButton("删除选中")
        btn_del.setObjectName("GhostDangerLg")
        btn_refresh = QPushButton("刷新")
        btn_refresh.setObjectName("GhostLg")
        self.chk_env = QCheckBox("同时还原 Python 依赖环境")
        self.chk_env.setChecked(True)
        # ★2026-10-22 用户反馈「把这几个按钮改成相同的高度」：
        #   原来 新建=#Primary（9px 竖向内边距，约 35px）、其余=#Ghost/#GhostDanger
        #   （3px，约 24px）—— 一排里矮一头。
        #   ① 统一换成 GhostLg / GhostDangerLg（和 #Primary 同一档）；
        #   ② 再按实际 sizeHint 锁齐高度：#Primary 不设 font-size 而 #GhostLg 是 12px，
        #      光靠 QSS 仍会差 1~2px，所以按最大值取齐（换字体 / 改字号也不会再错位）。
        _row_btns = (btn_new, btn_restore, btn_del, btn_refresh)
        _row_h = max(b.sizeHint().height() for b in _row_btns)
        for _b in _row_btns:
            _b.setFixedHeight(_row_h)
        for w in _row_btns:
            bar.addWidget(w)
        bar.addStretch(1)
        bar.addWidget(self.chk_env)
        v.addLayout(bar)

        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setAlternatingRowColors(True)
        # 列宽：ID / 时间 / 备注 按内容自适应，「包含插件」吃掉剩余宽度。
        # ⚠ 原来是「只有第 3 列 Stretch、其余走默认宽度」—— 表格一有数据，
        #   还原点 ID（20261022-120921）和创建时间就会被截成「20261022-1…」。
        #   高 DPI 缩放下更明显（用户 2026-10-22 的机器是 150%）。
        hdr = self.table.horizontalHeader()
        for _c in (0, 1, 3):
            hdr.setSectionResizeMode(_c, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.Stretch)
        v.addWidget(self.table, 1)

        self.hint = QLabel("")
        self.hint.setObjectName("VersionHint")
        v.addWidget(self.hint)

        foot = QHBoxLayout()
        foot.addStretch(1)
        btn_close = QPushButton("关闭")
        # 和上面那排同高（默认 QPushButton 是 6px 内边距，会比 GhostLg 矮一截）
        btn_close.setObjectName("GhostLg")
        btn_close.setFixedHeight(_row_h)
        foot.addWidget(btn_close)
        v.addLayout(foot)

        btn_new.clicked.connect(self._create)
        btn_restore.clicked.connect(self._restore)
        btn_del.clicked.connect(self._delete)
        btn_refresh.clicked.connect(self.reload)
        btn_close.clicked.connect(self.accept)

        self.reload()

    # ---------- 列表 ----------
    def reload(self):
        points = rescuemod.list_points()
        self.table.setRowCount(len(points))
        for r, p in enumerate(points):
            names = "、".join(p.plugins[:3]) or "(无)"
            if len(p.plugins) > 3:
                names += f" 等 {len(p.plugins)} 个"
            import time as _t
            when = _t.strftime("%Y-%m-%d %H:%M", _t.localtime(p.created_at))
            for c, text in enumerate([p.id, when, names, p.note or ""]):
                it = QTableWidgetItem(text)
                if c == 0:
                    it.setData(Qt.UserRole, p.id)
                self.table.setItem(r, c, it)
        self.hint.setText(f"共 {len(points)} 个还原点；备份实体在 data/rescue/<还原点 ID>/")

    def _selected_ids(self):
        rows = sorted({i.row() for i in self.table.selectedIndexes()})
        out = []
        for r in rows:
            it = self.table.item(r, 0)
            if it:
                out.append(it.data(Qt.UserRole) or it.text())
        return out

    # ---------- 操作 ----------
    def _create(self):
        root = self.ctx.root()
        if not root:
            QMessageBox.information(self, "提示", "请先在「启动」页选择包路径")
            return
        self.hint.setText("正在创建还原点（备份插件目录 + 导出环境快照）...")
        w = self.ctx.spawn(Worker(rescuemod.create, root, None, "手动创建"))

        def _done(point):
            if point is None:
                QMessageBox.warning(self, "失败", "创建还原点失败，详见控制台/日志")
            else:
                self.ctx.status(f"还原点 {point.id} 已创建（{len(point.plugins)} 个插件）")
            self.reload()

        w.done.connect(_done)
        w.failed.connect(lambda m: QMessageBox.warning(self, "创建失败", m))

    def _restore(self):
        ids = self._selected_ids()
        if not ids:
            QMessageBox.information(self, "提示", "先在表格里选中要还原的还原点")
            return
        rid = ids[0]
        env = self.chk_env.isChecked()
        ans = QMessageBox.question(
            self, "确认还原",
            f"将还原到 {rid}。\n\n"
            "会用备份覆盖同名插件目录（当前内容被覆盖，不可撤销）。\n"
            + ("并会按快照重装 Python 依赖。\n" if env else "")
            + "\n确定继续？",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if ans != QMessageBox.Yes:
            return
        self.hint.setText(f"正在还原 {rid} ...")
        w = self.ctx.spawn(Worker(rescuemod.restore, rid, env))

        def _done(errors):
            for e in errors:
                self.ctx.status(e)
            QMessageBox.information(
                self, "完成",
                "已还原" if not errors else f"还原完成，但有 {len(errors)} 个错误（见状态栏/日志）")
            self.ctx.status(f"还原 {rid} 完成")
            self.reload()

        w.done.connect(_done)
        w.failed.connect(lambda m: QMessageBox.warning(self, "还原失败", m))

    def _delete(self):
        ids = self._selected_ids()
        if not ids:
            QMessageBox.information(self, "提示", "先选中要删除的还原点")
            return
        if QMessageBox.question(self, "确认删除",
                                f"删除 {len(ids)} 个还原点及其备份文件？") != QMessageBox.Yes:
            return
        # ⚠ 删的是备份实体（每个还原点下是一整份 custom_nodes 拷贝，几百 MB），
        #   在 GUI 线程里 rmtree 会让窗口卡死好几秒。扔进 Worker。
        self.ctx.status(f"正在删除 {len(ids)} 个还原点…")
        w = self.ctx.spawn(Worker(rescuemod.delete_many, ids))

        def _done(failed):
            if failed:
                QMessageBox.warning(self, "删除未完全成功",
                                    "以下还原点没能删干净：\n" + "\n".join(failed))
            self.ctx.status(f"已删除 {len(ids) - len(failed)} 个还原点")
            self.reload()

        def _failed(m):
            QMessageBox.warning(self, "删除失败", m)
            self.reload()

        w.done.connect(_done)
        w.failed.connect(_failed)
