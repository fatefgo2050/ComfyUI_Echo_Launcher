"""把 ComfyUI Echo 启动器发布到 GitHub（打 tag -> 推源码 -> 建 Release -> 传 ZIP）。

按**版本号**工作，同一份脚本可发任意版本：

    python release\\publish_to_github.py --version 0.1.6 --repo fatefgo2050/ComfyUI_Echo_Launcher --token <PAT>

或先设环境变量再跑：

    set GITHUB_TOKEN=<PAT>
    python release\\publish_to_github.py --version 0.1.6 --repo fatefgo2050/ComfyUI_Echo_Launcher

⚠ 2026-11-16 起的架构变更：**源码仓就是项目根本身**（项目根有 .git，分支 main），
不再有 `release\\ComfyUI_Echo_v<版本>\\` 那种「发布暂存仓」。所以本脚本：

    - 在**项目根**（本文件的上上级目录）打 tag / 推送 main
    - ZIP 从 `release\\ComfyUI_Echo_Launcher_v<版本>_windows-x64.zip` 取（make_zip.py 的产物）
    - Release 正文优先读 `release\\RELEASE_NOTES_v<版本>.md`；没有就从
      项目根的 `CHANGELOG.md` 里抽 `## v<版本>` 那一节

要求 token 具备 `repo` 权限（经典 PAT）或 Contents + Releases 读写（细粒度 PAT）。
脚本只在本机读写；token 不写进 git 配置（推送用一次性 URL）。
⚠ 任何可能带凭据的串打印前都会过 `_redact()`。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))          # ...\release
PROJECT = os.path.dirname(HERE)                            # 项目根（就是 git 仓库根）
API = "https://api.github.com"
UA = {"User-Agent": "ComfyUI-Echo-Publisher", "Accept": "application/vnd.github+json"}


def api(method, url, token, payload=None, raw=None, ctype="application/json"):
    data = None
    headers = dict(UA)
    headers["Authorization"] = "Bearer " + token
    if raw is not None:
        data = raw
        headers["Content-Type"] = ctype
    elif payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = ctype
    req = urllib.request.Request(url, data=data, method=method)
    for k, v in headers.items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req) as r:
            body = r.read().decode("utf-8") or "{}"
            return r.status, (json.loads(body) if body.strip().startswith(("{", "[")) else {})
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8") or "{}"
        try:
            return e.code, json.loads(body)
        except Exception:
            return e.code, {"message": body[:300]}


def _redact(text: str) -> str:
    """把 URL 里的凭据藏起来：`https://user:secret@host/...` -> `https://***@host/...`。

    ⚠ 务必别直接打印带 token 的命令 —— 2026-10-12 就因为这个把 GCM 的 OAuth 令牌
    漏在了输出里（教训：**任何可能带凭据的串，打印前先过这个函数**）。
    """
    return re.sub(r"//[^/@\s]+@", "//***@", text)


def _git(*args, cwd=PROJECT, capture=True):
    """跑 git，返回 (returncode, stdout)。"""
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=capture, text=True)
    return r.returncode, (r.stdout or "").strip()


def notes_from_changelog(ver: str) -> str:
    """从项目根的 `CHANGELOG.md` 里抽 `## v<ver>` 那一节，当作 Release 正文。

    ⚠ 2026-11-16 起更新记录**搬出了软件**（用户嫌「关于」页塞 35 条改动太臃肿）：
    历史统一写在项目根的 `CHANGELOG.md`，`comfyui_echo/ui/about_page.py` 里已经
    没有 `CHANGELOG` 这个列表了 —— 别再回来 ast 解析那个文件。

    格式约定（见 CHANGELOG.md 自己的说明）：一级标题 `# 更新记录`，
    每个版本一个 `## v0.1.6` 二级标题，正文是从 `- ` 开头的条目。

    抽不出来就返回空串（调用方退回一个占位正文）。
    """
    path = os.path.join(PROJECT, "CHANGELOG.md")
    if not os.path.isfile(path):
        return ""
    want = f"## v{ver}".lower()
    lines: list[str] = []
    inside = False
    for raw in open(path, encoding="utf-8").read().splitlines():
        line = raw.rstrip()
        if line.lower().startswith("## "):
            inside = line.lower().startswith(want)
            # 命中标题本身不带进正文（GitHub Release 页面自己已经有版本号标题）
            continue
        if not inside:
            continue
        # 只收条目行与空行；遇到下一条分隔线 / 三级标题就停
        if line.startswith("#"):
            break
        if line.strip() == "---":
            break
        lines.append(line)
    body = "\n".join(lines).strip()
    if not body:
        return ""
    return f"## v{ver}\n\n{body}\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", required=True, help="版本号，如 0.1.6")
    ap.add_argument("--repo", required=True, help="owner/name，如 fatefgo2050/ComfyUI_Echo_Launcher")
    ap.add_argument("--token", default=os.environ.get("GITHUB_TOKEN", ""))
    ap.add_argument("--private", action="store_true", help="建为私有仓库（默认公开）")
    ap.add_argument("--skip-push", action="store_true",
                    help="跳过 git push（源码已推送过时用，避免网络中断导致后续步骤不执行）")
    ap.add_argument("--notes", default="",
                    help="Release 正文文件；默认找 release\\RELEASE_NOTES_v<版本>.md，再退回 CHANGELOG")
    args = ap.parse_args()

    ver = args.version.lstrip("v")
    zip_path = os.path.join(HERE, f"ComfyUI_Echo_Launcher_v{ver}_windows-x64.zip")
    sha_path = zip_path + ".sha256"
    tag = f"v{ver}"
    rel_title = f"ComfyUI Echo 启动器 v{ver}"
    asset_name = os.path.basename(zip_path)

    if not args.token:
        print("[x] 缺少 token：--token 或环境变量 GITHUB_TOKEN", file=sys.stderr)
        return 2
    if "/" not in args.repo:
        print("[x] --repo 需形如 owner/name", file=sys.stderr)
        return 2
    if not os.path.isfile(zip_path):
        print(f"[x] 缺少 ZIP：{zip_path}", file=sys.stderr)
        print("    先跑 release\\make_zip.py --version " + ver + " --no-stage", file=sys.stderr)
        return 2
    if not os.path.isdir(os.path.join(PROJECT, ".git")):
        print(f"[x] {PROJECT} 不是 git 仓库", file=sys.stderr)
        return 2

    # ---- Release 正文 ----
    body = ""
    notes_path = args.notes
    if not notes_path:
        cand = os.path.join(HERE, f"RELEASE_NOTES_v{ver}.md")
        if os.path.isfile(cand):
            notes_path = cand
    if notes_path and os.path.isfile(notes_path):
        body = open(notes_path, encoding="utf-8").read()
        print(f"      Release 正文取自 {os.path.relpath(notes_path, PROJECT)}")
    else:
        body = notes_from_changelog(ver)
        if body:
            print("      Release 正文取自 CHANGELOG.md")
        else:
            body = f"## v{ver}\n\n详见项目 README 与更新日志。\n"
            print("      ⚠ 没找到更新说明，Release 正文用了占位内容")

    # ---- tag ----
    rc, _ = _git("rev-parse", "-q", "--verify", f"refs/tags/{tag}")
    if rc != 0:
        rc2, out = _git("tag", "-a", tag, "-m", f"ComfyUI Echo 启动器 v{ver}")
        if rc2 != 0:
            print(f"[x] 打 tag 失败：{out}", file=sys.stderr)
            return 2
        print(f"[0/4] 已创建 tag {tag}")
    else:
        print(f"[0/4] tag {tag} 已存在")

    owner, name = args.repo.split("/", 1)
    tok = args.token

    print("[1/4] 检查远端仓库是否存在 …")
    st, info = api("GET", f"{API}/repos/{owner}/{name}", tok)
    if st == 200:
        print("      已存在，直接使用。")
    elif st == 404:
        print("      不存在，创建 …")
        st2, info2 = api("POST", f"{API}/user/repos", tok, {
            "name": name, "private": bool(args.private),
            "description": "ComfyUI Echo 启动器 —— 纯本地运行的 ComfyUI 多包管理面板",
            "has_issues": True, "has_wiki": False,
        })
        if st2 not in (200, 201):
            print(f"[x] 创建失败 {st2}: {info2.get('message')}", file=sys.stderr)
            return 3
        print("      已创建。")
    else:
        print(f"[x] 查询仓库失败 {st}: {info.get('message')}", file=sys.stderr)
        return 3

    if args.skip_push:
        print("[2/4] 跳过推送（--skip-push）")
    else:
        print("[2/4] 推送源码与标签 …（项目根仓库）")
        push_url = f"https://x-access-token:{tok}@github.com/{owner}/{name}.git"
        print("  $", _redact(f"git push {push_url} main --tags"))
        r = subprocess.run(["git", "push", push_url, "main", "--tags"], cwd=PROJECT, text=True)
        if r.returncode != 0:
            print("[x] 推送失败（检查 token 权限 / 分支保护）", file=sys.stderr)
            return 4

    print("[3/4] 创建 Release …")
    st, rel = api("POST", f"{API}/repos/{owner}/{name}/releases", tok, {
        "tag_name": tag, "name": rel_title, "body": body, "draft": False, "prerelease": False,
    })
    if st not in (200, 201):
        st, rel = api("GET", f"{API}/repos/{owner}/{name}/releases/tags/{tag}", tok)
        if st != 200:
            print(f"[x] 创建 Release 失败 {st}: {rel.get('message')}", file=sys.stderr)
            return 5
    upload_url = rel["upload_url"].split("{")[0]
    print("      Release:", rel.get("html_url"))

    print("[4/4] 上传 ZIP 附件 …")
    raw = open(zip_path, "rb").read()
    # ⚠ 不要传 label：GitHub 优先显示 label，会让附件名变成 "Windows x64" 之类，
    #   用户要的是「文件名（含版本号与适用系统）」本身。

    # 先按名字把旧资产查出来删掉，再上传。
    # ⚠ 别指望 422 响应体里带 asset：422 的 body 只有 message，`asset.get("id")`
    #   拿到的是 None，拿它去 DELETE 会打空、旧的还挂着（2027-01-01 踩过）。
    #   真实 id 只能从 releases/{id}/assets 列表里按 name 反查。
    st, assets = api("GET", f"{API}/repos/{owner}/{name}/releases/{rel['id']}/assets?per_page=100", tok)
    if st == 200 and isinstance(assets, list):
        for a in assets:
            if a.get("name") != asset_name:
                continue
            print(f"      同名资产已存在（id={a.get('id')}），先删除 …")
            st_d, body_d = api("DELETE", f"{API}/repos/{owner}/{name}/releases/assets/{a['id']}", tok)
            if st_d not in (200, 204):
                msg = body_d.get("message") if isinstance(body_d, dict) else body_d
                print(f"[x] 删除旧资产失败 {st_d}: {msg}", file=sys.stderr)
                return 6
    elif st != 200:
        print(f"[!] 查资产列表失败 {st}，跳过预清理，直接上传")

    st, asset = api("POST", f"{upload_url}?name={asset_name}", tok, raw=raw,
                    ctype="application/zip")
    if st not in (200, 201):
        print(f"[x] 上传失败 {st}: {asset.get('message')}", file=sys.stderr)
        return 6
    print("      附件:", asset.get("browser_download_url"))

    # ⚠ 不把 .sha256 当附件上传（用户 2026-10-12 明确不要）；本地文件保留，供自查。
    if os.path.isfile(sha_path):
        print("      （本地校验值保留为", os.path.basename(sha_path), "，不上传）")

    print("\n[√] 完成。")
    print("  仓库   :", f"https://github.com/{owner}/{name}")
    print("  Release:", rel.get("html_url"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
