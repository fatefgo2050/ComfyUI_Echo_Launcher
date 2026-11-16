"""把 ComfyUI Echo 启动器发布到 GitHub（推源码 -> 建 Release -> 传 ZIP）。

按**版本号**工作，同一份脚本可发任意版本：

    .venv\\Scripts\\python.exe release\\publish_to_github.py --version 0.1.1 --repo fatefgo2050/ComfyUI_Echo_Launcher --token <PAT>

或先设环境变量再跑：

    set GITHUB_TOKEN=<PAT>
    .venv\\Scripts\\python.exe release\\publish_to_github.py --version 0.1.1 --repo fatefgo2050/ComfyUI_Echo_Launcher

它读的目录/文件（都在本目录下，按版本拼）：

    release\\ComfyUI_Echo_v<版本>\\                            发布暂存仓（含 .git）
    release\\ComfyUI_Echo_v<版本>\\ComfyUI_Echo_Launcher_v<版本>_windows-x64.zip
    release\\ComfyUI_Echo_v<版本>\\RELEASE_NOTES.md            -> Release 正文

要求 token 具备 `repo` 权限（经典 PAT）或 Contents/Releases 读写（细粒度 PAT）。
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

HERE = os.path.dirname(os.path.abspath(__file__))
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


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", required=True, help="版本号，如 0.1.1")
    ap.add_argument("--repo", required=True, help="owner/name，如 fatefgo2050/ComfyUI_Echo_Launcher")
    ap.add_argument("--token", default=os.environ.get("GITHUB_TOKEN", ""))
    ap.add_argument("--private", action="store_true", help="建为私有仓库（默认公开）")
    ap.add_argument("--skip-push", action="store_true",
                    help="跳过 git push（源码已推送过时用，避免网络中断导致后续步骤不执行）")
    args = ap.parse_args()

    ver = args.version.lstrip("v")
    repo_dir = os.path.join(HERE, f"ComfyUI_Echo_v{ver}")
    zip_path = os.path.join(repo_dir, f"ComfyUI_Echo_Launcher_v{ver}_windows-x64.zip")
    sha_path = zip_path + ".sha256"
    notes_path = os.path.join(repo_dir, "RELEASE_NOTES.md")
    tag = f"v{ver}"
    rel_title = f"ComfyUI Echo 启动器 v{ver}"
    asset_name = os.path.basename(zip_path)

    if not args.token:
        print("[x] 缺少 token：--token 或环境变量 GITHUB_TOKEN", file=sys.stderr)
        return 2
    if "/" not in args.repo:
        print("[x] --repo 需形如 owner/name", file=sys.stderr)
        return 2
    for p in (repo_dir, zip_path, notes_path):
        if not os.path.exists(p):
            print(f"[x] 缺少文件/目录：{p}", file=sys.stderr)
            return 2

    if not os.path.isdir(os.path.join(repo_dir, ".git")):
        print(f"[x] {repo_dir} 不是 git 仓库（先在里面 git init 并提交）", file=sys.stderr)
        return 2

    def sh(cmd):
        print("  $", _redact(" ".join(cmd)))
        return subprocess.run(cmd, cwd=repo_dir, text=True)

    r = subprocess.run(["git", "rev-parse", "-q", "--verify", f"refs/tags/{tag}"],
                       cwd=repo_dir, capture_output=True)
    if r.returncode != 0:
        print(f"[x] 本地没有 tag {tag}（先 git tag {tag}）", file=sys.stderr)
        return 2

    owner, name = args.repo.split("/", 1)
    tok = args.token

    print("[1/4] 检查仓库是否存在 …")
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
        print("[2/4] 推送源码与标签 …")
        push_url = f"https://x-access-token:{tok}@github.com/{owner}/{name}.git"
        r = sh(["git", "push", push_url, "main", "--tags", "--force"])
        if r.returncode != 0:
            print("[x] 推送失败（检查 token 权限 / 分支保护）", file=sys.stderr)
            return 4

    print("[3/4] 创建 Release …")
    body = open(notes_path, encoding="utf-8").read()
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
    st, asset = api("POST", f"{upload_url}?name={asset_name}", tok, raw=raw,
                    ctype="application/zip")
    if st not in (200, 201):
        if st == 422:                     # 同名资产已存在 -> 删掉重传
            print("      同名资产已存在，替换 …")
            api("DELETE", f"{API}/repos/{owner}/{name}/releases/assets/{asset.get('id')}", tok)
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
