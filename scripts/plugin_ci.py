#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Desom-OlivaDice-Plugin 的插件 CI 工具。

子命令：
    validate 校验 plugins.json 与所有登记插件
    plan     根据 push 变更或手动输入决定本次要处理的插件
    build    打包 OPK 到 dist/
    release  用 gh CLI 创建 GitHub Release
    render   生成首页可读清单 PLUGINS.md
"""

from __future__ import annotations

import argparse
import ast
import fnmatch
import hashlib
import json
import keyword
import os
import re
import subprocess
import sys
import warnings
import zipfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_FILE = ROOT / "plugins.json"
PLUGINS_MD = ROOT / "PLUGINS.md"
MARKET_DIR = ROOT / "market"
MARKET_SCHEMA_URL = "https://olivos-team.github.io/OlivOSPluginHub/api/v1/feed/schemas/plugin-manifest.schema.json"

MARKET_CATEGORY_MAP = {
    "规则插件": "trpg",
    "实用插件": "utility",
    "娱乐插件": "entertainment",
    "待更新": "trpg",
}
PYTHON_PACKAGES = {
    "PIL": ("Pillow", "PIL"),
    "requests": ("requests", "requests"),
    "psutil": ("psutil", "psutil"),
    "yaml": ("PyYAML", "yaml"),
    "websocket": ("websocket-client", "websocket"),
    "brotli": ("brotli", "brotli"),
    "jieba": ("jieba", "jieba"),
}
PLUGIN_DEP_NAMES = {"OlivaDiceCore", "OlivaDiceNativeGUI"}
# 已登记进 OlivOSPluginHub 的插件依赖可以写入 dependencies.plugins（必需）；未登记的仍暂放 optional_plugins。
MARKET_REGISTERED_PLUGINS = {"OlivaDiceCore", "OlivaDiceNativeGUI"}

WINDOWS_RESERVED = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}

BANNED_DIR_NAMES = {
    ".git", ".github", ".idea", ".vscode",
    "__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache",
    "tests", "tools", "preview", "node_modules",
}
BANNED_FILE_PATTERNS = [
    "*.opk", "*.zip", "*.ipa", "*.pyc", "*.pyo", "*.log", "*.bak",
    ".DS_Store", "Thumbs.db", "desktop.ini",
    ".gitignore", ".flake8", ".ruff.toml",
    "test_*.py", "*_test.py", "conftest.py",
    "pack.py", "build_opk.py",
    "*论坛发布文档*.md", "发布说明.md",
]


class CiError(Exception):
    pass


def strict_json_load(path: Path) -> dict[str, Any]:
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        raise CiError(f"{path.relative_to(ROOT).as_posix()}: 存在 UTF-8 BOM")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CiError(f"{path.relative_to(ROOT).as_posix()}: 不是合法 UTF-8: {exc}") from exc
    try:
        data = json.loads(text, parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)))
    except ValueError as exc:
        raise CiError(f"{path.relative_to(ROOT).as_posix()}: 不是合法严格 JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise CiError(f"{path.relative_to(ROOT).as_posix()}: 顶层必须是 JSON 对象")
    return data


def load_manifest() -> dict[str, Any]:
    if not MANIFEST_FILE.is_file():
        raise CiError("缺少 plugins.json")
    data = strict_json_load(MANIFEST_FILE)
    if data.get("schema_version") != 1:
        raise CiError("plugins.json schema_version 必须为 1")
    plugins = data.get("plugins")
    if not isinstance(plugins, list) or not plugins:
        raise CiError("plugins.json 的 plugins 必须是非空数组")
    return data


def entry_root(entry: dict[str, Any]) -> Path:
    rel = entry.get("path")
    if not isinstance(rel, str) or not rel or rel.startswith("/") or "\\" in rel:
        raise CiError(f"插件 {entry.get('namespace')}: path 非法: {rel!r}")
    parts = rel.split("/")
    if ".." in parts or "." in parts:
        raise CiError(f"插件 {entry.get('namespace')}: path 不能包含 .. 或 .: {rel!r}")
    root = (ROOT / rel).resolve()
    try:
        root.relative_to(ROOT.resolve())
    except ValueError as exc:
        raise CiError(f"插件 {entry.get('namespace')}: path 不在仓库内: {rel!r}") from exc
    if not root.is_dir():
        raise CiError(f"插件 {entry.get('namespace')}: 目录不存在: {rel}")
    return root


def validate_namespace(namespace: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(namespace, str) or not namespace:
        return ["namespace 必须是非空字符串"]
    if len(namespace) > 128:
        errors.append("namespace 长度不能超过 128")
    if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", namespace):
        errors.append(f"namespace {namespace!r} 不符合 ^[A-Za-z_][A-Za-z0-9_]*$")
    if keyword.iskeyword(namespace):
        errors.append(f"namespace {namespace!r} 是 Python 关键字")
    if namespace.upper() in WINDOWS_RESERVED:
        errors.append(f"namespace {namespace!r} 是 Windows 保留设备名")
    return errors


def load_app_json(root: Path) -> dict[str, Any]:
    app_path = root / "app.json"
    if not app_path.is_file():
        raise CiError(f"缺少 app.json: {root.relative_to(ROOT).as_posix()}")
    return strict_json_load(app_path)


def validate_entry(entry: dict[str, Any], app: dict[str, Any] | None = None) -> dict[str, Any]:
    errors: list[str] = []
    ns = entry.get("namespace")
    errors.extend(validate_namespace(ns))
    for field in ("name", "category", "description", "path"):
        if not isinstance(entry.get(field), str) or not entry[field].strip():
            errors.append(f"plugins.json 缺少字段 {field}")
    forum_url = entry.get("forum_url")
    if forum_url not in (None, "") and (not isinstance(forum_url, str) or not forum_url.startswith("https://")):
        errors.append("forum_url 必须是 https:// 链接")
    description = entry.get("description")
    if isinstance(description, str) and forum_url and isinstance(forum_url, str) and forum_url not in description:
        errors.append("description 需要包含 forum_url（模板：详情请查看论坛发布链接：<论坛链接>）")
    tags = entry.get("tags")
    if not isinstance(tags, list) or not tags:
        errors.append("plugins.json 缺少字段 tags")
    else:
        if len(tags) > 8:
            errors.append("tags 最多 8 个")
        if len(set(tags)) != len(tags):
            errors.append("tags 不能重复")
        for tag in tags:
            if not isinstance(tag, str) or not re.match(r"^[a-z0-9\u4e00-\u9fff][a-z0-9\u4e00-\u9fff-]{0,23}$", tag):
                errors.append(f"tag 非法: {tag!r}（需为小写字母/数字/中文/连字符，最长 24 字符）")
    exclude = entry.get("exclude", [])
    if not isinstance(exclude, list) or not all(isinstance(x, str) and x for x in exclude):
        errors.append("exclude 必须是字符串数组")
        exclude = []

    root = entry_root(entry)
    if app is None:
        app = load_app_json(root)

    for field in ("namespace", "name", "author", "version", "svn", "compatible_svn"):
        if field not in app:
            errors.append(f"app.json 缺少必填字段 {field}")
    if app.get("namespace") != ns:
        errors.append(f"app.json namespace ({app.get('namespace')!r}) 与 plugins.json ({ns!r}) 不一致")
    for field in ("namespace", "name", "author", "version"):
        if field in app and (not isinstance(app[field], str) or not app[field].strip()):
            errors.append(f"app.json 字段 {field} 必须是非空字符串")
    for field in ("svn", "compatible_svn"):
        if field in app and (not isinstance(app[field], int) or isinstance(app[field], bool) or app[field] < 0):
            errors.append(f"app.json 字段 {field} 必须是非负整数")

    files = collect_files(root, exclude)
    rels = {rel for rel, _ in files}
    if "app.json" not in rels:
        errors.append("打包文件里缺少 app.json")
    if "main.py" not in rels:
        errors.append("打包文件里缺少根目录 main.py（OPK 要求平铺结构）")
    elif (root / "main.py").stat().st_size == 0:
        errors.append("main.py 是空文件")

    info = app.get("info")
    if not isinstance(info, str) or not info.strip():
        errors.append("app.json 缺少 info（市场 summary 将直接使用它）")
    else:
        if len(info) < 10 or len(info) > 120:
            errors.append(f"app.json info 长度必须为 10-120 字符（当前 {len(info)}），市场 summary 会直接使用它")
        if "\r" in info or "\n" in info:
            errors.append("app.json info 必须是单行文本")

    for rel, path in files:
        if rel.endswith(".opk") or rel.endswith(".zip"):
            errors.append(f"打包文件里不允许内嵌 OPK/ZIP: {rel}")
        if rel.endswith(".py"):
            try:
                source = path.read_bytes().decode("utf-8")
            except UnicodeDecodeError as exc:
                errors.append(f"{rel}: 不是合法 UTF-8: {exc}")
                continue
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", SyntaxWarning)
                    ast.parse(source, filename=rel)
            except SyntaxError as exc:
                errors.append(f"{rel}: Python 语法错误: {exc.msg} (line {exc.lineno})")

    if errors:
        raise CiError(f"插件 {ns} 校验失败:\n  - " + "\n  - ".join(errors))
    return {"entry": entry, "root": root, "app": app, "files": files}


def excluded_path(rel: str, patterns: list[str]) -> bool:
    segments = rel.split("/")
    for raw in patterns:
        pat = raw[:-3] if raw.endswith("/**") else raw
        if fnmatch.fnmatchcase(rel, raw) or fnmatch.fnmatchcase(rel, pat):
            return True
        if any(fnmatch.fnmatchcase(seg, pat) for seg in segments):
            return True
    return False


def banned_dir(name: str) -> bool:
    return name in BANNED_DIR_NAMES or name.endswith("_tests")


def banned_file(name: str) -> bool:
    return any(fnmatch.fnmatchcase(name, pat) for pat in BANNED_FILE_PATTERNS)


def collect_files(root: Path, excludes: list[str]) -> list[tuple[str, Path]]:
    """收集要打进 OPK 的文件：排除缓存、测试、工具、文档与插件自定义排除项。"""
    result: list[tuple[str, Path]] = []
    for current, dirs, names in os.walk(root):
        cur = Path(current)
        rel_dir = cur.relative_to(root).as_posix()
        if rel_dir == ".":
            rel_dir = ""
        kept_dirs = []
        for d in sorted(dirs):
            if banned_dir(d):
                continue
            rel = f"{rel_dir}/{d}" if rel_dir else d
            if excluded_path(rel, excludes):
                continue
            kept_dirs.append(d)
        dirs[:] = kept_dirs
        for name in sorted(names):
            if banned_file(name):
                continue
            rel = f"{rel_dir}/{name}" if rel_dir else name
            if excluded_path(rel, excludes):
                continue
            path = cur / name
            if path.is_symlink():
                raise CiError(f"插件目录不允许符号链接: {rel}")
            if path.is_file():
                result.append((rel, path))
    result.sort(key=lambda item: item[0])
    return result


def read_spdx_license(root: Path) -> str:
    license_path = root / "LICENSE"
    if not license_path.is_file():
        raise CiError(f"缺少 LICENSE: {root.relative_to(ROOT).as_posix()}")
    text = license_path.read_text(encoding="utf-8", errors="replace")
    match = re.search(r"SPDX-License-Identifier:\s*([A-Za-z0-9.+\-]+)", text)
    if not match:
        raise CiError(f"LICENSE 缺少 SPDX-License-Identifier: {root.relative_to(ROOT).as_posix()}")
    return match.group(1)


def _handler_catches_import_error(handler: ast.ExceptHandler) -> bool:
    if handler.type is None:
        return True
    exceptions = handler.type.elts if isinstance(handler.type, ast.Tuple) else [handler.type]
    for exc in exceptions:
        if isinstance(exc, ast.Name) and exc.id in ("ImportError", "ModuleNotFoundError", "Exception", "BaseException"):
            return True
    return False


def scan_dependencies(record: dict[str, Any]) -> dict[str, Any]:
    entry = record["entry"]
    ns = entry["namespace"]
    files = record["files"]
    local_modules: set[str] = set()
    for rel, _ in files:
        if rel.endswith(".py"):
            parts = rel.split("/")
            if len(parts) == 1:
                local_modules.add(Path(parts[0]).stem)
            else:
                local_modules.add(parts[0])
    local_modules.add(ns)

    required_plugins: set[str] = set()
    optional_plugins: set[str] = set()
    required_python: dict[str, tuple[str, str]] = {}
    optional_python: dict[str, tuple[str, str]] = {}
    unknown: set[str] = set()

    def record_import(module: str, optional: bool) -> None:
        root = module.split(".")[0]
        if not root:
            return
        if root in local_modules or root.lower() == "olivos" or root == "plugin":
            return
        if root in sys.stdlib_module_names or root in sys.builtin_module_names:
            return
        if root in PLUGIN_DEP_NAMES:
            (optional_plugins if optional else required_plugins).add(root)
            return
        if root in PYTHON_PACKAGES:
            target = optional_python if optional else required_python
            target[root] = PYTHON_PACKAGES[root]
            return
        if not optional:
            unknown.add(root)

    def walk(node: ast.AST, optional: bool) -> None:
        if isinstance(node, ast.Try):
            catches = any(_handler_catches_import_error(h) for h in node.handlers)
            for child in node.body:
                walk(child, optional or catches)
            for handler in node.handlers:
                walk(handler, optional)
            for child in node.orelse:
                walk(child, optional)
            for child in node.finalbody:
                walk(child, optional)
            return
        if isinstance(node, ast.Import):
            for alias in node.names:
                record_import(alias.name, optional)
            return
        if isinstance(node, ast.ImportFrom):
            if node.level == 0 and node.module:
                record_import(node.module, optional)
            return
        for child in ast.iter_child_nodes(node):
            walk(child, optional)

    for rel, path in files:
        if not rel.endswith(".py"):
            continue
        try:
            source = path.read_bytes().decode("utf-8")
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", SyntaxWarning)
                tree = ast.parse(source, filename=rel)
        except (UnicodeDecodeError, SyntaxError) as exc:
            raise CiError(f"{ns}: 依赖分析失败 {rel}: {exc}") from exc
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            walk(tree, False)

    if unknown:
        raise CiError(f"{ns}: 存在未映射的内置库导入，请在 PYTHON_PACKAGES 中补充: {sorted(unknown)}")

    python_deps: list[dict[str, Any]] = []
    for module in sorted(required_python):
        package, import_name = required_python[module]
        python_deps.append({"package": package, "import_name": import_name})
    for module in sorted(optional_python):
        if module in required_python:
            continue
        package, import_name = optional_python[module]
        python_deps.append({"package": package, "import_name": import_name, "optional": True})

    return {
        "plugins": [{"namespace": dep} for dep in sorted(required_plugins)],
        "optional_plugins": [{"namespace": dep} for dep in sorted(optional_plugins - required_plugins)],
        "conflicts": [],
        "python": python_deps,
    }


def market_manifest_path(namespace: str) -> Path:
    return MARKET_DIR / namespace / "olivos-plugin.json"


def make_market_manifest(record: dict[str, Any]) -> dict[str, Any]:
    entry = record["entry"]
    app = record["app"]
    root = record["root"]
    ns = entry["namespace"]
    repo_url = "https://github.com/0Desom0/Desom-OlivaDice-Plugin"
    category = MARKET_CATEGORY_MAP.get(entry.get("category", ""))
    if category is None:
        raise CiError(f"{ns}: 未映射的市场 category: {entry.get('category')!r}")
    deps = scan_dependencies(record)
    own_namespaces = {item["namespace"] for item in load_manifest()["plugins"] if isinstance(item, dict)}
    required_plugins = []
    optional_plugins = list(deps["optional_plugins"])
    for dep in deps["plugins"]:
        if dep.get("namespace") in own_namespaces or dep.get("namespace") in MARKET_REGISTERED_PLUGINS:
            required_plugins.append(dep)
        else:
            optional_plugins.append({
                "namespace": dep.get("namespace"),
                "reason": "核心插件尚未在插件市场登记，暂按可选联动插件声明",
            })
    deps["plugins"] = required_plugins
    deps["optional_plugins"] = optional_plugins
    data: dict[str, Any] = {
        "$schema": MARKET_SCHEMA_URL,
        "schema_version": 1,
        "namespace": ns,
        "summary": app["info"],
        "description": entry["description"],
        "category": category,
        "tags": list(entry["tags"]),
        "license": read_spdx_license(root),
        "homepage": repo_url,
        "repository": repo_url,
        "docs": entry.get("forum_url") or repo_url,
        "issues": repo_url + "/issues",
        "maintainers": [{"name": "Desom-fu", "github": "Desom-fu"}],
        "compatibility": {"min_olivos_svn": app["compatible_svn"]},
        "dependencies": deps,
        "release": {
            "asset_name": f"{ns}.opk",
            "tag_pattern": rf"^{re.escape(ns)}-v[0-9]+(?:\.[0-9]+)*-svn[0-9]+$",
        },
    }
    if entry.get("forum_url"):
        data["forum_url"] = entry["forum_url"]
    return data


def validate_market_manifest_data(data: dict[str, Any], ns: str) -> list[str]:
    errors: list[str] = []
    if data.get("schema_version") != 1:
        errors.append("schema_version 必须为 1")
    if data.get("namespace") != ns:
        errors.append("namespace 与条目不一致")
    summary = data.get("summary")
    if not isinstance(summary, str) or len(summary) < 10 or len(summary) > 120 or "\n" in summary or "\r" in summary:
        errors.append("summary 必须为 10-120 字符单行文本")
    description = data.get("description")
    if not isinstance(description, str) or not description or len(description) > 8000:
        errors.append("description 必须为 1-8000 字符")
    if data.get("category") not in ("core", "trpg", "utility", "entertainment", "admin", "adapter", "webui", "other"):
        errors.append(f"category 非法: {data.get('category')!r}")
    tags = data.get("tags")
    if not isinstance(tags, list) or not tags or len(tags) > 8 or len(set(tags)) != len(tags):
        errors.append("tags 必须为 1-8 个且不重复")
    elif any(not isinstance(tag, str) or not re.match(r"^[a-z0-9\u4e00-\u9fff][a-z0-9\u4e00-\u9fff-]{0,23}$", tag) for tag in tags):
        errors.append("tags 含非法字符")
    if not isinstance(data.get("license"), str) or not data["license"]:
        errors.append("license 缺失")
    raw_release = data.get("release")
    release = raw_release if isinstance(raw_release, dict) else {}
    if release.get("asset_name") != f"{ns}.opk":
        errors.append("release.asset_name 必须为 <namespace>.opk")
    tag_pattern = release.get("tag_pattern")
    if not isinstance(tag_pattern, str) or not tag_pattern:
        errors.append("release.tag_pattern 缺失（auto_release 筛选 Release 用）")
    else:
        try:
            re.compile(tag_pattern)
        except re.error as exc:
            errors.append(f"release.tag_pattern 不是合法正则: {exc}")
    return errors


def write_market_manifests(records: list[dict[str, Any]]) -> list[Path]:
    written: list[Path] = []
    for record in records:
        ns = record["entry"]["namespace"]
        data = make_market_manifest(record)
        errors = validate_market_manifest_data(data, ns)
        if errors:
            raise CiError(f"{ns}: 生成的 olivos-plugin.json 校验失败:\n  - " + "\n  - ".join(errors))
        path = market_manifest_path(ns)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        written.append(path)
    return written


def validate_market_manifests(records: list[dict[str, Any]]) -> None:
    for record in records:
        ns = record["entry"]["namespace"]
        expected = make_market_manifest(record)
        errors = validate_market_manifest_data(expected, ns)
        if errors:
            raise CiError(f"{ns}: olivos-plugin.json 校验失败:\n  - " + "\n  - ".join(errors))
        path = market_manifest_path(ns)
        if not path.is_file():
            raise CiError(f"{ns}: 缺少 {path.relative_to(ROOT).as_posix()}，请运行 python scripts/plugin_ci.py render --write")
        try:
            actual = strict_json_load(path)
        except CiError as exc:
            raise CiError(f"{ns}: {exc}") from exc
        if actual != expected:
            raise CiError(f"{ns}: {path.relative_to(ROOT).as_posix()} 已过期，请运行 python scripts/plugin_ci.py render --write")


def validate_all() -> list[dict[str, Any]]:
    manifest = load_manifest()
    plugins = manifest["plugins"]
    seen_ns: dict[str, str] = {}
    seen_paths: dict[str, str] = {}
    records: list[dict[str, Any]] = []
    for entry in plugins:
        if not isinstance(entry, dict):
            raise CiError("plugins.json 的 plugins 条目必须是对象")
        ns = entry.get("namespace")
        cf = str(ns).casefold()
        if cf in seen_ns:
            raise CiError(f"namespace 大小写冲突: {seen_ns[cf]} vs {ns}")
        seen_ns[cf] = str(ns)
        path = str(entry.get("path"))
        if path in seen_paths:
            raise CiError(f"path 被重复登记: {path}")
        seen_paths[path] = str(ns)
        records.append(validate_entry(entry))
    return records


def make_tag(ns: str, app: dict[str, Any]) -> str:
    return f"{ns}-v{app['version']}-svn{app['svn']}"


def release_url(repo: str, tag: str) -> str:
    return f"https://github.com/{repo}/releases/tag/{tag}"


def notes_for(entry: dict[str, Any], app: dict[str, Any]) -> str:
    lines = [
        f"## {entry['name']} v{app['version']}（svn {app['svn']}）",
        "",
        str(app.get("info") or entry.get("name") or ""),
        "",
        f"- 详细介绍：{entry.get('description', '')}",
        f"- 标签：{'、'.join(entry.get('tags') or [])}",
        f"- Namespace：`{entry['namespace']}`",
        f"- 插件目录：`{entry['path']}`",
        f"- 兼容 SVN：`{app.get('compatible_svn')}`",
    ]
    if entry.get("forum_url"):
        lines.append(f"- 论坛发布帖：{entry['forum_url']}")
    return "\n".join(lines) + "\n"


def cmd_validate(_args: argparse.Namespace) -> int:
    records = validate_all()
    validate_market_manifests(records)
    total_files = sum(len(r["files"]) for r in records)
    print(f"OK 校验 {len(records)} 个插件，共 {total_files} 个待打包文件，市场清单同步")
    return 0


def git(args: list[str], check: bool = True) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(
        ["git", "-C", str(ROOT), "-c", "core.quotepath=false", *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if check and proc.returncode != 0:
        raise CiError(f"git {' '.join(args)} 失败: {proc.stderr.strip()}")
    return proc


def git_show_json(rev: str, rel: str) -> dict[str, Any] | None:
    proc = git(["show", f"{rev}:{rel}"], check=False)
    if proc.returncode != 0:
        return None
    try:
        data = json.loads(proc.stdout)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def changed_files(before: str, after: str) -> set[str]:
    if not before or set(before) == {"0"}:
        proc = git(["ls-files"])
        return {line for line in proc.stdout.splitlines() if line}
    proc = git(["diff", "--name-only", before, after])
    return {line for line in proc.stdout.splitlines() if line}


def parse_namespaces(raw: str) -> list[str]:
    return [item for item in re.split(r"[\s,，;；]+", raw.strip()) if item]


def cmd_plan(args: argparse.Namespace) -> int:
    manifest = load_manifest()
    entries = manifest["plugins"]
    by_ns = {entry["namespace"]: entry for entry in entries}

    event = args.event or os.environ.get("EVENT_NAME", "workflow_dispatch")
    before = args.before if args.before is not None else os.environ.get("EVENT_BEFORE", "")
    after = args.after if args.after is not None else os.environ.get("EVENT_AFTER", "")
    raw_namespaces = args.namespaces if args.namespaces is not None else os.environ.get("INPUT_NAMESPACES", "")
    raw_force = args.force if args.force is not None else os.environ.get("INPUT_FORCE", "")
    force = str(raw_force).lower() in ("1", "true", "yes", "on")

    targets: list[dict[str, str]] = []

    if event == "workflow_dispatch":
        requested = parse_namespaces(str(raw_namespaces))
        if not requested:
            for entry in entries:
                validate_entry(entry)
                targets.append({"namespace": entry["namespace"], "reason": "manual-all"})
        else:
            for ns in requested:
                if ns not in by_ns:
                    raise CiError(f"手动指定的 namespace 不在 plugins.json 中: {ns}")
                validate_entry(by_ns[ns])
                targets.append({"namespace": ns, "reason": "manual"})
    else:
        changed = changed_files(before, after)
        old_manifest = git_show_json(before, "plugins.json") if before and set(before) != {"0"} else None
        old_entries = {}
        if isinstance(old_manifest, dict) and isinstance(old_manifest.get("plugins"), list):
            for item in old_manifest["plugins"]:
                if isinstance(item, dict) and isinstance(item.get("namespace"), str):
                    old_entries[item["namespace"]] = item

        for entry in entries:
            ns = entry["namespace"]
            root_rel = entry["path"]
            record = validate_entry(entry)
            app = record["app"]
            reasons: list[str] = []
            app_json_rel = f"{root_rel}/app.json"
            market_rel = f"market/{ns}/olivos-plugin.json"
            if app_json_rel in changed:
                reasons.append("app.json")
            if (old_manifest is not None and old_entries.get(ns) != entry) or market_rel in changed:
                reasons.append("manifest")

            if app_json_rel in changed:
                old_app = git_show_json(before, app_json_rel)
                if isinstance(old_app, dict):
                    old_version, old_svn = old_app.get("version"), old_app.get("svn")
                    new_version, new_svn = app.get("version"), app.get("svn")
                    if (old_version, old_svn) == (new_version, new_svn):
                        raise CiError(
                            f"{ns}: app.json 有改动，但 version/svn 仍是 {new_version}/{new_svn}；"
                            "请先升级 version 或 svn 再提交，避免重复版本跳过发布。"
                        )

            if reasons:
                targets.append({"namespace": ns, "reason": "+".join(reasons)})

    plan = {
        "event": event,
        "force": force,
        "targets": targets,
        "namespaces": [item["namespace"] for item in targets],
    }
    out_path = Path(args.output)
    out_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    gh_output = os.environ.get("GITHUB_OUTPUT")
    if gh_output:
        with open(gh_output, "a", encoding="utf-8") as fh:
            fh.write(f"has_targets={'true' if targets else 'false'}\n")

    if not targets:
        if event != "workflow_dispatch" and before and set(before) != {"0"}:
            old_manifest = git_show_json(before, "plugins.json")
            if old_manifest is None:
                print("plugins.json 首次出现：本次只做校验，不批量发布；需要全量发布请手动触发 workflow_dispatch。")
        print("本次没有需要打包发布的插件。")
    else:
        print(f"本次目标（{len(targets)} 个）:")
        for item in targets:
            print(f"  - {item['namespace']} ({item['reason']})")
        if force:
            print("force=true：已存在的同名 Release 将被重建。")
    return 0


def cmd_build(args: argparse.Namespace) -> int:
    manifest = load_manifest()
    by_ns = {entry["namespace"]: entry for entry in manifest["plugins"]}

    if args.plan:
        plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
        namespaces = plan.get("namespaces", [])
    elif args.namespaces:
        namespaces = parse_namespaces(args.namespaces)
    else:
        namespaces = [entry["namespace"] for entry in manifest["plugins"]]

    out_dir = Path(args.output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    built: list[dict[str, Any]] = []

    for ns in namespaces:
        if ns not in by_ns:
            raise CiError(f"namespace 不在 plugins.json 中: {ns}")
        entry = by_ns[ns]
        record = validate_entry(entry)
        app = record["app"]
        files = record["files"]
        target_dir = out_dir / ns
        target_dir.mkdir(parents=True, exist_ok=True)
        opk_path = target_dir / f"{ns}.opk"
        rels: list[str] = []
        with zipfile.ZipFile(opk_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
            for rel, path in files:
                data = path.read_bytes()
                info = zipfile.ZipInfo(rel, date_time=(1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o100644 << 16
                archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
                rels.append(rel)
        with zipfile.ZipFile(opk_path) as archive:
            if archive.testzip() is not None:
                raise CiError(f"{ns}: OPK 完整性检查失败")
            if sorted(archive.namelist()) != rels:
                raise CiError(f"{ns}: OPK 文件清单不一致")
        payload = opk_path.read_bytes()
        sha256 = hashlib.sha256(payload).hexdigest()
        notes_path = target_dir / "RELEASE_NOTES.md"
        notes_path.write_text(notes_for(entry, app), encoding="utf-8")
        tag = make_tag(ns, app)
        built.append({
            "namespace": ns,
            "name": entry["name"],
            "category": entry.get("category", ""),
            "version": app["version"],
            "svn": app["svn"],
            "tag": tag,
            "release_title": f"{entry['name']} v{app['version']} (svn {app['svn']})",
            "asset_name": f"{ns}.opk",
            "asset_path": opk_path.as_posix(),
            "notes_path": notes_path.as_posix(),
            "size": len(payload),
            "sha256": sha256,
            "file_count": len(rels),
            "forum_url": entry.get("forum_url", ""),
            "summary": app.get("info", ""),
            "description": entry.get("description", ""),
            "tags": list(entry.get("tags") or []),
            "path": entry["path"],
        })
        print(f"BUILT {ns}: {len(rels)} files, {len(payload)} B, sha256={sha256}")

    (out_dir / "build-manifest.json").write_text(
        json.dumps({"plugins": built}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return 0


def gh(args: list[str], *, check: bool = True, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    merged_env = os.environ.copy()
    if env:
        merged_env.update(env)
    proc = subprocess.run(
        ["gh", *args], capture_output=True, text=True, encoding="utf-8", errors="replace", env=merged_env,
    )
    if check and proc.returncode != 0:
        raise CiError(f"gh {' '.join(args)} 失败: {proc.stderr.strip() or proc.stdout.strip()}")
    return proc


def release_exists(repo: str, tag: str, env: dict[str, str] | None = None) -> dict[str, Any] | None:
    proc = gh(["api", f"repos/{repo}/releases/tags/{tag}"], check=False, env=env)
    if proc.returncode != 0:
        return None
    try:
        data = json.loads(proc.stdout)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def cmd_release(args: argparse.Namespace) -> int:
    manifest_path = Path(args.manifest)
    build = json.loads(manifest_path.read_text(encoding="utf-8"))
    items = build.get("plugins", [])
    repo = args.repo or os.environ.get("GITHUB_REPOSITORY", "")
    if not repo:
        raise CiError("缺少 --repo 或 GITHUB_REPOSITORY")
    force = args.force
    plan_path = Path(args.plan) if args.plan else manifest_path.parent.parent / "plan.json"
    plan_reasons: dict[str, str] = {}
    if plan_path.is_file():
        try:
            plan_data = json.loads(plan_path.read_text(encoding="utf-8"))
            if not args.force:
                force = bool(plan_data.get("force"))
            for target in plan_data.get("targets", []):
                if isinstance(target, dict) and isinstance(target.get("namespace"), str):
                    plan_reasons[target["namespace"]] = str(target.get("reason") or "")
        except ValueError:
            pass
    target = args.target or os.environ.get("GITHUB_SHA", "")
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not token and not args.dry_run:
        raise CiError("缺少 GH_TOKEN / GITHUB_TOKEN")
    env = {"GH_TOKEN": token} if token else None

    for item in items:
        tag = item["tag"]
        asset = Path(item["asset_path"])
        recreate = force or "manifest" in plan_reasons.get(item["namespace"], "")
        existing = release_exists(repo, tag, env=env) if not args.dry_run else None
        if existing:
            if recreate:
                if args.dry_run:
                    print(f"[dry-run] 删除已有 Release {tag} 并重建")
                else:
                    gh(["release", "delete", tag, "--repo", repo, "--yes", "--cleanup-tag"], env=env)
            else:
                names = [a.get("name") for a in existing.get("assets", [])]
                if item["asset_name"] in names:
                    print(f"SKIP {tag}: Release 已存在")
                    continue
                raise CiError(f"{tag}: Release 已存在但缺少资产 {item['asset_name']}；请用 force 重建或检查 Release")
        create_args = [
            "release", "create", tag, str(asset),
            "--repo", repo,
            "--title", item["release_title"],
            "--notes-file", item["notes_path"],
        ]
        if target:
            create_args += ["--target", target]
        if args.dry_run:
            print(f"[dry-run] gh release create {tag} {asset.name} ({item['sha256']})")
            continue
        gh(create_args, env=env)
        done = release_exists(repo, tag, env=env)
        if not done:
            raise CiError(f"{tag}: 创建后无法读取 Release")
        assets = {a.get("name"): a for a in done.get("assets", [])}
        uploaded = assets.get(item["asset_name"])
        if not uploaded:
            raise CiError(f"{tag}: Release 中找不到资产 {item['asset_name']}")
        if uploaded.get("size") != item["size"]:
            raise CiError(f"{tag}: 资产大小不一致，期望 {item['size']}，实际 {uploaded.get('size')}")
        digest = uploaded.get("digest")
        if isinstance(digest, str) and digest.startswith("sha256:") and digest[7:] != item["sha256"]:
            raise CiError(f"{tag}: 资产摘要不一致，期望 {item['sha256']}，实际 {digest}")
        print(f"RELEASED {tag}: {done.get('html_url', '')}")
    return 0


def escape_table(text: str) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ").strip()


def render_markdown() -> str:
    records = validate_all()
    manifest = load_manifest()
    repo = manifest.get("repository") or os.environ.get("GITHUB_REPOSITORY", "0Desom0/Desom-OlivaDice-Plugin")
    entries = [record["entry"] for record in records]

    groups: list[tuple[str, list[dict[str, Any]]]] = []
    group_index: dict[str, int] = {}
    for entry in entries:
        cat = str(entry.get("category") or "插件")
        if cat not in group_index:
            group_index[cat] = len(groups)
            groups.append((cat, []))
        groups[group_index[cat]][1].append(entry)

    lines = [
        "# OlivOS 插件清单",
        "",
        "> 本文件由 CI 根据 `plugins.json` 与各插件 `app.json` 自动生成，请勿手改。",
        "",
        f"仓库：<https://github.com/{repo}> · 共 {len(entries)} 个插件",
        "",
    ]
    for cat, items in groups:
        lines += [f"## {cat}（{len(items)}）", "", "| 插件 | 版本 | 一句话介绍 | 详细介绍 | 标签 | 下载 |", "| --- | --- | --- | --- | --- | --- |"]
        for entry in items:
            app = load_app_json(entry_root(entry))
            ns = entry["namespace"]
            name = escape_table(entry["name"])
            summary = escape_table(app.get("info", ""))
            description = escape_table(entry.get("description", ""))
            tags = escape_table("、".join(entry.get("tags") or []))
            url = release_url(repo, make_tag(ns, app))
            lines.append(
                f"| `{ns}` {name} | v{app['version']}（svn {app['svn']}，兼容 {app.get('compatible_svn')}） "
                f"| {summary} | {description} | {tags} | [下载]({url}) |"
            )
        lines.append("")
    lines += [
        "---",
        "",
        "新增或修改插件：在 `plugins.json` 登记/更新条目，并在插件目录提交 `app.json`；",
        "push 到 `main` 后 CI 会自动校验、打包并创建 Release，也可以手动触发 workflow 指定 namespace。",
        "",
    ]
    return "\n".join(lines)


def cmd_render(args: argparse.Namespace) -> int:
    text = render_markdown()
    if args.write:
        PLUGINS_MD.write_text(text, encoding="utf-8")
        records = validate_all()
        written = write_market_manifests(records)
        print(f"已写入 {PLUGINS_MD.relative_to(ROOT).as_posix()} 和 {len(written)} 个市场清单")
    else:
        print(text)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Desom-OlivaDice-Plugin 插件 CI 工具")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("validate", help="校验 plugins.json 与所有登记插件")

    p_plan = sub.add_parser("plan", help="计算本次要处理的插件")
    p_plan.add_argument("--event", choices=["push", "workflow_dispatch"])
    p_plan.add_argument("--before")
    p_plan.add_argument("--after")
    p_plan.add_argument("--namespaces")
    p_plan.add_argument("--force")
    p_plan.add_argument("--output", required=True)

    p_build = sub.add_parser("build", help="打包 OPK")
    p_build.add_argument("--plan")
    p_build.add_argument("--namespaces")
    p_build.add_argument("--output-dir", required=True)

    p_release = sub.add_parser("release", help="创建 GitHub Release")
    p_release.add_argument("--manifest", required=True)
    p_release.add_argument("--repo")
    p_release.add_argument("--target")
    p_release.add_argument("--plan")
    p_release.add_argument("--force", action="store_true")
    p_release.add_argument("--dry-run", action="store_true")

    p_render = sub.add_parser("render", help="生成 PLUGINS.md")
    p_render.add_argument("--write", action="store_true")

    args = parser.parse_args(argv)
    handlers = {
        "validate": cmd_validate,
        "plan": cmd_plan,
        "build": cmd_build,
        "release": cmd_release,
        "render": cmd_render,
    }
    try:
        return handlers[args.command](args)
    except CiError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
