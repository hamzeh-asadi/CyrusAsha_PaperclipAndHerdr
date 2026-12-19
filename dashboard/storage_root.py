"""User-owned storage for Team Desk; no machine-specific default is committed."""
import argparse
import hashlib
from itertools import islice
import json
import os
import shutil
import stat
import subprocess
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DASHBOARD = REPO / "dashboard"
VAR = "CYRUSASHA_DESK_DATA_ROOT"
MARKER = ".team-desk-storage.json"
MANIFEST = ".team-desk-backup.json"
EXCLUDED = {"logs", "telemetry", "locks", "runtime-info.json", "postmaster.pid", "postmaster.opts",
            "secrets.dpapi", "secrets.bak.dpapi", ".secrets.bak", "cache", "__pycache__"}


def location(value):
    path = Path(os.path.expandvars(os.path.expanduser(os.fspath(value))))
    if not path.is_absolute() or path.drive.startswith("\\\\"):
        raise ValueError("Choose an absolute local folder.")
    path = path.resolve()
    if path == Path(path.anchor) or path == REPO or REPO in path.parents or path in REPO.parents:
        raise ValueError("Choose a separate data folder outside the source repository.")
    for parent in (path, *path.parents):
        if (parent / ".git").exists():
            raise ValueError("Do not store private data inside a Git worktree.")
    return path


def root_from_env():
    value = os.environ.get(VAR, "").strip()
    return location(value) if value else None


def dashboard_paths():
    root = root_from_env()
    return (root / "dashboard" / "state", root / "dashboard" / ".env") if root else (DASHBOARD / "state", DASHBOARD / ".env")


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def is_link(path):
    return path.is_symlink() or bool(getattr(path.lstat(), "st_file_attributes", 0) & 0x400)


def checked_tree(root, omit=()):
    """Yield directories (including empty ones) and regular files; never follow links."""
    for base, dirs, names in os.walk(root, followlinks=False, onerror=_raise_walk_error):
        here = Path(base)
        dirs[:] = sorted(n for n in dirs if n not in omit)
        names = sorted(n for n in names if n not in omit)
        for name in (*dirs, *names):
            if is_link(here / name):
                raise ValueError("A link inside application data requires manual handling.")
        yield here, True
        for name in names:
            p = here / name
            if not stat.S_ISREG(p.stat().st_mode):
                raise ValueError("Unexpected item in storage.")
            yield p, False


def files(root, omit=()):
    for path, directory in checked_tree(root, omit):
        if not directory:
            yield path


def copy_checked(source, target, omit=()):
    if not source.exists():
        return
    if not source.is_dir() or is_link(source):
        raise ValueError("Storage input must be a physical directory.")
    for file, directory in checked_tree(source, omit):
        out = target / file.relative_to(source)
        if directory:
            out.mkdir(parents=True, exist_ok=True)
            continue
        pre = digest(file)
        shutil.copy2(file, out)
        if pre != digest(out) or digest(file) != pre:
            raise ValueError("Data changed while copying. Close the apps and retry.")


def ensure_postgres_off(home, pg_ctl):
    instances = home / "instances"
    if not instances.exists():
        return
    for instance in instances.iterdir():
        if not instance.is_dir():
            continue
        if is_link(instance):
            raise ValueError("A linked Paperclip instance requires manual handling.")
        config = instance / "config.json"
        if not config.exists():
            raise ValueError("Paperclip instance has no configuration.")
        db = json.loads(config.read_text(encoding="utf-8-sig")).get("database", {})
        if db.get("mode") != "embedded-postgres":
            raise ValueError("External PostgreSQL requires its own administered backup.")
        data = Path(db.get("embeddedPostgresDataDir") or instance / "db")
        if not data.is_absolute():
            data = (instance / data).resolve()
        if data.resolve() != (instance / "db").resolve():
            raise ValueError("Embedded database is outside its expected instance folder.")
        if (data / "PG_VERSION").is_file():
            if not pg_ctl or not Path(pg_ctl).is_file():
                raise ValueError("Install the project's PostgreSQL runtime before backing up the database.")
            check = subprocess.run([str(pg_ctl), "status", "-D", str(data)],
                                   capture_output=True, timeout=15, check=False)
            if check.returncode != 3:
                raise ValueError("PostgreSQL is running or its offline state could not be verified.")


