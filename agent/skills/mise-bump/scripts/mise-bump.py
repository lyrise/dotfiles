#!/usr/bin/env python3
"""Update the shared dotfiles mise configuration in an isolated HOME (Python 3.11+)."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
if sys.version_info < (3, 11):
    sys.exit("UNKNOWN Python 3.11+ is required")

import tomllib

REL = Path("home/linux/.config/mise")
PLATFORMS = {"linux-x64", "linux-arm64", "macos-arm64"}
RUNTIMES = {"node", "python", "go", "java", "sbt"}
LATEST = {"npm", "uv", "pipx:poetry"}
PINS = {
    "npm:@getpaseo/cli": "paseo",
    "npm:@openai/codex": "codex",
    "npm:@opencode/cli": "opencode",
    "npm:@playwright/cli": "playwright-cli",
}
COMMANDS = {**{name: name for name in RUNTIMES | {"npm", "uv"}}, "pipx:poetry": "poetry", **PINS}
FILES = {"aube": ("package.json", "aube-lock.yaml"), "uv": ("pyproject.toml", "uv.lock")}


class Error(Exception):
    pass


def require(condition, message):
    if not condition:
        raise Error(f"MISMATCH {message}")


def number(name, version):
    pattern = r"temurin-(\d+(?:\.\d+)*)(?:\+(\d+))?" if name == "java" else r"(\d+\.\d+\.\d+)"
    match = re.fullmatch(pattern, version)
    if not match:
        raise Error(f"UNKNOWN {name}: expected stable version, got {version!r}")
    return tuple(map(int, re.split(r"[.+]", version.removeprefix("temurin-"))))


def matches(name, version, spec):
    if name in RUNTIMES:
        return version == spec or version.startswith((spec + ".", spec + "+"))
    return name in LATEST or version == spec


def read_config(folder):
    config = tomllib.loads((folder / "config.toml").read_text())
    require(set(config["settings"]["lockfile_platforms"]) == PLATFORMS, "lockfile_platforms")
    tools = config["tools"]
    if unknown := tools.keys() - COMMANDS.keys():
        raise Error(f"UNMAPPED {sorted(unknown)}")
    require(tools.keys() == COMMANDS.keys(), f"missing tools: {COMMANDS.keys() - tools.keys()}")
    specs = {}
    for name, item in tools.items():
        spec = item["version"] if isinstance(item, dict) else item
        if name in PINS:
            number(name, spec)
        elif name in LATEST:
            require(spec == "latest", f"{name} spec: {spec}")
        else:
            pattern = r"temurin-\d+" if name == "java" else r"\d+(?:\.\d+)?"
            require(re.fullmatch(pattern, spec), f"{name} spec: {spec}")
        specs[name] = spec
    return specs


def check_graph(folder, name, entry):
    graph = "aube" if name in PINS else "uv"
    info = entry[graph]
    version = entry["version"]
    package = name.split(":")[1]
    slug = name.replace(":@", "-").replace(":", "-").replace("/", "-")
    path = Path(info["path"])
    require(path.parent == Path("locks") / slug and
            re.fullmatch(re.escape(version) + r"(?:~[0-9a-f]+)?", path.name), f"{name}: {path}")
    manifest, lock = FILES[graph]
    content = (folder / path / lock).read_bytes()
    require(content and info["digest"] == "sha256:" + hashlib.sha256(content).hexdigest(),
            f"{name}: digest of {path / lock}")
    data = (folder / path / manifest).read_text()
    if graph == "aube":
        require(json.loads(data)["dependencies"] == {package: version}, f"{name}: {manifest}")
    else:
        require(tomllib.loads(data)["project"]["dependencies"] == [f"{package}=={version}"],
                f"{name}: {manifest}")
    return {path / manifest, path / lock}


def inspect_lock(folder, specs):
    tools = tomllib.loads((folder / "mise.lock").read_text())["tools"]
    require(tools.keys() == specs.keys(), "config.toml and mise.lock tool sets differ")
    versions, files = {}, set()
    for name, spec in specs.items():
        require(len(tools[name]) == 1, f"{name}: expected one locked version")
        entry = tools[name][0]
        version = versions[name] = entry["version"]
        number(name, version)
        require(matches(name, version, spec) and entry["specifiers"] == [spec], f"{name}: {spec}")
        if name in PINS or name == "pipx:poetry":
            files.update(check_graph(folder, name, entry))
        else:
            for platform in PLATFORMS:
                source = entry.get(f"platforms.{platform}", {})
                require(source.get("url", "").startswith("https://") and
                        re.fullmatch("sha256:[0-9a-f]{64}", source.get("checksum", "")),
                        f"{name}: {platform} URL/checksum")
    return versions, files


def git(root, *args):
    return subprocess.check_output(["git", "-C", root, *args], text=True).strip()


def ensure_clean(root):
    status = git(root, "status", "--porcelain", "--untracked-files=all", "--ignored", "--", str(REL))
    if status:
        raise Error(f"FAILED existing changes in {root / REL}:\n{status}")


def validate_path(folder):
    require(folder.absolute() == folder.resolve(), f"symlink: {folder}")
    require((folder / "locks").is_dir(), f"missing {folder / 'locks'}")
    for path in folder.rglob("*"):
        require(not path.is_symlink() and (path.is_file() or path.is_dir()), f"unsafe path: {path}")


def environment(home):
    # A clean environment also excludes inherited MISE_*, XDG_*, npm and uv overrides.
    bindir = home / "bin"
    bindir.mkdir()
    mise = shutil.which("mise")
    if not mise:
        raise Error("UNKNOWN mise not found")
    (bindir / "mise").symlink_to(Path(mise).resolve())
    return dict(HOME=str(home), PATH=f"{bindir}:/usr/bin:/bin:/usr/sbin:/sbin",
                TMPDIR=str(home), MISE_CEILING_PATHS=str(home), MISE_SYSTEM_DIR=str(home / "system"),
                MISE_AUTO_INSTALL="false", LANG="en_US.UTF-8")


def runner(home):
    env = environment(home)

    def run(*args, status="FAILED", timeout=600):
        if args[0] in {"install", "lock"}:
            print("mise", *args, flush=True)
        result = subprocess.run(["mise", *args], cwd=home, env=env, text=True,
                                capture_output=True, timeout=timeout)
        if result.returncode or "dependency graph unavailable" in result.stderr:
            raise Error(f"{status} mise {' '.join(args)}\n{(result.stdout + result.stderr)[-1800:]}")
        return result.stdout.strip()

    return run


def candidates(run, specs, current):
    result = {}
    errors = []
    for name, spec in specs.items():
        try:
            request = spec if name in RUNTIMES else "latest"
            version = run("latest", f"{name}@{request}", status="UNKNOWN", timeout=120)
            require(number(name, version) >= number(name, current[name]), f"{name}: downgrade to {version}")
            note = ""
            if name in RUNTIMES:
                require(matches(name, version, spec), f"{name}: {version} outside {spec}")
                latest = run("latest", name + ("@temurin" if name == "java" else "@latest"),
                             status="UNKNOWN", timeout=120)
                if number(name, latest) > number(name, version) and not matches(name, latest, spec):
                    note = f"outside {spec}: {latest}"
            result[name] = version
            status = "ok" if version == current[name] else "UPDATE"
            print(f"{status:8} {name:23} {current[name]} -> {version} {note}".rstrip(), flush=True)
        except Error as error:
            errors.append(str(error))
    if errors:
        raise Error("\n".join(errors))
    return result


def rewrite(text, specs, target):
    before = tomllib.loads(text)
    for name in PINS:
        old = specs[name]
        if old == target[name]:
            continue
        pattern = (rf'(?m)^([ \t]*"{re.escape(name)}"[ \t]*=[ \t]*'
                   rf'(?:\{{[^\n}}]*?\bversion[ \t]*=[ \t]*)?"){re.escape(old)}"')
        text, count = re.subn(pattern, lambda m: m[1] + target[name] + '"', text)
        require(count == 1, f"cannot safely rewrite {name}")
        if isinstance(before["tools"][name], dict):
            before["tools"][name]["version"] = target[name]
        else:
            before["tools"][name] = target[name]
    require(tomllib.loads(text) == before, "unexpected config edit")
    return text


def verify(run, home):
    run("install", "--locked", "--yes", timeout=1800)
    require(not json.loads(run("ls", "--current", "--missing", "--json")), "missing installations")
    print(run("ls", "--current"), flush=True)
    for command in sorted(COMMANDS.values()):
        binary = Path(run("which", command))
        require(binary.is_relative_to(home / ".local/share/mise/installs"), f"host command: {binary}")
        flag = {"sbt": "--script-version", "go": "version", "java": "-version"}.get(command, "--version")
        print(f"checking {binary} {flag}", flush=True)
        run("exec", "--", str(binary), flag, timeout=300)
        print(f"ok {command} {flag}", flush=True)


def update(root, folder, run, specs, current, files, target):
    if current == target:
        print("ok no updates")
        return
    # uv must see the target Python when mise builds the Poetry graph.
    # Bootstrap from the current lock where possible, without touching host installs.
    run("install", "--locked", "--yes", "uv", "python", timeout=1800)
    if target["python"] != current["python"]:
        run("install", "--yes", "python@" + target["python"])
    for name, binary in [("uv", "uv"), ("python", "python3")]:
        tool = name if name == "uv" else "python@" + target["python"]
        path = Path(run("which", "--tool", tool, binary))
        (folder.parents[1] / "bin" / binary).symlink_to(path)
    config = folder / "config.toml"
    new_text = rewrite(config.read_text(), specs, target)
    config.write_text(new_text)
    run("lock", "--global", "--bump", "--yes", timeout=1800)
    validate_path(folder)
    require(config.read_text() == new_text, "mise changed config.toml")
    resolved, new_files = inspect_lock(folder, read_config(folder))
    require(resolved == target, f"resolution changed: {resolved}")
    run("lock", "--global", "--check", status="MISMATCH")
    destination = root / REL
    validate_path(destination)
    ensure_clean(root)
    publish(folder, destination, files, new_files)
    print(f"ok updated {destination}")


def publish(folder, destination, files, new_files):
    # Copy only validated files. Remove only the old, previously verified graph files.
    for path in [*sorted(new_files), Path("mise.lock"), Path("config.toml")]:
        dest = destination / path
        if not dest.exists() or dest.read_bytes() != (folder / path).read_bytes():
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(folder / path, dest)
    for path in sorted(files - new_files):
        (destination / path).unlink()
        parent = (destination / path).parent
        if not any(parent.iterdir()):
            parent.rmdir()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["check", "update", "verify"])
    parser.add_argument("--lock-only", action="store_true", help="offline check of config and lockfiles")
    parser.add_argument("--require-current", action="store_true", help="fail if any update remains")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="dotfiles worktree")
    args = parser.parse_args()
    if (args.lock_only or args.require_current) and args.action != "check":
        parser.error("--lock-only and --require-current are check options")
    if args.lock_only and args.require_current:
        parser.error("offline mode cannot check for updates")
    root = Path(git(args.root.resolve(), "rev-parse", "--show-toplevel")).resolve()
    source = root / REL
    print(f"DOTFILES_MISE_DIR={source}", flush=True)
    validate_path(source)
    updating = args.action == "update"
    if updating:
        ensure_clean(root)
    base = os.getenv("AGENT_TEMP_DIR")
    if not base:
        print("AGENT_TEMP_DIR unset, using /tmp", file=sys.stderr)
    temp = Path(base or "/tmp").resolve()
    require(not temp.is_relative_to(root), "temporary directory inside dotfiles")
    temp.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=temp, prefix="mise-bump.") as tmp:
        home = Path(tmp)
        folder = home / ".config/mise"
        shutil.copytree(source, folder)
        specs = read_config(folder)
        current, files = inspect_lock(folder, specs)
        run = runner(home)
        run("lock", "--global", "--check", status="MISMATCH")
        print("ok lock: " + ", ".join(sorted(PLATFORMS)) + " + aube/uv", flush=True)
        if args.action == "verify":
            verify(run, home)
        elif not args.lock_only:
            target = candidates(run, specs, current)
            if args.require_current and current != target:
                raise Error("FAILED updates remain")
            if updating:
                update(root, folder, run, specs, current, files, target)


if __name__ == "__main__":
    try:
        main()
    except Error as error:
        sys.exit(str(error))
    except (KeyError, TypeError, AttributeError, ValueError, FileNotFoundError) as error:
        sys.exit(f"MISMATCH {error}")
    except (OSError, subprocess.SubprocessError) as error:
        sys.exit(f"FAILED {error}")
