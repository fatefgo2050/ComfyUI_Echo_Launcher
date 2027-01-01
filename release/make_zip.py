"""把 dist/ 打成免安装 ZIP（发布附件），并按需同步到发布暂存目录。

用法（用项目自带 .venv 的 Python）：

    .venv\\Scripts\\python.exe release\\make_zip.py --version 0.1.1
    .venv\\Scripts\\python.exe release\\make_zip.py --version 0.1.1 --no-stage

产物（固定放 release\\，即项目内，不外溢工作区）：

    release\\ComfyUI_Echo_Launcher_v<版本>_windows-x64.zip
    release\\ComfyUI_Echo_Launcher_v<版本>_windows-x64.zip.sha256

可选：--stage 会把 ZIP 与 .sha256 复制进
`release\\ComfyUI_Echo_v<版本>\\`（发布暂存仓），供 publish_to_github.py 取用。
"""
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)


def main() -> int:
    ap = argparse.ArgumentParser(description="打免安装 ZIP")
    ap.add_argument("--version", required=True, help="版本号，如 0.1.1")
    ap.add_argument("--src", default=os.path.join(PROJ, "dist"), help="源目录（默认 dist/）")
    ap.add_argument("--out", default=HERE, help="输出目录（默认 release/）")
    ap.add_argument("--stage", action="store_true",
                    help="同时复制进 release/ComfyUI_Echo_v<版本>/")
    ap.add_argument("--no-stage", action="store_true", help="同上，显式关闭")
    ap.add_argument("--no-top-dir", action="store_true",
                    help="不加顶层目录（老行为：解压时文件直接散落到当前目录）")
    ap.add_argument("--exclude", action="append", default=[],
                    metavar="相对路径前缀",
                    help="排除 dist/ 下的这些路径（可重复）。默认已排除 logs/，"
                         "以及 data/ 下除两份公开目录 JSON 之外的所有运行期数据")
    args = ap.parse_args()

    src = os.path.abspath(args.src)
    if not os.path.isdir(src):
        print(f"[x] 源目录不存在：{src}（先跑 build_release.py）", file=sys.stderr)
        return 2

    name = f"ComfyUI_Echo_Launcher_v{args.version}_windows-x64.zip"
    out = os.path.join(os.path.abspath(args.out), name)

    # 顶层目录名与 zip 同名（去掉 .zip），解压时自动得到一个独立文件夹。
    # 没有它的话，dist/ 里的 data/ logs/ resources/ _internal/ 会直接散落到
    # 用户选的目录里——解压到任何非空目录都会撞上同名目录而弹「是否覆盖」。
    top = "" if args.no_top_dir else f"ComfyUI_Echo_Launcher_v{args.version}/"

    # logs/ 是运行期生成的（launcher.log），不该随包发出去。
    exclude = [e.strip("/").replace("\\", "/") for e in (["logs"] + args.exclude)]

    # ⚠ data/ 只有两份**公开目录数据**该随包（对齐 build_release.DATA_CATALOGS）：
    #   data/custom-node-list.json 与 data/extension-node-map.json。其余全是用户运行期
    #   数据（node_mapping_cache.json / media_tags.json / model_notes.sqlite3 / rescue/ …），
    #   一旦 dist/ 被当运行目录跑过就会混进来 —— 这里按白名单再兜一层，
    #   真正的防线在 build_release.py 的 copy_data()（每次构建前清 dist/data）。
    DATA_ALLOW = {"data/custom-node-list.json", "data/extension-node-map.json"}
    skipped_data = []

    def _skip(rel: str) -> bool:
        if rel == "data" or rel.startswith("data/"):
            if rel in DATA_ALLOW:
                return False
            skipped_data.append(rel)
            return True
        return any(rel == e or rel.startswith(e + "/") for e in exclude)

    files = []
    for root, _dirs, names in os.walk(src):
        for n in names:
            p = os.path.join(root, n)
            rel = os.path.relpath(p, src).replace("\\", "/")
            if _skip(rel):
                continue
            files.append((p, top + rel))
    files.sort(key=lambda x: x[1])
    if not files:
        print(f"[x] 源目录是空的：{src}", file=sys.stderr)
        return 2

    total = sum(os.path.getsize(p) for p, _ in files)
    print(f"源 : {src}")
    print(f"    {len(files)} 个文件 / {total / 1024 / 1024:.1f} MB")
    print(f"    顶层目录 : {top or '（无，文件直接散落）'}")
    if exclude:
        print(f"    已排除   : {', '.join(exclude)}")
    if skipped_data:
        shown = ", ".join(sorted(skipped_data)[:8])
        more = " …" if len(skipped_data) > 8 else ""
        print(f"    [!] data/ 下非公开目录数据已跳过（{len(skipped_data)} 项）：{shown}{more}")
    if os.path.exists(out):
        os.remove(out)

    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for i, (p, rel) in enumerate(files, 1):
            z.write(p, rel)
            if i % 100 == 0:
                print(f"    ...{i}/{len(files)}", flush=True)

    h = hashlib.sha256()
    with open(out, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    with zipfile.ZipFile(out) as z:
        bad = z.testzip()

    print("\n=== 产物 ===")
    print(f"  {out}")
    print(f"  条目 {len(files)} / {os.path.getsize(out) / 1024 / 1024:.1f} MB / "
          f"testzip {'OK' if bad is None else bad}")
    print(f"  sha256 {h.hexdigest()}")
    with open(out + ".sha256", "w", encoding="ascii") as f:
        f.write(f"{h.hexdigest()}  {name}\n")

    if args.stage and not args.no_stage:
        dst_dir = os.path.join(HERE, f"ComfyUI_Echo_v{args.version}")
        if not os.path.isdir(dst_dir):
            print(f"[!] 暂存目录不存在，跳过 --stage：{dst_dir}")
        else:
            for p in (out, out + ".sha256"):
                shutil.copy2(p, os.path.join(dst_dir, os.path.basename(p)))
            print(f"  已同步到 {dst_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
