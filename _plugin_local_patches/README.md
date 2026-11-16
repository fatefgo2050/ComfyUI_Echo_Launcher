# 插件本地修改补丁存档

2026-10-23 升级 8 个 ComfyUI 插件时建立。
原因：那次升级用的是 `git reset --hard`（强制对齐上游），会连同插件里的**本地修改一起冲掉**。
所以把本地改动导成 patch 留档，冲掉后再补回去。

## 文件清单

| 文件 | 改了什么 | 状态 |
|---|---|---|
| `Comfyui-zhenzhen.patch` | `AiHelper.py` 端口 8080→8081；`web/js/Comfly_mjstyle.js` 里的 fetch URL 同步改 8081 | **有效，已应用**（但是未提交的工作区改动） |
| `Swwan.patch` 第一段 | `registry.py` 的 `read_text()` 加 `encoding='utf-8'` | **有效，已应用**（未提交） |
| `Swwan.patch` 第二段 | `swwan_seed.js` 给 `structuredClone` 加 JSON 回退 | **作废** —— 上游 `a7e241d`（2026-10-09）已自己重写，不再用 structuredClone |
| `ComfyUI-NewBie-LLM-Formatter.patch` | 无 | 空文件，那个插件当时没有本地改动 |

## ⚠ 重要提醒

`Comfyui-zhenzhen` 和 `Swwan` 的修改目前是**未提交的工作区改动**：

```
Comfyui-zhenzhen:  M AiHelper.py
                   M web/js/Comfly_mjstyle.js
Swwan:             M registry.py
```

**下次再点「更新插件」这两处又会被冲掉。**
冲掉后用下面命令恢复：

```powershell
cd D:\ComfyUI\ComfyUI\custom_nodes\Comfyui-zhenzhen
git apply D:\WorkBuddy_Workspace\Comfyui_Echo\_plugin_local_patches\Comfyui-zhenzhen.patch

cd D:\ComfyUI\ComfyUI\custom_nodes\Swwan
git apply --include=registry.py D:\WorkBuddy_Workspace\Comfyui_Echo\_plugin_local_patches\Swwan.patch
```

（Swwan 那份要用 `--include` 只应用 `registry.py` 那段，否则第二段已作废的会报冲突。）
