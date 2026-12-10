#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Manage agent skills, subagents, and config files.

update  - fetch skills declared in skills.toml into ./skills, record commits in skills.lock.json
install - install skills, subagents, rules, and config files into locations Claude Code,
          Codex, Continue, and OpenCode read
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import uuid
from collections.abc import Callable
from pathlib import Path

import tomllib

ROOT = Path(__file__).resolve().parent
SKILLS_DIR = ROOT / "skills"
MANIFEST = ROOT / "skills.toml"
LOCK = ROOT / "skills.lock.json"
LOCAL_SKILLS = ROOT / "skills.local.toml"
CONTINUE_SKILLS_DIR = ROOT / ".generated" / "continue-skills"
CODEX_AGENT_STATE_FILENAME = ".dotfiles-agent-state.json"
MEMORY_DIR_ENV = "AGENT_MEMORY_DIR"
TEMP_DIR_ENV = "AGENT_TEMP_DIR"
CLAUDE_AUTO_COMPACT_WINDOW = 400_000

NAME_RE = re.compile(r"^[A-Za-z0-9._-]+$")
DEFAULT_REF = "main"


def codex_home() -> Path:
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")


def continue_home() -> Path:
    return Path(os.environ.get("CONTINUE_GLOBAL_DIR") or Path.home() / ".continue")


def opencode_home() -> Path:
    return Path.home() / ".config" / "opencode"


def skill_dests() -> list[Path]:
    return [Path.home() / ".claude" / "skills", codex_home() / "skills"]


def skill_tree_dests() -> list[Path]:
    """Destinations that take the whole skills directory as a single symlink.

    Continue walks its skills directory itself and treats a symlinked
    subdirectory as a plain file, so linking each skill separately would hide
    every SKILL.md from it. Linking the directory works because the walk starts
    by listing that path, which resolves the link.
    """
    return [continue_home() / "skills"]


def linked_agent_roots() -> list[tuple[Path, Path, str]]:
    return [
        (
            ROOT / "config" / "claude" / "agents",
            Path.home() / ".claude" / "agents",
            ".md",
        ),
        (
            ROOT / "config" / "opencode" / "agents",
            opencode_home() / "agents",
            ".md",
        ),
    ]


def codex_agent_root() -> tuple[Path, Path, str]:
    return (
        ROOT / "config" / "codex" / "agents",
        codex_home() / "agents",
        ".toml",
    )


def codex_agent_state_path() -> Path:
    return codex_home() / CODEX_AGENT_STATE_FILENAME


def rule_roots() -> list[tuple[Path, Path, str]]:
    """Continue has no global agent file; its global instructions are rules."""
    return [
        (
            ROOT / "config" / "continue" / "rules",
            continue_home() / "rules",
            ".md",
        ),
    ]


def config_links() -> list[tuple[Path, Path]]:
    return [
        (
            ROOT / "config" / "claude" / "CLAUDE.md",
            Path.home() / ".claude" / "CLAUDE.md",
        ),
        (ROOT / "config" / "codex" / "AGENTS.md", codex_home() / "AGENTS.md"),
        (
            ROOT / "config" / "opencode" / "AGENTS.md",
            opencode_home() / "AGENTS.md",
        ),
    ]


def git(*args: str) -> str:
    result = subprocess.run(["git", *args], capture_output=True, text=True, check=True)
    return result.stdout


def skill_path(name: str) -> Path:
    """Resolve a skill directory, rejecting names that could escape SKILLS_DIR."""
    if not NAME_RE.match(name) or name in {".", ".."}:
        raise ValueError(f"invalid skill name: {name!r}")
    path = (SKILLS_DIR / name).resolve()
    if path.parent != SKILLS_DIR.resolve():
        raise ValueError(f"skill name escapes {SKILLS_DIR}: {name!r}")
    return path


# --- update ---------------------------------------------------------------


def read_manifest() -> dict[str, dict]:
    with MANIFEST.open("rb") as f:
        return tomllib.load(f).get("skills", {})


def read_lock() -> dict[str, dict]:
    if not LOCK.exists():
        return {}
    return json.loads(LOCK.read_text())