# PostgreSQL initdb directories that may contain no files but are still
# needed by the embedded server and by features enabled after recovery.
PG_REQUIRED_DIRECTORIES = (
    "base", "global", "pg_commit_ts", "pg_dynshmem", "pg_logical", "pg_logical/mappings",
    "pg_logical/snapshots", "pg_multixact", "pg_multixact/members", "pg_multixact/offsets",
    "pg_notify", "pg_replslot", "pg_serial", "pg_snapshots", "pg_stat", "pg_stat_tmp",
    "pg_subtrans", "pg_tblspc", "pg_twophase", "pg_wal", "pg_wal/archive_status", "pg_xact",
)


class IncompletePostgresLayout(ValueError):
    pass


def verify_postgres_layout(paperclip_home):
    instances = paperclip_home / "instances"
    for version in instances.glob("*/db/PG_VERSION"):
        database = version.parent
        missing = [item for item in PG_REQUIRED_DIRECTORIES if not (database / item).is_dir()]
        if missing:
            raise IncompletePostgresLayout("Embedded PostgreSQL directory layout is incomplete: " + ", ".join(missing)
                                           + ". Restore a complete verified backup or recover from the intact original.")


def rebase_paperclip(tree, original_home, final_home):
    configs = tree / "instances"
    if not configs.exists():
        return
    before = str(original_home)
    for cfg in configs.glob("*/config.json"):
        doc = json.loads(cfg.read_text(encoding="utf-8-sig"))

        def relocate(value):
            if isinstance(value, dict):
                return {k: relocate(v) for k, v in value.items()}
            if isinstance(value, list):
                return [relocate(v) for v in value]
            if isinstance(value, str) and Path(value).is_absolute():
                try:
                    actual = Path(value).resolve()
                    relative = actual.relative_to(Path(before).resolve())
                    return str(final_home / relative)
                except (ValueError, OSError):
                    pass
            return value
        cfg.write_text(json.dumps(relocate(doc), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def snapshot_manifest_entries(root, portable=False):
    # Include only owned trees, never the source, runtime cache or older snapshots.
    for name in ("dashboard", "paperclip", "work"):
        base = root / name
        if base.exists():
            if not base.is_dir() or is_link(base):
                raise ValueError("Snapshot data must be stored in physical folders.")
            yield from checked_tree(base, EXCLUDED if portable else ())


def snapshot_files(root, portable=False):
    for path, directory in snapshot_manifest_entries(root, portable):
        if not directory:
            yield path


def snapshot_directory_names(root):
    return sorted(path.relative_to(root).as_posix() for path, directory in snapshot_manifest_entries(root) if directory)


def protect_windows(path):
    if os.name != "nt":
        path.chmod(0o700)
        return
    import csv
    identity = subprocess.run(["whoami.exe", "/user", "/fo", "csv", "/nh"],
                              capture_output=True, text=True, timeout=15, check=True)
    sid = next(csv.reader(identity.stdout.splitlines()))[1]
    if not sid.startswith("S-1-") or not all(x.isdigit() for x in sid[2:].split("-")):
        raise ValueError("Cannot identify the current Windows user.")
    subprocess.run(["icacls.exe", str(path), "/inheritance:r", "/grant:r",
                    f"*{sid}:(OI)(CI)F", "*S-1-5-18:(OI)(CI)F"],
                   capture_output=True, timeout=15, check=True)

def folder_transaction(dest, build):
    if dest.exists() and (not dest.is_dir() or any(dest.iterdir())):
        raise ValueError("Destination must be new or empty. Existing data was not overwritten.")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".desk-staging-", dir=dest.parent) as tmp:
        content = Path(tmp) / "payload"
        content.mkdir()
        protect_windows(content)
        build(content)
        if dest.exists():
            dest.rmdir()
        content.rename(dest)


def setup(root, legacy_home=None, pg_ctl=None):
    if (root / MARKER).is_file():
        if legacy_home is not None:
            raise ValueError("This data folder was already prepared; migration does not merge data.")
        verify_postgres_layout(root / "paperclip")
        return
    if legacy_home is not None:
        legacy_home = legacy_home.resolve()
        if root == legacy_home or root in legacy_home.parents or legacy_home in root.parents:
            raise ValueError("Choose a folder separate from the previous Paperclip home.")
        ensure_postgres_off(legacy_home, pg_ctl)
        verify_postgres_layout(legacy_home)

    def build(out):
        for n in ("work", "paperclip", "dashboard"):
            (out / n).mkdir()
        if legacy_home is not None:
            paperclip = out / "paperclip"
            copy_checked(legacy_home / "instances", paperclip / "instances", EXCLUDED)
            verify_postgres_layout(paperclip)
            ensure_postgres_off(legacy_home, pg_ctl)
            rebase_paperclip(paperclip, legacy_home, root / "paperclip")
            copy_checked(DASHBOARD / "state", out / "dashboard" / "state", {".secrets.bak"})
            if (DASHBOARD / ".env").is_file() and not is_link(DASHBOARD / ".env"):
                shutil.copy2(DASHBOARD / ".env", out / "dashboard" / ".env")
        (out / MARKER).write_text('{"version":1}\n', encoding="utf-8")
    folder_transaction(root, build)



def physical_location(value):
    """Do not follow junctions or symlinks even if their target looks valid."""
    raw = Path(os.path.abspath(os.path.expandvars(os.path.expanduser(os.fspath(value)))))
    if not Path(os.path.expandvars(os.path.expanduser(os.fspath(value)))).is_absolute():
        raise ValueError("Choose an absolute local folder.")
    for part in (*reversed(raw.parents), raw):
        try:
            if is_link(part):
                raise ValueError("Select a physical folder, not a junction or symbolic link.")
        except FileNotFoundError:
            pass
    return location(raw)


def discover_recovery(value):
    """Find nearby prepared copies with initialized embedded DBs, not snapshots.
    This is read-only layout screening, not a database integrity check.
    """
    root = physical_location(value)
    candidates = set()
    for container in (root, root.parent):
        # A root at the top of a drive does not justify enumerating that drive.
        if container == Path(container.anchor):
            continue
        try:
            for entry in islice(container.iterdir(), 1024):
                try:
                    if entry == root or is_link(entry) or not (entry / MARKER).is_file():
                        continue
                    candidate = physical_location(entry)
                    if is_link(candidate / MARKER) or (candidate / MANIFEST).exists():
                        continue
                    paperclip = candidate / "paperclip"
                    instances = paperclip / "instances"
                    if is_link(paperclip) or is_link(instances):
                        continue
                    initialized = False
                    for instance in instances.iterdir():
                        if not instance.is_dir():
                            continue
                        db = instance / "db"
                        version = db / "PG_VERSION"
                        config = instance / "config.json"
                        if any(is_link(p) for p in (instance, db, version, config)):
                            raise ValueError("Linked instance")
                        if not version.is_file():
                            continue
                        settings = json.loads(config.read_text(encoding="utf-8-sig"))["database"]
                        path = Path(settings.get("embeddedPostgresDataDir") or db)
                        if not path.is_absolute():
                            path = instance / path
                        if settings.get("mode") != "embedded-postgres" or path.resolve() != db.resolve():
                            raise ValueError("Database is not local to the candidate")
                        if any(is_link(db / part) for part in PG_REQUIRED_DIRECTORIES):
                            raise ValueError("Linked database directory")
                        initialized = True
                    if initialized:
                        verify_postgres_layout(paperclip)
                        candidates.add(str(candidate))
                except (OSError, ValueError, TypeError, AttributeError, KeyError, RuntimeError):
                    continue
        except OSError:
            continue
    return sorted(candidates, key=str.casefold)


def relocation_inventory(root):
    """Own the complete selected data folder, including work and older backups.

    Only discard PostgreSQL's root-level process lock and startup options
    and Paperclip's per-instance runtime metadata, never work/cache or user
    folders merely because they contain a name that resembles one of these.
    """
    directories, contents = set(), set()
    for base, dirs, names in os.walk(root, followlinks=False, onerror=_raise_walk_error):
        here = Path(base)
        for name in (*dirs, *names):
            path = here / name
            rel = path.relative_to(root)
            parts = rel.parts
            if is_link(path):
                raise ValueError("A link inside application data requires manual handling.")
            if name in dirs:
                directories.add(rel)
            elif (len(parts) == 5 and parts[:2] == ("paperclip", "instances")
                  and parts[3] == "db" and name in {"postmaster.pid", "postmaster.opts"}):
                continue
            elif (len(parts) == 4 and parts[:2] == ("paperclip", "instances") and name == "runtime-info.json"):
                continue
            elif stat.S_ISREG(path.stat().st_mode):
                contents.add(rel)
            else:
                raise ValueError("Unexpected item in storage.")
    return directories, contents


def _raise_walk_error(error):
    raise error


def relocate(source, destination, pg_ctl=None):
    """Verified same-user copy of the active root; never delete or activate."""
    source, destination = physical_location(source), physical_location(destination)
    if source == destination or source in destination.parents or destination in source.parents:
        raise ValueError("Choose a new folder separate from the current data folder.")
    marker = source / MARKER
    if not marker.is_file() or is_link(marker):
        raise ValueError("Current data folder is missing or was not prepared.")
    if json.loads(marker.read_text(encoding="utf-8")).get("version") != 1:
        raise ValueError("Current data folder format is not supported.")
    ensure_postgres_off(source / "paperclip", pg_ctl)
    verify_postgres_layout(source / "paperclip")

    def build(out):
        directories, contents = relocation_inventory(source)
        for relative in sorted(directories):
            (out / relative).mkdir(parents=True, exist_ok=True)
        fingerprints = {}
        for relative in sorted(contents):
            original = source / relative
            target = out / relative
            fingers = digest(original)
            shutil.copy2(original, target)
            if digest(target) != fingers:
                raise ValueError("Copied data did not match. Current storage was not changed.")
            fingerprints[relative] = fingers
        ensure_postgres_off(source / "paperclip", pg_ctl)
        if relocation_inventory(source) != (directories, contents) or any(
            digest(source / relative) != fingerprint for relative, fingerprint in fingerprints.items()
        ):
            raise ValueError("Data changed while copying. Close the apps and retry.")
        verify_postgres_layout(out / "paperclip")
        rebase_paperclip(out / "paperclip", source / "paperclip", destination / "paperclip")

    folder_transaction(destination, build)


def backup(root, destination, pg_ctl=None):
    if not (root / MARKER).is_file():
        raise ValueError("Prepare the data folder first.")
    if destination == root or destination in root.parents:
        raise ValueError("Choose a separate snapshot destination.")
    if root in destination.parents and destination.relative_to(root).parts[0] != "backups":
        raise ValueError("Store snapshots under backups/ or outside the data folder.")
    ensure_postgres_off(root / "paperclip", pg_ctl)
    verify_postgres_layout(root / "paperclip")

    def build(out):
        for n in ("dashboard", "paperclip", "work"):
            # Team Desk's portable snapshot excludes its Windows-user-bound DPAPI files.
            exclusions = EXCLUDED | {".env"} if n == "dashboard" else EXCLUDED if n == "paperclip" else set()
            copy_checked(root / n, out / n, exclusions)
            (out / n).mkdir(exist_ok=True)
        verify_postgres_layout(out / "paperclip")
        ensure_postgres_off(root / "paperclip", pg_ctl)
        # Legacy dashboard .env may still contain secrets. Export only launcher settings.
        old = root / "dashboard" / ".env"
        if old.is_file() and not is_link(old):
            allowed = {"PAPERCLIP_API_URL", "PAPERCLIP_COMPANY_ID", "DASHBOARD_HOST", "DASHBOARD_PORT",
                       "DASHBOARD_LANGUAGE", "OPENCLAW_API_URL", "OPENCLAW_MODEL", "HERDR_DESK_EXE", "HERDR_AGENT_MAP"}
            kept = [line for line in old.read_text(encoding="utf-8-sig").splitlines()
                    if line.partition("=")[0].strip() in allowed and "@" not in line.partition("=")[2]]
            if kept:
                (out / "dashboard").mkdir(exist_ok=True)
                (out / "dashboard" / ".env").write_text("\n".join(kept) + "\n", encoding="utf-8")
        manifest = {"version": 2, "paperclipHome": str(root / "paperclip"),
                    "directories": snapshot_directory_names(out),
                    "files": {p.relative_to(out).as_posix(): digest(p) for p in snapshot_files(out)}}
        (out / MANIFEST).write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    folder_transaction(destination, build)


def restore(source, root):
    if root == source or root in source.parents or source in root.parents or is_link(source):
        raise ValueError("Restore to a new path separate from the snapshot.")
    manifest_file = source / MANIFEST
    if not manifest_file.is_file() or is_link(manifest_file):
        raise ValueError("Backup manifest missing.")
    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    version = manifest.get("version")
    if version not in (1, 2):
        raise ValueError("Backup format is not supported.")
    if {p.relative_to(source).as_posix(): digest(p) for p in snapshot_files(source)} != manifest.get("files"):
        raise ValueError("Backup checksum did not match. No data was restored.")
    if version == 2 and snapshot_directory_names(source) != manifest.get("directories"):
        raise ValueError("Backup directory layout did not match. No data was restored.")
    # Version 1 verified files only. Do not activate a legacy backup that passed
    # its hashes but lacks PostgreSQL's required empty directories.
    verify_postgres_layout(source / "paperclip")

    def build(out):
        for name in ("dashboard", "paperclip", "work"):
            copy_checked(source / name, out / name)
            (out / name).mkdir(exist_ok=True)
        if {p.relative_to(out).as_posix(): digest(p) for p in snapshot_files(out)} != manifest["files"]:
            raise ValueError("Restored copy did not match the backup.")
        if version == 2 and snapshot_directory_names(out) != manifest["directories"]:
            raise ValueError("Restored directory layout did not match the backup.")
        verify_postgres_layout(out / "paperclip")
        rebase_paperclip(out / "paperclip", Path(manifest["paperclipHome"]), root / "paperclip")
        (out / MARKER).write_text('{"version":1}\n', encoding="utf-8")
    folder_transaction(root, build)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("setup", "open", "discover-recovery", "migrate", "relocate", "backup", "restore"))
    cli.add_argument("root")
    cli.add_argument("--other")
    cli.add_argument("--pg-ctl")
    cli.add_argument("--desktop-guard", action="store_true", help=argparse.SUPPRESS)
    cli.add_argument("--active-root", help=argparse.SUPPRESS)
    cli.add_argument("--legacy-home", help=argparse.SUPPRESS)
    args = cli.parse_args()
    try:
        if args.action == "discover-recovery":
            print(json.dumps(discover_recovery(args.root)))
            return 0
        if args.action == "relocate":
            if not args.other:
                raise ValueError("Provide the current data folder for relocation.")
            relocate(args.other, args.root, args.pg_ctl)
            print("Storage operation completed.")
            return 0
        root = physical_location(args.root) if args.action in ("open", "backup", "restore") else location(args.root)
        if args.action == "open":
            if not (root / MARKER).is_file() or is_link(root / MARKER) or (root / MANIFEST).exists():
                raise ValueError("Choose an existing Team Desk data folder, not a backup or empty folder.")
            setup(root)
        elif args.action == "setup":
            setup(root)
        elif args.action == "migrate":
            setup(root, Path(args.other), args.pg_ctl)
        elif args.action == "backup":
            backup(root, physical_location(args.other), args.pg_ctl)
        else:
            if args.desktop_guard:
                from storage_manager import CloseApplications, check_restore_idle
                current = physical_location(args.active_root) if args.active_root else None
                legacy = physical_location(args.legacy_home) if args.legacy_home and current is None else None
                try:
                    check_restore_idle(current, legacy, args.pg_ctl)
                    restore(physical_location(args.other), root)
                    check_restore_idle(current, legacy, args.pg_ctl)
                except CloseApplications:
                    print("Close Team Desk and Paperclip before restoring. The active path was not changed.")
                    return 1
            else:
                restore(physical_location(args.other), root)
        print("Storage operation completed.")
        return 0
    except IncompletePostgresLayout as exc:
        print(exc)
        return 78 if args.action in ("setup", "open") else 1
    except (ValueError, TypeError, OSError, subprocess.SubprocessError):
        print("Storage operation refused or incomplete. Check the path, snapshot and offline requirements; existing data was not overwritten.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
