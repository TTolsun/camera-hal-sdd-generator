"""Publish a verified bilingual tree independently of its HTTP mount point."""
import argparse
from contextlib import contextmanager
from functools import partial
import hashlib
import json
import shutil
import stat
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

from .locking import locked
from .site_build import MANIFEST, verify_site


def target(repository, profile):
    folder = profile["directory"]
    base = profile["base_url"]
    url = urlsplit(base)
    if (url.scheme not in {"https", "http"} or not url.hostname or url.username is not None
            or url.query or url.fragment or not base.endswith("/") or "\\" in base
            or any(part in {".", ".."} for part in url.path.split("/"))):
        raise ValueError("Expected an HTTP(S) directory URL ending in /")
    root = repository.resolve()
    dest = root / folder
    if (Path(folder).anchor or ":" in folder or ".." in Path(folder).parts or dest.resolve() == root
            or dest.resolve() != dest or not dest.is_relative_to(root)
            or any(p.lower() == ".git" for p in Path(folder).parts)):
        raise ValueError("Expected a dedicated directory inside the repository")
    return dest, base


def validate(root, *, bilingual=True):
    files = set()
    for path in root.rglob("*"):
        if path.is_symlink() or getattr(path.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError(f"Linked artifact: {path}")
        if path.is_file():
            files.add(path.relative_to(root).as_posix())
        elif not path.is_dir() or not any(path.iterdir()):
            raise ValueError(f"Unmanaged entry: {path}")
    data = json.loads((root / MANIFEST).read_bytes())
    build = data.pop("build_id")
    if build != hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest():
        raise ValueError("Invalid build ID")
    if files != set(data["outputs"]) | {MANIFEST}:
        raise ValueError("Unexpected or missing files in publication directory")
    if "index.html" not in files:
        raise ValueError("Missing index.html")
    if bilingual and "en/index.html" not in files:
        raise ValueError("Missing bilingual home pages")
    verify_site(root)
    return build


def check_destination(dest):
    if any(p.lower() == ".git" for p in dest.parts):
        raise ValueError("Cannot deploy into Git metadata")
    for parent in (dest, *dest.parents):
        if (parent / ".git").exists():
            # Allow a scratch tree only if Git ignores it and tracks nothing there.
            rel = dest.relative_to(parent).as_posix()
            if (parent == dest or subprocess.run(
                    ["git", "check-ignore", "-q", "--", rel + "/"], cwd=parent).returncode
                    or subprocess.check_output(["git", "ls-files", "--", ":(literal)" + rel], cwd=parent)):
                raise ValueError("Use a destination outside Git or an ignored build directory")
            break


def publish(stage, dest, *, bilingual=True, browser=False, expected=None):
    """Replace only a managed site, leaving the current release intact on failure."""
    with deployment(stage, dest) as replace:
        return replace(bilingual=bilingual, browser=browser, expected=expected)


@contextmanager
def deployment(stage, dest):
    """Hold the same destination lock through any follow-up deployment hooks."""
    for path in (stage, dest):
        if path.is_symlink() or (path.exists() and getattr(
                path.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise ValueError(f"Linked directory: {path}")
    dest = dest.resolve()
    check_destination(dest)
    stage = stage.resolve()
    if dest.is_relative_to(stage) or stage.is_relative_to(dest):
        raise ValueError("Stage and publication directory must be separate")
    with locked(dest.parent / f".{dest.name}.sdd.lock", "사이트 배포"):
        yield partial(_publish, stage, dest)


def _publish(stage, dest, bilingual, browser, expected):
    build = validate(stage, bilingual=bilingual)
    if expected is not None and build != expected:
        raise ValueError("Unexpected staged build")
    if any(path.suffix.lower() == ".pdf" for path in stage.rglob("*")):
        raise ValueError("Prebuilt PDF files cannot be deployed")
    if browser:
        from .print_checks import check_tree
        print(json.dumps(check_tree(stage)))
        if validate(stage, bilingual=bilingual) != build:
            raise ValueError("Stage changed during browser checks")
    previous = validate(dest, bilingual=False) if dest.exists() and any(dest.iterdir()) else None
    if previous == build:
        return build
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as work:
        new = Path(work) / "new"
        shutil.copytree(stage, new)
        if validate(new, bilingual=bilingual) != build:
            raise ValueError("Stage changed during copy")
        if (validate(dest, bilingual=False) if dest.exists() and any(dest.iterdir()) else None) != previous:
            raise ValueError("Destination changed during copy")
        # Keep the backup outside the scratch directory even if rollback fails.
        backup = Path(tempfile.mkdtemp(dir=dest.parent))
        old = backup / "previous"
        if dest.exists():
            dest.rename(old)
        try:
            new.rename(dest)
        except OSError:
            if old.exists():
                old.rename(dest)
            backup.rmdir()
            raise
        shutil.rmtree(backup)
    return build


class Direct(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def check_live(root, base):
    build = validate(root)
    opener = build_opener(Direct)
    routes = {p.relative_to(root).as_posix(): p for p in root.rglob("*") if p.is_file()}
    routes.update({"": root / "index.html", "en/": root / "en/index.html"})
    for route, path in routes.items():
        with opener.open(base + quote(route), timeout=30) as response:
            if response.status != 200 or response.read() != path.read_bytes():
                raise ValueError(f"Different deployed artifact: {route}")
    return build


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", type=Path)
    parser.add_argument("repository", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--stage", type=Path)
    mode.add_argument("--check-live", action="store_true")
    args = parser.parse_args()
    profile = json.loads(args.profile.read_bytes())
    dest, base = target(args.repository, profile)
    if "title_lock" in profile:
        from .editorial_titles import verify_titles
        lock = args.repository / profile["title_lock"]
        redirects = {}
        if "relocations" in profile:
            redirects = json.loads((args.repository / profile["relocations"]).read_bytes())
            from .reader_projection import forward_page
            for name, route in redirects.items():
                if Path(name).name != name or not name.endswith('.html'):
                    raise ValueError('Invalid relocation name')
                for language in ('ko', 'en'):
                    folder = (args.stage or dest) / ('en' if language == 'en' else '')
                    expected = forward_page(language, route['page'], route['fragments'], route['default'])
                    if (folder / name).read_text('utf8') != expected:
                        raise ValueError(f'Unexpected relocation: {name}')
        verify_titles(args.stage or dest, lock.read_text("ascii").strip(), redirects)
    build = check_live(dest, base) if args.check_live else publish(args.stage, dest)
    print(json.dumps(dict(build_id=build, directory=str(dest), ko=base, en=base+"en/")))


if __name__ == "__main__":
    main()
