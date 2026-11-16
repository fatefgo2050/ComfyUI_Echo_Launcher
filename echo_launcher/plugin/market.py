"""插件市场：直连 GitHub / ComfyUI-Manager 公开数据（无需任何私有服务端）。

数据源：
  - custom-node-list.json  插件目录（名称/作者/描述/标签/仓库地址）
  - extension-node-map.json 节点 -> 插件（见 node_map.py）
"""
from __future__ import annotations

import json
import os
import subprocess
import time
from dataclasses import dataclass
from typing import Dict, List, Optional

from ..core.log import get_log
from ..net.http_client import HttpClient
from ..net.mirrors import CUSTOM_NODE_LIST_SOURCES
from . import gitops

CACHE_TTL = 6 * 3600


@dataclass
class MarketItem:
    name: str
    repository: str
    author: str = ""
    description: str = ""
    tags: str = ""
    dir_name: str = ""

    @property
    def installed_path(self) -> str:
        return ""


class Market:
    def __init__(self, data_dir: str):
        self.data_dir = data_dir
        os.makedirs(data_dir, exist_ok=True)
        self.file = os.path.join(data_dir, "custom-node-list.json")
        self.log = get_log()
        self._items: Optional[List[MarketItem]] = None

    # ---------- 目录 ----------
    def load(self) -> List[MarketItem]:
        if self._items is not None:
            return self._items
        items: List[MarketItem] = []
        if os.path.isfile(self.file):
            try:
                with open(self.file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                nodes = data.get("custom_nodes", []) if isinstance(data, dict) else []
                for n in nodes:
                    if not isinstance(n, dict):
                        continue
                    # 兼容 ComfyUI-Manager 两种 schema：旧版用 repository，
                    # 新版（2026 起）改为 reference + files[]，仓库地址取首个 https git 链接
                    repo = (n.get("repository", "") or "").strip()
                    if not repo:
                        repo = (n.get("reference", "") or "").strip()
                    if not repo and isinstance(n.get("files"), list):
                        for f in n["files"]:
                            if isinstance(f, str) and f.startswith("https://"):
                                repo = f.strip()
                                break
                    items.append(MarketItem(
                        name=n.get("title") or n.get("name") or repo.rstrip("/").split("/")[-1],
                        repository=repo,
                        author=n.get("author", "") or "",
                        description=n.get("description", "") or "",
                        tags=",".join(n.get("tags", []) or []),
                        dir_name=repo_dir_name(repo),
                    ))
            except Exception as e:
                self.log.warn(f"插件目录解析失败: {e}")
        self._items = items
        return items

    def refresh(self, client: HttpClient) -> int:
        try:
            data, src = client.get_json_multi(CUSTOM_NODE_LIST_SOURCES, timeout=30)
        except Exception as e:
            self.log.error(f"更新插件目录失败: {e}")
            return -1
        tmp = self.file + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(tmp, self.file)
        self._items = None
        n = len(self.load())
        self.log.info(f"插件目录已更新（{n} 个插件，来源 {src.split('/')[2]}）")
        return n

    def cache_age(self) -> float:
        if not os.path.isfile(self.file):
            return float("inf")
        return time.time() - os.path.getmtime(self.file)

    def outdated(self) -> bool:
        return self.cache_age() > CACHE_TTL

    # ---------- 搜索 ----------
    def search(self, keyword: str, limit: int = 100) -> List[MarketItem]:
        kw = (keyword or "").strip().lower()
        items = self.load()
        if not kw:
            return items[:limit]
        out = []
        for it in items:
            hay = f"{it.name} {it.author} {it.description} {it.tags} {it.repository}".lower()
            if kw in hay:
                out.append(it)
                if len(out) >= limit:
                    break
        return out

    # ---------- 安装 ----------
    def install(self, item: MarketItem, custom_nodes: str, python_path: str = "",
                install_deps: bool = False, depth: int = 1) -> Dict[str, object]:
        dest = dest_for(custom_nodes, item)
        if not dest:
            return {"ok": False, "path": "", "deps": [],
                    "error": f"插件目录名不安全，已拒绝安装: {item.dir_name or item.name!r}"}
        result = {"ok": False, "path": dest, "deps": [], "error": ""}
        if os.path.exists(dest):
            result["error"] = "目标已存在"
            return result
        if not item.repository:
            result["error"] = "该插件没有仓库地址"
            return result

        ok, msg = gitops.clone(item.repository, dest, depth=depth)
        if not ok:
            result["error"] = msg or "克隆失败"
            self.log.error(f"安装 {item.name} 失败: {result['error']}")
            return result
        result["ok"] = True
        self.log.info(f"已安装插件: {item.name} -> {dest}")

        if install_deps:
            req = os.path.join(dest, "requirements.txt")
            if os.path.isfile(req) and python_path:
                try:
                    p = subprocess.run([python_path, "-m", "pip", "install", "-r", req],
                                       capture_output=True, text=True, timeout=1800,
                                       creationflags=0x08000000)
                    result["deps"] = [req]
                    if p.returncode != 0:
                        result["error"] = f"依赖安装失败: {p.stderr[-500:]}"
                except Exception as e:
                    result["error"] = f"依赖安装异常: {e}"
        return result


# Windows 保留设备名：叫 CON / NUL / COM1 之类建不出目录（会失败或落到设备上）
_WIN_RESERVED = {"CON", "PRN", "AUX", "NUL"} | {f"COM{i}" for i in range(1, 10)} \
    | {f"LPT{i}" for i in range(1, 10)}
_BAD_CHARS = set('<>:"/\\|?*')


def safe_dir_name(name: str) -> str:
    """把「想拿来当目录名」的字符串洗成一个确实安全的单层目录名。

    为什么需要：插件名来自两个**外部**输入 —— 市场 custom-node-list.json 的
    `dir_name` 字段，和用户手填的仓库 URL（`item_from_url`）。两者都可能带
    `..`、`/`、`\\`、`:` 甚至绝对路径。原来 `os.path.join(custom_nodes, 名字)`
    直接拼，`../../` 就能把 clone 写到 custom_nodes 外面去（覆盖别的东西）。

    规则：剥掉路径分隔符与盘符、去掉 Windows 非法字符、拒绝 `.`/`..`、
    避开保留设备名、长度截到 100（+ 父目录路径不超 MAX_PATH）。
    洗完为空就返回 ""，调用方必须当成错误处理。
    """
    s = (name or "").strip()
    if not s:
        return ""
    # 只取最后一段：`D:/x/y`、`a/b`、`a\\b` 一律拿 `b`
    s = s.replace("\\", "/").rstrip("/").split("/")[-1]
    # 盘符残留（`C:x`）
    if len(s) > 1 and s[1] == ":":
        s = s[2:]
    s = "".join(ch for ch in s if ch not in _BAD_CHARS and ord(ch) >= 32)
    s = s.strip(" .")            # Windows 不接受结尾的点和空格
    if s in ("", ".", ".."):
        return ""
    stem = s.split(".")[0].upper()
    if stem in _WIN_RESERVED:
        s = "_" + s               # 不能直接砍，砍了可能和别的插件撞名
    return s[:100]


def repo_dir_name(url: str) -> str:
    s = (url or "").strip().rstrip("/")
    if not s:
        return ""
    name = s.split("/")[-1]
    if name.endswith(".git"):
        name = name[:-4]
    return safe_dir_name(name)


def dest_for(custom_nodes: str, item: "MarketItem") -> str:
    """算出这个条目的安装目录，并确认它**真的在 custom_nodes 里**。

    返回 "" 表示名字不可用（含路径穿越企图），调用方要报错而不是继续 clone。
    """
    raw = item.dir_name or item.name
    name = safe_dir_name(raw)
    if not name:
        return ""
    base = os.path.abspath(custom_nodes)
    dest = os.path.abspath(os.path.join(base, name))
    # 双保险：safe_dir_name 已经是单层名，这里再比一次前缀，防以后改坏
    if os.path.dirname(dest) != base:
        return ""
    return dest


def item_from_url(url: str) -> MarketItem:
    """用户手填 GitHub 链接时构造一个临时条目。"""
    return MarketItem(name=repo_dir_name(url), repository=url, dir_name=repo_dir_name(url))