def write_lock(lock: dict[str, dict]) -> None:
    LOCK.write_text(json.dumps(lock, indent=2, sort_keys=True) + "\n")


def remote_commit(url: str, ref: str) -> str:
    out = git("ls-remote", url, ref).strip()
    if not out:
        raise RuntimeError(f"ref {ref!r} not found at {url}")
    return out.splitlines()[0].split("\t")[0]


def ignore_for(src: Path, exclude: list[str]) -> Callable:
    """Ignore .git plus any path matching a glob, relative to the skill root.

    Excluding a directory drops its whole subtree, since copytree never
    descends into a name the callback returned.
    """

    def ignore(dirpath: str, names: list[str]) -> set[str]:
        rel = Path(dirpath).relative_to(src)
        ignored = {".git"}
        for name in names:
            candidate = (rel / name).as_posix()
            if any(fnmatch.fnmatch(candidate, pattern) for pattern in exclude):
                ignored.add(name)
        return ignored

    return ignore


def fetch(
    url: str, ref: str, subpath: str | None, exclude: list[str], dest: Path
) -> str:
    with tempfile.TemporaryDirectory() as tmp:
        clone = Path(tmp) / "repo"
        git("clone", "--depth", "1", "--branch", ref, "--quiet", url, str(clone))
        commit = git("-C", str(clone), "rev-parse", "HEAD").strip()

        src = clone / subpath if subpath else clone
        if not src.is_dir():
            raise RuntimeError(f"path {subpath!r} is not a directory in {url}")

        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(src, dest, ignore=ignore_for(src, exclude))
    return commit


def cmd_update(_args: argparse.Namespace) -> int:
    manifest = read_manifest()
    lock = read_lock()
    errors: list[str] = []

    SKILLS_DIR.mkdir(parents=True, exist_ok=True)

    for name in sorted(set(lock) - set(manifest)):
        try:
            path = skill_path(name)
        except ValueError as e:
            errors.append(f"{name}: {e}")
            continue
        if path.is_dir():
            shutil.rmtree(path)
        del lock[name]
        print(f"removed  {name}")

    for name in sorted(manifest):
        spec = manifest[name]
        try:
            path = skill_path(name)
            url = spec["url"]
            subpath = spec.get("path")
            ref = spec.get("ref", DEFAULT_REF)
            exclude = spec.get("exclude", [])

            commit = remote_commit(url, ref)
            entry = {
                "url": url,
                "path": subpath,
                "ref": ref,
                "exclude": exclude,
                "commit": commit,
            }
            if lock.get(name) == entry and path.is_dir():
                print(f"current  {name}  {commit[:8]}")
                continue

            fetch(url, ref, subpath, exclude, path)
            lock[name] = entry
            print(f"updated  {name}  {commit[:8]}")
        except (KeyError, ValueError, RuntimeError, subprocess.CalledProcessError) as e:
            detail = (
                e.stderr.strip() if isinstance(e, subprocess.CalledProcessError) else e
            )
            errors.append(f"{name}: {detail}")

    write_lock(lock)

    if errors:
        print("\nfailed:", file=sys.stderr)
        for error in errors:
            print(f"  {error}", file=sys.stderr)
        return 1
    return 0


# --- install --------------------------------------------------------------


def read_skill_exclusions(sources: list[Path]) -> set[str]:
    """Read install-only exclusions before making any changes."""
    if not LOCAL_SKILLS.exists() and not LOCAL_SKILLS.is_symlink():
        return set()
    with LOCAL_SKILLS.open("rb") as f:
        config = tomllib.load(f)
    unknown = config.keys() - {"skills"}
    if unknown:
        raise ValueError(f"unknown settings in {LOCAL_SKILLS}: {', '.join(sorted(unknown))}")
    skills = config.get("skills", {})
    if not isinstance(skills, dict):
        raise ValueError(f"{LOCAL_SKILLS}: skills must be a TOML table")
    unknown = skills.keys() - {"exclude"}
    if unknown:
        raise ValueError(f"{LOCAL_SKILLS}: unknown skills settings: {', '.join(sorted(unknown))}")
    names = skills.get("exclude", [])
    if not isinstance(names, list) or not all(isinstance(name, str) for name in names):
        raise ValueError(f"{LOCAL_SKILLS}: skills.exclude must be a list of strings")
    available = {src.name for src in sources}
    for name in names:
        skill_path(name)
        if name not in available:
            raise ValueError(f"{LOCAL_SKILLS}: unknown skill: {name!r}")
    return set(names)


