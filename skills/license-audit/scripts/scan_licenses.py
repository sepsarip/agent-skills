#!/usr/bin/env python3
"""scan_licenses.py - Scans codebase for package manifests, lockfiles, and digital assets.

Extracts declared dependency versions, licenses, and asset paths using Python 3
standard library only (zero pip dependencies).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    import tomllib  # type: ignore[import-not-found]
except ImportError:
    tomllib = None

IGNORED_DIRS = {
    ".git",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    ".tox",
    "target",
    "dist",
    "build",
    ".idea",
    ".vscode",
}

FONT_EXTENSIONS = {".woff", ".woff2", ".ttf", ".otf", ".eot"}
ICON_EXTENSIONS = {".svg", ".ico"}
LICENSE_FILE_PATTERN = re.compile(
    r"^(LICENSE|COPYING|NOTICE|THIRD_PARTY_NOTICES?|PATENTS?)([-._].*)?$",
    re.IGNORECASE,
)
VENDORED_DIRS = {"vendor", "third_party"}
_SPDX_ID_PATTERN = re.compile(
    r"SPDX-License-Identifier:[ \t]*([A-Za-z0-9.()+\- \t]{1,120})",
    re.IGNORECASE,
)
_VENDORED_LICENSE_PATTERN = re.compile(
    r"^(LICENSE|COPYING|NOTICE)([-._].*)?$",
    re.IGNORECASE,
)
_MAX_LICENSE_READ_BYTES = 4096
_MAX_HEADER_CHARS = 120
_READ_ERRORS = (OSError, UnicodeDecodeError, ValueError)
_JSON_ERRORS = _READ_ERRORS + (json.JSONDecodeError,)


def _is_vendored_path(rel_path: str) -> bool:
    parts = set(Path(rel_path).parts)
    return bool(parts & VENDORED_DIRS)


def _extract_bounded_license_meta(filepath: Path) -> Dict[str, Optional[str]]:
    """Extract bounded SPDX identifier and first header line without dumping raw prose."""
    try:
        with open(filepath, "rb") as f:
            raw = f.read(_MAX_LICENSE_READ_BYTES)
    except OSError:
        return {"spdx_identifier": None, "header": None}

    text = raw.decode("utf-8", errors="replace")
    spdx_id: Optional[str] = None
    spdx_m = _SPDX_ID_PATTERN.search(text)
    if spdx_m:
        candidate = re.sub(r"(\*/|-->|#)+$", "", spdx_m.group(1)).strip()
        candidate = re.sub(r"\s+", " ", candidate)[:_MAX_HEADER_CHARS]
        if candidate:
            spdx_id = candidate

    header: Optional[str] = None
    for line in text.splitlines():
        cleaned = re.sub(r"\s+", " ", line).strip()
        if cleaned:
            header = cleaned[:_MAX_HEADER_CHARS]
            break

    return {"spdx_identifier": spdx_id, "header": header}


def parse_go_vendor_modules(filepath: Path, errors: Optional[List[Dict[str, str]]] = None) -> List[Dict[str, Any]]:
    """Extract vendored Go modules and versions from vendor/modules.txt."""
    components: List[Dict[str, Any]] = []
    try:
        lines = filepath.read_text(encoding="utf-8", errors="replace").splitlines()
    except _READ_ERRORS as e:
        _record_error(errors, filepath, e)
        return []

    for raw in lines:
        line = raw.strip()
        if not line.startswith("# ") or line.startswith("## "):
            continue
        parts = line[2:].strip().split()
        if not parts:
            continue
        name = parts[0]
        if len(parts) >= 2 and parts[1] != "=>":
            version = parts[1]
        elif len(parts) >= 3 and parts[1] == "=>":
            version = parts[2]
        else:
            version = "unknown"
        components.append({
            "name": name,
            "version": version,
            "scope": "runtime",
            "ecosystem": "go",
            "license": "Unknown",
            "confidence": "Unknown",
            "evidence": str(filepath),
        })
    return components


def is_ignored_dir(dirname: str) -> bool:
    """Determine if a directory should be skipped during source tree walk."""
    if dirname in IGNORED_DIRS:
        return True
    if dirname.startswith(".venv") or dirname.startswith("venv"):
        return True
    return False


def _record_error(errors: Optional[List[Dict[str, str]]], filepath: Path, exc: Exception) -> None:
    msg = str(exc)
    if errors is not None:
        errors.append({"path": str(filepath), "error": msg})
    print(f"[WARN] Failed to parse {filepath}: {msg}", file=sys.stderr)


def _extract_req_name(req_spec: str) -> Optional[str]:
    cleaned = req_spec.strip().strip("\"'")
    if not cleaned or cleaned.startswith("#"):
        return None
    m = re.match(r"^([A-Za-z0-9][A-Za-z0-9._\-]*)", cleaned)
    return m.group(1) if m else None


def parse_package_json(filepath: Path, errors: Optional[List[Dict[str, str]]] = None) -> Dict[str, Any]:
    """Extract top-level package metadata and declared dependency ranges."""
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
    except _JSON_ERRORS as e:
        _record_error(errors, filepath, e)
        return {"project_name": None, "project_license": "Unknown", "components": [], "error": str(e)}

    if not isinstance(data, dict):
        err = ValueError("package.json root must be a JSON object")
        _record_error(errors, filepath, err)
        return {"project_name": None, "project_license": "Unknown", "components": [], "error": str(err)}

    license_val = data.get("license")
    if isinstance(license_val, dict):
        license_str = license_val.get("type", "Unknown")
    elif isinstance(license_val, str):
        license_str = license_val
    else:
        license_str = "Unknown"

    components: List[Dict[str, Any]] = []
    for field, scope in (("dependencies", "runtime"), ("devDependencies", "dev")):
        deps = data.get(field, {})
        if isinstance(deps, dict):
            for name, ver in deps.items():
                components.append({
                    "name": name,
                    "version_spec": str(ver),
                    "scope": scope,
                    "ecosystem": "npm",
                    "license": "Unverified",
                    "confidence": "Unverified",
                    "evidence": str(filepath),
                })

    return {
        "project_name": data.get("name"),
        "project_license": license_str,
        "components": components,
    }


def parse_package_lock(filepath: Path, errors: Optional[List[Dict[str, str]]] = None) -> List[Dict[str, Any]]:
    """Extract locked dependencies and licenses from package-lock.json v1/v2/v3."""
    components: List[Dict[str, Any]] = []
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
    except _JSON_ERRORS as e:
        _record_error(errors, filepath, e)
        return []

    packages = data.get("packages") if isinstance(data, dict) else None
    if isinstance(packages, dict):
        for path_key, meta in packages.items():
            if not path_key or not isinstance(meta, dict):
                continue
            name = meta.get("name")
            if not name:
                parts = path_key.replace("\\", "/").split("node_modules/")
                if len(parts) > 1:
                    name = parts[-1]
                else:
                    continue

            version = meta.get("version", "unknown")
            scope = "dev" if meta.get("dev", False) else "runtime"
            lic = meta.get("license")
            if isinstance(lic, str) and lic.strip():
                license_val = lic.strip()
                confidence = "Declared"
            else:
                license_val = "Unknown"
                confidence = "Unknown"

            components.append({
                "name": name,
                "version": version,
                "scope": scope,
                "ecosystem": "npm",
                "license": license_val,
                "confidence": confidence,
                "evidence": f"{filepath} ({path_key})",
            })
        return components

    dependencies = data.get("dependencies") if isinstance(data, dict) else None
    if isinstance(dependencies, dict):
        for name, meta in dependencies.items():
            if not isinstance(meta, dict):
                continue
            components.append({
                "name": name,
                "version": meta.get("version", "unknown"),
                "scope": "dev" if meta.get("dev", False) else "runtime",
                "ecosystem": "npm",
                "license": "Unknown",
                "confidence": "Unknown",
                "evidence": str(filepath),
            })
    return components


def _parse_pyproject_with_tomllib(data: Dict[str, Any], filepath: Path) -> Dict[str, Any]:
    project = data.get("project") if isinstance(data.get("project"), dict) else {}
    poetry = (data.get("tool") or {}).get("poetry") if isinstance(data.get("tool"), dict) else {}
    if not isinstance(poetry, dict):
        poetry = {}

    project_name = project.get("name") or poetry.get("name")
    project_license = "Unknown"
    if isinstance(project.get("license-expression"), str):
        project_license = project["license-expression"]
    elif isinstance(project.get("license"), str):
        project_license = project["license"]
    elif isinstance(project.get("license"), dict):
        lic_dict = project["license"]
        if isinstance(lic_dict.get("text"), str):
            project_license = lic_dict["text"]
        elif isinstance(lic_dict.get("file"), str):
            project_license = f"FileRef:{lic_dict['file']}"
    elif isinstance(poetry.get("license"), str):
        project_license = poetry["license"]

    classifiers: List[str] = []
    for cl in project.get("classifiers", []) if isinstance(project.get("classifiers"), list) else []:
        if isinstance(cl, str) and "license ::" in cl.lower():
            parts = [p.strip() for p in cl.split("::")]
            classifiers.append(parts[-1])

    components: List[Dict[str, Any]] = []
    pep_deps = project.get("dependencies")
    if isinstance(pep_deps, list):
        for item in pep_deps:
            if not isinstance(item, str):
                continue
            pkg_name = _extract_req_name(item)
            if pkg_name:
                components.append({
                    "name": pkg_name,
                    "version_spec": item.strip(),
                    "scope": "runtime",
                    "ecosystem": "python",
                    "license": "Unverified",
                    "confidence": "Unverified",
                    "evidence": str(filepath),
                })

    opt_deps = project.get("optional-dependencies")
    if isinstance(opt_deps, dict):
        for group, items in opt_deps.items():
            if not isinstance(items, list):
                continue
            scope = "dev" if group.lower() in ("dev", "test", "tests", "lint", "docs") else "runtime"
            for item in items:
                if not isinstance(item, str):
                    continue
                pkg_name = _extract_req_name(item)
                if pkg_name:
                    components.append({
                        "name": pkg_name,
                        "version_spec": item.strip(),
                        "scope": scope,
                        "ecosystem": "python",
                        "license": "Unverified",
                        "confidence": "Unverified",
                        "evidence": str(filepath),
                    })

    poetry_deps = poetry.get("dependencies")
    if isinstance(poetry_deps, dict):
        for pkg_name, spec in poetry_deps.items():
            if pkg_name.lower() == "python":
                continue
            components.append({
                "name": pkg_name,
                "version_spec": str(spec),
                "scope": "runtime",
                "ecosystem": "python",
                "license": "Unverified",
                "confidence": "Unverified",
                "evidence": str(filepath),
            })

    return {
        "project_name": project_name,
        "project_license": project_license,
        "classifiers": classifiers,
        "components": components,
    }


def _parse_pyproject_fallback(content: str, filepath: Path) -> Dict[str, Any]:
    """PEP 621 & Poetry fallback parser for Python 3.8–3.10 without tomllib."""
    components: List[Dict[str, Any]] = []
    project_license = "Unknown"
    project_name = None

    name_m = re.search(r'^\s*name\s*=\s*["\']([^"\']+)["\']', content, re.MULTILINE)
    if name_m:
        project_name = name_m.group(1)

    exp_m = re.search(r'^\s*license-expression\s*=\s*["\']([^"\']+)["\']', content, re.MULTILINE)
    if exp_m:
        project_license = exp_m.group(1)
    else:
        lic_str_m = re.search(r'^\s*license\s*=\s*["\']([^"\']+)["\']', content, re.MULTILINE)
        if lic_str_m:
            project_license = lic_str_m.group(1)
        else:
            lic_dict_m = re.search(r'^\s*license\s*=\s*\{[^}]*text\s*=\s*["\']([^"\']+)["\']', content, re.MULTILINE)
            if lic_dict_m:
                project_license = lic_dict_m.group(1)
            else:
                lic_file_m = re.search(r'^\s*license\s*=\s*\{[^}]*file\s*=\s*["\']([^"\']+)["\']', content, re.MULTILINE)
                if lic_file_m:
                    project_license = f"FileRef:{lic_file_m.group(1)}"

    classifiers = re.findall(r'["\']Classifier\s*::\s*License\s*::[^"\']*::\s*([^"\']+)["\']', content, re.IGNORECASE)
    if not classifiers:
        classifiers = re.findall(r'["\']License\s*::\s*([^"\']+)["\']', content, re.IGNORECASE)

    # PEP 621: [project] dependencies = [...]
    proj_sec = re.search(r'^\[project\]\s*$(.*?)(?=^\[|\Z)', content, re.MULTILINE | re.DOTALL)
    if proj_sec:
        arr_m = re.search(r'^\s*dependencies\s*=\s*\[(.*?)\]', proj_sec.group(1), re.MULTILINE | re.DOTALL)
        if arr_m:
            for item in re.findall(r'["\']([^"\']+)["\']', arr_m.group(1)):
                pkg_name = _extract_req_name(item)
                if pkg_name:
                    components.append({
                        "name": pkg_name,
                        "version_spec": item.strip(),
                        "scope": "runtime",
                        "ecosystem": "python",
                        "license": "Unverified",
                        "confidence": "Unverified",
                        "evidence": str(filepath),
                    })

    # Poetry: [tool.poetry.dependencies]
    poetry_sec = re.search(r'^\[tool\.poetry\.dependencies\]\s*$(.*?)(?=^\[|\Z)', content, re.MULTILINE | re.DOTALL)
    if poetry_sec:
        for line in poetry_sec.group(1).splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            pkg_m = re.match(r'^([a-zA-Z0-9_\-.]+)\s*=\s*(.+)$', line)
            if pkg_m and pkg_m.group(1).lower() != "python":
                components.append({
                    "name": pkg_m.group(1),
                    "version_spec": pkg_m.group(2).strip(),
                    "scope": "runtime",
                    "ecosystem": "python",
                    "license": "Unverified",
                    "confidence": "Unverified",
                    "evidence": str(filepath),
                })

    return {
        "project_name": project_name,
        "project_license": project_license,
        "classifiers": classifiers,
        "components": components,
    }


def parse_pyproject_toml(filepath: Path, errors: Optional[List[Dict[str, str]]] = None) -> Dict[str, Any]:
    """Extract PEP 639 license expressions, Trove classifiers, and dependencies from pyproject.toml."""
    if tomllib is not None:
        try:
            with open(filepath, "rb") as f:
                data = tomllib.load(f)
            return _parse_pyproject_with_tomllib(data, filepath)
        except (OSError, tomllib.TOMLDecodeError) as e:
            _record_error(errors, filepath, e)
            return {"project_name": None, "project_license": "Unknown", "classifiers": [], "components": [], "error": str(e)}

    try:
        content = filepath.read_text(encoding="utf-8")
    except _READ_ERRORS as e:
        _record_error(errors, filepath, e)
        return {"project_name": None, "project_license": "Unknown", "classifiers": [], "components": [], "error": str(e)}
    return _parse_pyproject_fallback(content, filepath)


def parse_requirements_txt(filepath: Path, errors: Optional[List[Dict[str, str]]] = None) -> List[Dict[str, Any]]:
    """Extract dependencies from requirements*.txt files."""
    components: List[Dict[str, Any]] = []
    try:
        lines = filepath.read_text(encoding="utf-8").splitlines()
    except _READ_ERRORS as e:
        _record_error(errors, filepath, e)
        return []
    is_dev = any(tok in filepath.name.lower() for tok in ("dev", "test", "lint"))
    scope = "dev" if is_dev else "runtime"
    for raw in lines:
        line = raw.split("#", 1)[0].strip()
        if not line or line.startswith("-"):
            continue
        pkg_name = _extract_req_name(line)
        if pkg_name:
            components.append({
                "name": pkg_name,
                "version_spec": line,
                "scope": scope,
                "ecosystem": "python",
                "license": "Unverified",
                "confidence": "Unverified",
                "evidence": str(filepath),
            })
    return components


def parse_go_mod(filepath: Path, errors: Optional[List[Dict[str, str]]] = None) -> List[Dict[str, Any]]:
    """Extract required modules from go.mod."""
    components: List[Dict[str, Any]] = []
    try:
        lines = filepath.read_text(encoding="utf-8").splitlines()
    except _READ_ERRORS as e:
        _record_error(errors, filepath, e)
        return []
    in_require = False
    for raw in lines:
        line = raw.split("//", 1)[0].strip()
        if not line:
            continue
        if line.startswith("require ("):
            in_require = True
            continue
        if in_require and line == ")":
            in_require = False
            continue
        entry = line
        if line.startswith("require ") and not in_require:
            entry = line[len("require "):].strip()
        elif not in_require:
            continue
        parts = entry.split()
        if len(parts) >= 2:
            components.append({
                "name": parts[0],
                "version": parts[1],
                "scope": "runtime",
                "ecosystem": "go",
                "license": "Unknown",
                "confidence": "Unknown",
                "evidence": str(filepath),
            })
    return components


def parse_poetry_lock(filepath: Path, errors: Optional[List[Dict[str, str]]] = None) -> List[Dict[str, Any]]:
    """Extract locked package names and versions from poetry.lock."""
    components: List[Dict[str, Any]] = []
    try:
        content = filepath.read_text(encoding="utf-8")
    except _READ_ERRORS as e:
        _record_error(errors, filepath, e)
        return []

    package_blocks = re.split(r'\[\[package\]\]', content)
    for block in package_blocks[1:]:
        name_m = re.search(r'^\s*name\s*=\s*["\']([^"\']+)["\']', block, re.MULTILINE)
        ver_m = re.search(r'^\s*version\s*=\s*["\']([^"\']+)["\']', block, re.MULTILINE)
        cat_m = re.search(r'^\s*category\s*=\s*["\']([^"\']+)["\']', block, re.MULTILINE)
        if name_m and ver_m:
            scope = "dev" if cat_m and cat_m.group(1) == "dev" else "runtime"
            components.append({
                "name": name_m.group(1),
                "version": ver_m.group(1),
                "scope": scope,
                "ecosystem": "python",
                "license": "Unknown",
                "confidence": "Unknown",
                "evidence": str(filepath),
            })
    return components


def parse_composer_lock(filepath: Path, errors: Optional[List[Dict[str, str]]] = None) -> List[Dict[str, Any]]:
    """Extract locked PHP packages and declared licenses from composer.lock."""
    components: List[Dict[str, Any]] = []
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
    except _JSON_ERRORS as e:
        _record_error(errors, filepath, e)
        return []

    def process_pkg_list(pkg_list: Any, scope_name: str) -> None:
        if not isinstance(pkg_list, list):
            return
        for pkg in pkg_list:
            if not isinstance(pkg, dict):
                continue
            licenses = pkg.get("license", [])
            if isinstance(licenses, list) and licenses:
                lic_str = " OR ".join(str(x) for x in licenses)
                conf = "Declared"
            elif isinstance(licenses, str) and licenses.strip():
                lic_str = licenses.strip()
                conf = "Declared"
            else:
                lic_str = "Unknown"
                conf = "Unknown"

            components.append({
                "name": pkg.get("name", "unknown"),
                "version": pkg.get("version", "unknown"),
                "scope": scope_name,
                "ecosystem": "composer",
                "license": lic_str,
                "confidence": conf,
                "evidence": str(filepath),
            })

    if isinstance(data, dict):
        process_pkg_list(data.get("packages", []), "runtime")
        process_pkg_list(data.get("packages-dev", []), "dev")
    return components


def parse_cargo_lock(filepath: Path, errors: Optional[List[Dict[str, str]]] = None) -> List[Dict[str, Any]]:
    """Extract locked Rust crates from Cargo.lock."""
    components: List[Dict[str, Any]] = []
    try:
        content = filepath.read_text(encoding="utf-8")
    except _READ_ERRORS as e:
        _record_error(errors, filepath, e)
        return []

    package_blocks = re.split(r'\[\[package\]\]', content)
    for block in package_blocks[1:]:
        name_m = re.search(r'^\s*name\s*=\s*["\']([^"\']+)["\']', block, re.MULTILINE)
        ver_m = re.search(r'^\s*version\s*=\s*["\']([^"\']+)["\']', block, re.MULTILINE)
        if name_m and ver_m:
            components.append({
                "name": name_m.group(1),
                "version": ver_m.group(1),
                "scope": "runtime",
                "ecosystem": "cargo",
                "license": "Unknown",
                "confidence": "Unknown",
                "evidence": str(filepath),
            })
    return components


def scan_workspace(root_path: Path, include_dev: bool = True) -> Dict[str, Any]:
    """Scan workspace directory for manifests, lockfiles, errors, and non-package assets."""
    manifests_found: List[str] = []
    components: List[Dict[str, Any]] = []
    assets: List[Dict[str, str]] = []
    license_files: List[Dict[str, Any]] = []
    skipped_dirs: set[str] = set()
    errors: List[Dict[str, str]] = []

    for dirpath, dirnames, filenames in os.walk(root_path):
        curr_dir = Path(dirpath)
        kept_dirs: List[str] = []
        for d in dirnames:
            if is_ignored_dir(d):
                skipped_dirs.add(str((curr_dir / d).relative_to(root_path)))
            else:
                kept_dirs.append(d)
        dirnames[:] = sorted(kept_dirs)

        for fname in filenames:
            fpath = curr_dir / fname
            rel_path = str(fpath.relative_to(root_path))
            ext = fpath.suffix.lower()

            if LICENSE_FILE_PATTERN.match(fname):
                entry: Dict[str, Any] = {"path": rel_path, "filename": fname}
                if _is_vendored_path(rel_path) and _VENDORED_LICENSE_PATTERN.match(fname):
                    meta = _extract_bounded_license_meta(fpath)
                    entry["vendored"] = True
                    entry["spdx_identifier"] = meta["spdx_identifier"]
                    entry["header"] = meta["header"]
                license_files.append(entry)

            if ext in FONT_EXTENSIONS:
                assets.append({
                    "type": "font",
                    "path": rel_path,
                    "format": ext.lstrip("."),
                    "license": "Unknown",
                    "confidence": "Unknown",
                })
            elif ext in ICON_EXTENSIONS:
                assets.append({
                    "type": "icon",
                    "path": rel_path,
                    "format": ext.lstrip("."),
                    "license": "Unknown",
                    "confidence": "Unknown",
                })

            if fname == "package-lock.json":
                manifests_found.append(rel_path)
                components.extend(parse_package_lock(fpath, errors))
            elif fname == "package.json":
                manifests_found.append(rel_path)
                res = parse_package_json(fpath, errors)
                if not (fpath.parent / "package-lock.json").exists():
                    components.extend(res.get("components", []))
            elif fname == "composer.lock":
                manifests_found.append(rel_path)
                components.extend(parse_composer_lock(fpath, errors))
            elif fname == "pyproject.toml":
                manifests_found.append(rel_path)
                res = parse_pyproject_toml(fpath, errors)
                if not (fpath.parent / "poetry.lock").exists():
                    components.extend(res.get("components", []))
            elif fname == "poetry.lock":
                manifests_found.append(rel_path)
                components.extend(parse_poetry_lock(fpath, errors))
            elif fname == "Cargo.lock":
                manifests_found.append(rel_path)
                components.extend(parse_cargo_lock(fpath, errors))
            elif fname == "go.mod":
                manifests_found.append(rel_path)
                components.extend(parse_go_mod(fpath, errors))
            elif fname == "modules.txt" and fpath.parent.name == "vendor":
                manifests_found.append(rel_path)
                components.extend(parse_go_vendor_modules(fpath, errors))
            elif re.match(r"^requirements.*\.txt$", fname, re.IGNORECASE):
                manifests_found.append(rel_path)
                components.extend(parse_requirements_txt(fpath, errors))

    if not include_dev:
        components = [c for c in components if c.get("scope") != "dev"]

    seen: set[Tuple[Any, Any, Any]] = set()
    deduped_components: List[Dict[str, Any]] = []
    for c in components:
        key = (c.get("name"), c.get("version", c.get("version_spec")), c.get("ecosystem"))
        if key not in seen:
            seen.add(key)
            deduped_components.append(c)

    return {
        "root": str(root_path.resolve()),
        "manifests_detected": manifests_found,
        "license_files": license_files,
        "skipped_directories": sorted(skipped_dirs),
        "component_count": len(deduped_components),
        "components": deduped_components,
        "assets_count": len(assets),
        "assets": assets,
        "errors": errors,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Scan workspace for package manifests, lockfiles, licenses, and digital assets."
    )
    parser.add_argument(
        "path",
        nargs="?",
        default=".",
        help="Root path to scan (defaults to current directory).",
    )
    parser.add_argument(
        "--format",
        choices=["json", "summary"],
        default="json",
        help="Output format: structured json (default) or human-readable summary.",
    )
    parser.add_argument(
        "--include-dev",
        action="store_true",
        default=True,
        help="Include development/build-time dependencies (default: True).",
    )
    parser.add_argument(
        "--no-dev",
        dest="include_dev",
        action="store_false",
        help="Exclude development dependencies.",
    )

    args = parser.parse_args()
    target_path = Path(args.path)

    if not target_path.exists():
        print(f"Error: Target path does not exist: {target_path}", file=sys.stderr)
        sys.exit(2)

    results = scan_workspace(target_path, include_dev=args.include_dev)

    if args.format == "json":
        print(json.dumps(results, indent=2))
    else:
        print(f"License Scan Results for: {results['root']}")
        print(f"- Manifests detected ({len(results['manifests_detected'])}): {', '.join(results['manifests_detected']) or 'None'}")
        print(f"- License files found ({len(results['license_files'])}): {', '.join(f['path'] for f in results['license_files']) or 'None'}")
        print(f"- Skipped directories ({len(results['skipped_directories'])}): {', '.join(results['skipped_directories']) or 'None'}")
        print(f"- Components discovered: {results['component_count']}")
        print(f"- Digital assets (fonts, icons): {results['assets_count']}")
        if results["errors"]:
            print(f"- Parse errors: {len(results['errors'])}")


if __name__ == "__main__":
    main()
