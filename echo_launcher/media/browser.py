"""媒体库：扫描输出目录、生成缩略图缓存、读取生成参数。"""
from __future__ import annotations

import hashlib
import os
import threading
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from PIL import Image

from . import meta, video

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
VIDEO_EXT = {".mp4", ".webm", ".mov", ".avi", ".mkv"}


@dataclass
class MediaItem:
    path: str
    name: str
    kind: str = ""          # image / video
    size: int = 0
    mtime: int = 0
    width: int = 0
    height: int = 0
    meta: Dict[str, object] = field(default_factory=dict)

    @property
    def size_mb(self) -> float:
        return self.size / 1048576

    @property
    def prompt(self) -> str:
        return str(self.meta.get("positive") or self.meta.get("prompt") or "")

    @property
    def checkpoint(self) -> str:
        return str(self.meta.get("checkpoint") or "")

    @property
    def seed(self) -> str:
        return str(self.meta.get("seed") or "")


class MediaLibrary:
    def __init__(self, cache_dir: str):
        self.cache_dir = cache_dir
        os.makedirs(cache_dir, exist_ok=True)
        self._purge_legacy()
        self._lock = threading.RLock()

    # ---------- 扫描 ----------
    def scan(self, dirs: List[str], recursive: bool = True,
             limit: int = 2000) -> List[MediaItem]:
        items: List[MediaItem] = []
        for d in dirs:
            if not d or not os.path.isdir(d):
                continue
            if recursive:
                walker = os.walk(d)
            else:
                walker = [(d, [], os.listdir(d))]
            for root, subdirs, files in walker:
                subdirs[:] = [s for s in subdirs if s not in {"__pycache__", ".git"}]
                for fn in files:
                    ext = os.path.splitext(fn)[1].lower()
                    if ext in IMAGE_EXT:
                        kind = "image"
                    elif ext in VIDEO_EXT:
                        kind = "video"
                    else:
                        continue
                    full = os.path.join(root, fn)
                    try:
                        st = os.stat(full)
                    except Exception:
                        continue
                    items.append(MediaItem(path=full, name=fn, kind=kind,
                                           size=st.st_size, mtime=int(st.st_mtime)))
                    if len(items) >= limit:
                        return self._sorted(items)
        return self._sorted(items)

    @staticmethod
    def _sorted(items: List[MediaItem]) -> List[MediaItem]:
        return sorted(items, key=lambda x: x.mtime, reverse=True)

    # ---------- 缩略图 ----------
    # ⚠ 缓存键必须是「路径 + mtime + 尺寸」的可复算形式，删除时才能反推。
    #   历史实现里写 key 用 md5(path|mtime)、删 key 用 md5(path|)[:8] ——
    #   输入不同，**永远匹配不上**，删图后缩略图缓存永不清理（实测 data/thumbs
    #   已堆 176 个文件 1.6MB 且只增不减）。下面统一走 _cache_key()/_cache_prefix()。
    def _cache_key(self, item: MediaItem, size: int) -> str:
        return hashlib.md5(f"{item.path}|{item.mtime}|{size}".encode()).hexdigest()

    @staticmethod
    def _cache_prefix(path: str) -> str:
        """同一个 path 下所有 mtime/size 变体的公共前缀。

        注意不能用 md5(f"{path}|")[:8] —— 那是"带竖线的另一个字符串"的哈希，
        跟 md5(f"{path}|{mtime}|{size}") 没有任何前缀关系。这里改为一律取
        md5(path) 的前 16 位当文件名前缀，删除时按前缀扫。
        """
        return hashlib.md5(f"{path}".encode()).hexdigest()[:16]

    def _cache_path(self, item: MediaItem, size: int) -> str:
        return os.path.join(self.cache_dir,
                            f"{self._cache_prefix(item.path)}_{item.mtime}_{size}.jpg")

    def _purge_legacy(self) -> None:
        """清掉历史版本留下的、按新规则永远命中不了/删不掉的缩略图。

        旧文件名是 `<md5(path|mtime)>_<size>.jpg`（32 位 hex + 下划线）。新规则
        是 `<md5(path)[:16]>_<mtime>_<size>.jpg`（16 位 + 两段网格）。判据很简单：
        **下划线前面的那段不是 16 位的，一律是旧文件**。只做一次（删完就没了），
        失败也吞掉 —— 缓存清不掉不该拦着启动。
        """
        try:
            names = os.listdir(self.cache_dir)
        except OSError:
            return
        for f in names:
            if not f.endswith(".jpg"):
                continue
            head = f.split("_", 1)[0]
            if len(head) == 16:
                continue
            try:
                os.remove(os.path.join(self.cache_dir, f))
            except OSError:
                pass

    def purge_cache(self) -> int:
        """清空整个缩略图缓存，返回删除的文件数。"""
        n = 0
        try:
            names = os.listdir(self.cache_dir)
        except OSError:
            return 0
        for f in names:
            if not f.endswith(".jpg"):
                continue
            try:
                os.remove(os.path.join(self.cache_dir, f))
                n += 1
            except OSError:
                pass
        return n

    def thumb(self, item: MediaItem, size: int = 180) -> Optional[Image.Image]:
        cp = self._cache_path(item, size)
        if os.path.isfile(cp):
            try:
                return Image.open(cp).convert("RGB")
            except Exception:
                pass
        img: Optional[Image.Image] = None
        try:
            if item.kind == "image":
                with Image.open(item.path) as im:
                    im = im.convert("RGB")
                    w, h = im.size
                    item.width, item.height = w, h
                    scale = min(1.0, size / max(w, h))
                    img = im.resize((max(1, int(w * scale)), max(1, int(h * scale))),
                                    Image.LANCZOS)
            else:
                info = video.probe(item.path)
                item.width = int(info.get("width") or 0)
                item.height = int(info.get("height") or 0)
                img = video.thumbnail(item.path, max_size=size)
        except Exception:
            img = None
        if img is not None:
            try:
                img.save(cp, "JPEG", quality=82)
            except Exception:
                pass
        return img

    def full_image(self, item: MediaItem, max_size: int = 1200) -> Optional[Image.Image]:
        try:
            with Image.open(item.path) as im:
                im = im.convert("RGB")
                w, h = im.size
                scale = min(1.0, max_size / max(w, h))
                if scale < 1.0:
                    im = im.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
                return im
        except Exception:
            return None

    # ---------- 元数据 ----------
    def load_meta(self, item: MediaItem) -> Dict[str, object]:
        if not item.meta:
            item.meta = meta.extract(item.path)
            if not item.width:
                try:
                    with Image.open(item.path) as im:
                        item.width, item.height = im.size
                except Exception:
                    pass
        return item.meta

    def delete(self, item: MediaItem) -> bool:
        try:
            os.remove(item.path)
        except Exception:
            return False
        # 按 path 的前缀扫：只要前缀对得上就删，覆盖所有 mtime/尺寸变体。
        prefix = self._cache_prefix(item.path)
        try:
            names = list(os.listdir(self.cache_dir))
        except OSError:
            names = []
        for f in names:
            if f.startswith(prefix):
                try:
                    os.remove(os.path.join(self.cache_dir, f))
                except OSError:
                    pass
        return True