def unlink_excluded_skills(dest_root: Path, excluded: set[str]) -> None:
    """Remove only same-named links into this repository."""
    for name in sorted(excluded):
        dst = dest_root / name
        if dst.is_symlink() and dst.resolve() == (SKILLS_DIR / name).resolve():
            dst.unlink()
            print(f"excluded {dst}")


def skill_staging_dir() -> Path:
    """Select temporary storage independently of agent permission grants."""
    value = os.environ.get(TEMP_DIR_ENV)
    if not value:
        print(f"warning: {TEMP_DIR_ENV} is unset; using /tmp for skill staging", file=sys.stderr)
    directory = Path(value or "/tmp").expanduser()
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def check_generated_skill_path(path: Path) -> None:
    """Do not write or clean generated output through symlinked directories."""
    for parent in (*reversed(path.parents), path):
        if parent.is_symlink():
            raise ValueError(f"generated skills path must not use a symlink: {parent}")


def remove_skill_generation(path: Path) -> None:
    check_generated_skill_path(path)
    if path.exists():
        shutil.rmtree(path)


def generate_continue_skills(sources: list[Path]) -> Path:
    """Publish a complete, unused generation without touching the active one."""
    check_generated_skill_path(CONTINUE_SKILLS_DIR)
    with tempfile.TemporaryDirectory(prefix="continue-skills-", dir=skill_staging_dir()) as tmp:
        staging = Path(tmp) / "skills"
        staging.mkdir()
        for src in sources:
            # Continue needs real subdirectories; copytree follows source links.
            shutil.copytree(src, staging / src.name)
        check_generated_skill_path(CONTINUE_SKILLS_DIR)
        CONTINUE_SKILLS_DIR.mkdir(parents=True, exist_ok=True)
        generation = CONTINUE_SKILLS_DIR / uuid.uuid4().hex
        try:
            shutil.copytree(staging, generation)
            check_generated_skill_path(generation)
        except (OSError, ValueError):
            remove_skill_generation(generation)
            raise
    return generation


def managed_skill_generation(dest: Path) -> Path | None:
    if not dest.is_symlink():
        return None
    target = Path(os.readlink(dest))
    if not target.is_absolute():
        target = dest.parent / target
    # Keep the lexical path so a symlinked generation cannot masquerade as ours.
    target = Path(os.path.abspath(target))
    if target.parent != CONTINUE_SKILLS_DIR or not re.fullmatch(r"[0-9a-f]{32}", target.name):
        return None
    check_generated_skill_path(target)
    return target


def install_skill_tree(
    sources: list[Path], dest: Path, filtered: bool, force: bool
) -> bool:
    """Switch Continue's root link only after its new generation is complete."""
    previous = managed_skill_generation(dest)
    managed_link = dest.is_symlink() and (
        previous is not None or dest.resolve() == SKILLS_DIR.resolve()
    )
    if (dest.exists() or dest.is_symlink()) and not managed_link and not force:
        print(f"skipped  {dest}  (not managed; use --force to replace)", file=sys.stderr)
        return False

    generation = generate_continue_skills(sources) if filtered else None
    installed = False
    try:
        if generation is not None:
            check_generated_skill_path(generation)
        installed = link(generation or SKILLS_DIR.resolve(), dest, force)
        if installed and previous is not None:
            remove_skill_generation(previous)
        return installed
    finally:
        if generation is not None and not installed:
            remove_skill_generation(generation)


def link(src: Path, dst: Path, force: bool) -> bool:
    """Point dst at src. Returns False if an existing real file was left alone."""
    if dst.is_symlink():
        if Path(os.readlink(dst)) == src:
            return True
        dst.unlink()
    elif dst.exists():
        if not force:
            print(
                f"skipped  {dst}  (not a symlink; use --force to replace)",
                file=sys.stderr,
            )
            return False
        if dst.is_dir():
            shutil.rmtree(dst)
        else:
            dst.unlink()
        print(f"replaced {dst}")
    else:
        dst.parent.mkdir(parents=True, exist_ok=True)

    dst.symlink_to(src)
    return True


def prune(dest_root: Path, source_root: Path) -> None:
    """Drop symlinks into source_root whose same-named source no longer exists."""
    sources = source_root.resolve()
    for entry in sorted(dest_root.iterdir()):
        if not entry.is_symlink():
            continue
        target = Path(os.readlink(entry))
        if not target.is_absolute():
            target = dest_root / target
        target = target.resolve()
        if target.parent != sources:
            continue
        if not (sources / entry.name).exists():
            entry.unlink()
            print(f"pruned   {entry}")


def link_files(
    source_root: Path, dest_root: Path, suffix: str, force: bool
) -> tuple[bool, int]:
    """Symlink every `suffix` file in source_root into dest_root."""
    dest_root.mkdir(parents=True, exist_ok=True)
    prune(dest_root, source_root)
    sources = (
        sorted(p for p in source_root.iterdir() if p.is_file() and p.suffix == suffix)
        if source_root.is_dir()
        else []
    )
    ok = True
    for src in sources:
        ok &= link(src.resolve(), dest_root / src.name, force)
    return ok, len(sources)


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_codex_agent_state(path: Path) -> dict[str, str]:
    if not path.exists() and not path.is_symlink():
        return {}
    if path.is_symlink():
        raise ValueError(f"state file must not be a symlink: {path}")

    try:
        state = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError) as e:
        raise ValueError(f"cannot read state file {path}: {e}") from e

    version = state.get("version") if isinstance(state, dict) else None
    agents = state.get("codex_agents") if isinstance(state, dict) else None
    if version != 1 or not isinstance(agents, dict):
        raise ValueError(f"unsupported state file format: {path}")
    if not all(
        isinstance(name, str)
        and NAME_RE.match(name)
        and Path(name).suffix == ".toml"
        and isinstance(digest, str)
        and re.fullmatch(r"[0-9a-f]{64}", digest)
        for name, digest in agents.items()
    ):
        raise ValueError(f"invalid Codex agent state: {path}")
    return agents.copy()


def write_codex_agent_state(path: Path, agents: dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(
                {"version": 1, "codex_agents": agents},
                f,
                indent=2,
                sort_keys=True,
            )
            f.write("\n")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def copy_atomic(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{dst.name}.", dir=dst.parent)
    os.close(fd)
    tmp = Path(tmp_name)
    try:
        shutil.copy2(src, tmp)
        os.replace(tmp, dst)
    finally:
        tmp.unlink(missing_ok=True)


def write_text_atomic(path: Path, content: str) -> None:
    """Replace a regular config file while preserving its permissions."""
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError(f"config file must be a regular file: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o600
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
        tmp.chmod(mode)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def codex_config_without_memories(content: str) -> str:
    """Set only [features].memories, retaining other TOML text and comments."""
    config = tomllib.loads(content)
    features = config.get("features")
    if features is not None and not isinstance(features, dict):
        raise ValueError("Codex features must be a TOML table")
    value = features.get("memories") if features else None
    if value is False:
        return content
    if value is not None and value is not True:
        raise ValueError("Codex features.memories must be a boolean")

    lines = content.splitlines(keepends=True)
    section = next((i for i, line in enumerate(lines) if line.strip() == "[features]"), None)
    if section is None:
        if features is not None:
            raise ValueError("Codex features uses an unsupported TOML form")
        separator = "" if not content or content.endswith("\n") else "\n"
        return content + separator + "\n[features]\nmemories = false\n"

    end = next(
        (i for i in range(section + 1, len(lines)) if lines[i].lstrip().startswith("[")),
        len(lines),
    )
    key_pattern = re.compile(r"^(\s*memories\s*=\s*)(?:true|false)(\s*(?:#.*)?)$")
    for i in range(section + 1, end):
        body = lines[i].rstrip("\r\n")
        match = key_pattern.fullmatch(body)
        if match:
            newline = lines[i][len(body) :]
            lines[i] = f"{match[1]}false{match[2]}{newline}"
            return "".join(lines)
    if value is not None:
        raise ValueError("Codex features.memories uses an unsupported TOML form")
    if not lines[section].endswith("\n"):
        lines[section] += "\n"
    lines.insert(section + 1, "memories = false\n")
    return "".join(lines)


def disable_codex_memories(path: Path) -> None:
    content = path.read_text(encoding="utf-8") if path.exists() else ""
    updated = codex_config_without_memories(content)
    if updated != content:
        write_text_atomic(path, updated)
        print(f"updated  {path}  (Codex memories disabled)")


def disable_claude_auto_memory(path: Path) -> None:
    content = path.read_text(encoding="utf-8") if path.exists() else "{}\n"
    settings = json.loads(content)
    if not isinstance(settings, dict):
        raise ValueError(f"Claude settings must be a JSON object: {path}")
    if settings.get("autoMemoryEnabled") is False:
        return
    settings["autoMemoryEnabled"] = False
    updated = json.dumps(settings, ensure_ascii=False, indent=2) + "\n"
    write_text_atomic(path, updated)
    print(f"updated  {path}  (Claude auto memory disabled)")


def disable_claude_pr_attribution(path: Path) -> None:
    content = path.read_text(encoding="utf-8") if path.exists() else "{}\n"
    settings = json.loads(content)
    if not isinstance(settings, dict):
        raise ValueError(f"Claude settings must be a JSON object: {path}")
    attribution = settings.setdefault("attribution", {})
    if not isinstance(attribution, dict):
        raise ValueError(f"Claude settings attribution must be a JSON object: {path}")
    if attribution.get("pr") == "":
        return
    attribution["pr"] = ""
    updated = json.dumps(settings, ensure_ascii=False, indent=2) + "\n"
    write_text_atomic(path, updated)
    print(f"updated  {path}  (Claude PR attribution disabled)")


def set_claude_auto_compact_window(path: Path) -> None:
    content = path.read_text(encoding="utf-8") if path.exists() else "{}\n"
    settings = json.loads(content)
    if not isinstance(settings, dict):
        raise ValueError(f"Claude settings must be a JSON object: {path}")
    if settings.get("autoCompactWindow") == CLAUDE_AUTO_COMPACT_WINDOW:
        return
    settings["autoCompactWindow"] = CLAUDE_AUTO_COMPACT_WINDOW
    updated = json.dumps(settings, ensure_ascii=False, indent=2) + "\n"
    write_text_atomic(path, updated)
    print(
        f"updated  {path}  "
        f"(Claude auto-compact window set to {CLAUDE_AUTO_COMPACT_WINDOW})"
    )


def agent_memory_dir() -> Path | None:
    """Return the directory the memory skills operate on, or None with a warning."""
    value = os.environ.get(MEMORY_DIR_ENV)
    if not value:
        print(
            f"skipped  {MEMORY_DIR_ENV}  (unset; memory directory access not granted)",
            file=sys.stderr,
        )
        return None
    path = Path(value).expanduser()
    if not path.is_absolute() or not path.is_dir():
        print(
            f"skipped  {MEMORY_DIR_ENV}={value}  (not an existing absolute directory)",
            file=sys.stderr,
        )
        return None
    return path


def agent_temp_dir() -> Path | None:
    """Return the directory agents use for temporary files, or None with a warning."""
    value = os.environ.get(TEMP_DIR_ENV)
    if not value:
        print(
            f"skipped  {TEMP_DIR_ENV}  (unset; temporary directory access not granted)",
            file=sys.stderr,
        )
        return None
    path = Path(value).expanduser()
    if not path.is_absolute():
        print(
            f"skipped  {TEMP_DIR_ENV}={value}  (not an absolute directory)",
            file=sys.stderr,
        )
        return None
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        print(
            f"skipped  {TEMP_DIR_ENV}={value}  (cannot create directory: {e})",
            file=sys.stderr,
        )
        return None
    return path


def toml_key(key: str) -> str:
    return key if re.fullmatch(r"[A-Za-z0-9_-]+", key) else json.dumps(key)


def codex_config_with_writable_dir(content: str, profile: str, directory: Path) -> str:
    """Grant write access in [permissions.<profile>.filesystem], retaining other TOML text."""
    config = tomllib.loads(content)
    profiles = config.get("permissions")
    if not isinstance(profiles, dict) or not isinstance(profiles.get(profile), dict):
        raise ValueError(f"Codex permission profile {profile!r} is not defined")
    filesystem = profiles[profile].get("filesystem")
    if filesystem is not None and not isinstance(filesystem, dict):
        raise ValueError(f"Codex permissions.{profile}.filesystem must be a TOML table")
    key = str(directory)
    value = filesystem.get(key) if filesystem else None
    if value == "write":
        return content
    if value is not None:
        raise ValueError(f"Codex permissions.{profile}.filesystem already sets {key} = {value!r}")

    entry = f'{json.dumps(key)} = "write"\n'
    header = f"[permissions.{toml_key(profile)}.filesystem]"
    lines = content.splitlines(keepends=True)
    section = next((i for i, line in enumerate(lines) if line.strip() == header), None)
    if section is None:
        if filesystem is not None:
            raise ValueError(f"Codex permissions.{profile}.filesystem uses an unsupported TOML form")
        separator = "" if not content or content.endswith("\n") else "\n"
        updated = content + separator + f"\n{header}\n{entry}"
    else:
        end = next(
            (i for i in range(section + 1, len(lines)) if lines[i].lstrip().startswith("[")),
            len(lines),
        )
        last = max(
            (i for i in range(section, end) if lines[i].strip()),
            default=section,
        )
        if not lines[last].endswith("\n"):
            lines[last] += "\n"
        lines.insert(last + 1, entry)
        updated = "".join(lines)

    if tomllib.loads(updated)["permissions"][profile]["filesystem"].get(key) != "write":
        raise ValueError(f"Codex permissions.{profile}.filesystem could not be updated")
    return updated


def codex_config_with_writable_root(content: str, directory: Path) -> str:
    """Add to [sandbox_workspace_write].writable_roots, retaining other TOML text.

    Codex ignores permission profiles when sandbox_mode is set by config, --sandbox, or an
    app-server client such as Paseo, and uses these roots in workspace-write mode instead.
    """
    config = tomllib.loads(content)
    workspace_write = config.get("sandbox_workspace_write")
    if workspace_write is not None and not isinstance(workspace_write, dict):
        raise ValueError("Codex sandbox_workspace_write must be a TOML table")
    roots = workspace_write.get("writable_roots") if workspace_write else None
    if roots is not None and not (
        isinstance(roots, list) and all(isinstance(root, str) for root in roots)
    ):
        raise ValueError("Codex sandbox_workspace_write.writable_roots must be a list of strings")
    key = str(directory)
    if roots and key in roots:
        return content

    expected = [*(roots or []), key]
    entry = f"writable_roots = [{', '.join(json.dumps(root) for root in expected)}]"
    header = "[sandbox_workspace_write]"
    lines = content.splitlines(keepends=True)
    section = next((i for i, line in enumerate(lines) if line.strip() == header), None)
    if section is None:
        if workspace_write is not None:
            raise ValueError("Codex sandbox_workspace_write uses an unsupported TOML form")
        separator = "" if not content or content.endswith("\n") else "\n"
        updated = content + separator + f"\n{header}\n{entry}\n"
    else:
        end = next(
            (i for i in range(section + 1, len(lines)) if lines[i].lstrip().startswith("[")),
            len(lines),
        )
        if roots is None:
            last = max(
                (i for i in range(section, end) if lines[i].strip()),
                default=section,
            )
            if not lines[last].endswith("\n"):
                lines[last] += "\n"
            lines.insert(last + 1, f"{entry}\n")
        else:
            string = r"""(?:"(?:[^"\\]|\\.)*"|'[^']*')"""
            key_pattern = re.compile(
                rf"^\s*writable_roots\s*=\s*\[\s*(?:{string}\s*,\s*)*(?:{string}\s*,?\s*)?\]"
                r"(\s*(?:#.*)?)$"
            )
            for i in range(section + 1, end):
                body = lines[i].rstrip("\r\n")
                match = key_pattern.fullmatch(body)
                if match:
                    lines[i] = entry + match[1] + lines[i][len(body) :]
                    break
            else:
                raise ValueError(
                    "Codex sandbox_workspace_write.writable_roots uses an unsupported TOML form"
                )
        updated = "".join(lines)

    if tomllib.loads(updated)["sandbox_workspace_write"].get("writable_roots") != expected:
        raise ValueError("Codex sandbox_workspace_write.writable_roots could not be updated")
    return updated


def allow_codex_directory(path: Path, directory: Path) -> None:
    content = path.read_text(encoding="utf-8") if path.exists() else ""
    updated = codex_config_with_writable_root(content, directory)
    profile = tomllib.loads(content).get("default_permissions")
    if isinstance(profile, str) and not profile.startswith(":"):
        updated = codex_config_with_writable_dir(updated, profile, directory)
    else:
        print(
            f"skipped  {path}  (no custom default_permissions profile; "
            f"{directory} granted only for sandbox_mode)",
            file=sys.stderr,
        )
    if updated != content:
        write_text_atomic(path, updated)
        print(f"updated  {path}  (Codex write access to {directory})")


def allow_claude_directory(path: Path, directory: Path) -> None:
    content = path.read_text(encoding="utf-8") if path.exists() else "{}\n"
    settings = json.loads(content)
    if not isinstance(settings, dict):
        raise ValueError(f"Claude settings must be a JSON object: {path}")
    permissions = settings.setdefault("permissions", {})
    if not isinstance(permissions, dict):
        raise ValueError(f"Claude permissions must be a JSON object: {path}")
    directories = permissions.setdefault("additionalDirectories", [])
    if not isinstance(directories, list):
        raise ValueError(f"Claude permissions.additionalDirectories must be a list: {path}")
    if str(directory) in directories:
        return
    directories.append(str(directory))
    updated = json.dumps(settings, ensure_ascii=False, indent=2) + "\n"
    write_text_atomic(path, updated)
    print(f"updated  {path}  (Claude access to {directory})")


def remove_path(path: Path) -> None:
    if path.is_symlink() or not path.is_dir():
        path.unlink()
    else:
        shutil.rmtree(path)


def copy_managed_files(
    source_root: Path,
    dest_root: Path,
    suffix: str,
    state_path: Path,
    force: bool,
) -> tuple[bool, int]:
    """Copy files while protecting untracked and locally modified destinations."""
    managed = read_codex_agent_state(state_path)
    dest_root.mkdir(parents=True, exist_ok=True)
    prune(dest_root, source_root)

    original_state = managed.copy()
    sources = (
        {
            src.name: src
            for src in sorted(source_root.iterdir())
            if src.is_file() and src.suffix == suffix
        }
        if source_root.is_dir()
        else {}
    )
    ok = True

    for name in sorted(set(managed) - set(sources)):
        dst = dest_root / name
        if not dst.exists() and not dst.is_symlink():
            del managed[name]
            continue
        unchanged = (
            dst.is_file()
            and not dst.is_symlink()
            and file_sha256(dst) == managed[name]
        )
        if not unchanged and not force:
            print(
                f"skipped  {dst}  (managed copy was modified; use --force to remove)",
                file=sys.stderr,
            )
            ok = False
            continue
        remove_path(dst)
        del managed[name]
        print(f"pruned   {dst}")

    for name, src in sources.items():
        dst = dest_root / name
        source_hash = file_sha256(src)

        if dst.is_symlink():
            dst.unlink()
            copy_atomic(src, dst)
            managed[name] = source_hash
            print(f"copied   {dst}")
            continue

        if not dst.exists():
            copy_atomic(src, dst)
            managed[name] = source_hash
            print(f"copied   {dst}")
            continue

        installed_hash = managed.get(name)
        unchanged = (
            installed_hash is not None
            and dst.is_file()
            and file_sha256(dst) == installed_hash
        )
        if not unchanged and not force:
            reason = "managed copy was modified" if installed_hash else "not managed"
            print(
                f"skipped  {dst}  ({reason}; use --force to replace)",
                file=sys.stderr,
            )
            ok = False
            continue

        if unchanged and installed_hash == source_hash:
            continue
        if not unchanged:
            remove_path(dst)
            print(f"replaced {dst}")
        copy_atomic(src, dst)
        managed[name] = source_hash
        print(f"copied   {dst}")

    if managed != original_state or (managed and not state_path.exists()):
        write_codex_agent_state(state_path, managed)
    return ok, len(sources)


def cmd_install(args: argparse.Namespace) -> int:
    ok = True

    try:
        sources = (
            sorted(p for p in SKILLS_DIR.iterdir() if p.is_dir())
            if SKILLS_DIR.is_dir()
            else []
        )
        excluded = read_skill_exclusions(sources)
    except (OSError, ValueError) as e:
        print(f"failed: {e}", file=sys.stderr)
        return 1
    sources = [src for src in sources if src.name not in excluded]

    for dest_root in skill_dests():
        dest_root.mkdir(parents=True, exist_ok=True)
        prune(dest_root, SKILLS_DIR)
        unlink_excluded_skills(dest_root, excluded)
        for src in sources:
            ok &= link(src.resolve(), dest_root / src.name, args.force)

    for dest in skill_tree_dests():
        try:
            ok &= install_skill_tree(sources, dest, bool(excluded), args.force)
        except (OSError, ValueError) as e:
            print(f"failed: {dest}: {e}", file=sys.stderr)
            ok = False

    linked_agent_count = 0
    linked_agent_destinations: list[Path] = []
    for source_root, dest_root, suffix in linked_agent_roots():
        linked, found = link_files(source_root, dest_root, suffix, args.force)
        ok &= linked
        linked_agent_count += found
        linked_agent_destinations.append(dest_root)

    codex_source, codex_dest, codex_suffix = codex_agent_root()
    try:
        copied, codex_agent_count = copy_managed_files(
            codex_source,
            codex_dest,
            codex_suffix,
            codex_agent_state_path(),
            args.force,
        )
    except ValueError as e:
        print(f"failed: {e}", file=sys.stderr)
        copied = False
        codex_agent_count = 0
    ok &= copied

    rule_count = 0
    rule_destinations: list[Path] = []
    for source_root, dest_root, suffix in rule_roots():
        linked, found = link_files(source_root, dest_root, suffix, args.force)
        ok &= linked
        rule_count += found
        rule_destinations.append(dest_root)

    for src, dst in config_links():
        ok &= link(src, dst, args.force)

    for update, path in (
        (disable_codex_memories, codex_home() / "config.toml"),
        (disable_claude_auto_memory, Path.home() / ".claude" / "settings.json"),
        (disable_claude_pr_attribution, Path.home() / ".claude" / "settings.json"),
        (set_claude_auto_compact_window, Path.home() / ".claude" / "settings.json"),
    ):
        try:
            update(path)
        except (OSError, ValueError, tomllib.TOMLDecodeError, json.JSONDecodeError) as e:
            print(f"failed: {e}", file=sys.stderr)
            ok = False

    for directory in (agent_memory_dir(), agent_temp_dir()):
        if directory is None:
            continue
        for allow, path in (
            (allow_codex_directory, codex_home() / "config.toml"),
            (allow_claude_directory, Path.home() / ".claude" / "settings.json"),
        ):
            try:
                allow(path, directory)
            except (OSError, ValueError, tomllib.TOMLDecodeError, json.JSONDecodeError) as e:
                print(f"failed: {e}", file=sys.stderr)
                ok = False

    skill_destinations = [*skill_dests(), *skill_tree_dests()]
    print(
        f"\n{len(sources)} skills ({len(excluded)} excluded) -> "
        f"{', '.join(str(d) for d in skill_destinations)}"
    )
    print(
        f"{linked_agent_count} linked agents -> "
        f"{', '.join(str(d) for d in linked_agent_destinations)}"
    )
    print(f"{codex_agent_count} copied Codex agents -> {codex_dest}")
    print(f"{rule_count} rules -> {', '.join(str(d) for d in rule_destinations)}")
    return 0 if ok else 1


# --- cli ------------------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("update", help="fetch skills declared in skills.toml").set_defaults(
        func=cmd_update
    )

    install = sub.add_parser(
        "install", help="install skills, subagents, rules, and config files into place"
    )
    install.add_argument(
        "--force",
        action="store_true",
        help="replace conflicting or locally modified files",
    )
    install.set_defaults(func=cmd_install)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
