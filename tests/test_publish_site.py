from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.error import HTTPError
from urllib.request import build_opener

import pytest

from sdd.publish_site import Direct, check_live, publish, target
from sdd.site_build import write_manifest


def site(root, text):
    (root / "en").mkdir(parents=True, exist_ok=True)
    (root / "index.html").write_text(f'<a href="en/index.html">{text}</a>')
    (root / "en/index.html").write_text('<a href="../index.html">Korean</a>')
    write_manifest(root, {"schema": 1}, ["index.html", "en/index.html"])
    return root


def test_mounted_publication(tmp_path):
    stage = site(tmp_path / "stage", "English")
    mount = tmp_path / "server" / "products"
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(
            SimpleHTTPRequestHandler, directory=str(mount.parent))) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            origin = f"http://127.0.0.1:{server.server_port}/products/camera/"
            dest, base = target(mount, {"directory": "camera", "base_url": origin})
            first = publish(stage, dest)
            assert first == publish(stage, dest) == check_live(dest, base)
            assert publish(site(stage, "EN"), dest) != first
            check_live(dest, base)
            with pytest.raises(HTTPError, match="301"):
                build_opener(Direct).open(base.rstrip("/"))
        finally:
            server.shutdown()


def test_protect_local_changes(tmp_path):
    stage = site(tmp_path / "stage", "English")
    dest = tmp_path / "docs"
    publish(stage, dest)
    (dest / "CNAME").write_text("internal")
    with pytest.raises(ValueError, match="Unexpected"):
        publish(stage, dest)
    assert (dest / "CNAME").read_text() == "internal"
    (stage / "index.html").write_text("changed")
    with pytest.raises(RuntimeError, match="Artifact"):
        publish(stage, dest)


@pytest.mark.parametrize("folder", [".", "../outside", ".git", "/tmp"])
def test_unsafe_destination(tmp_path, folder):
    with pytest.raises(ValueError):
        target(tmp_path, {"directory": folder, "base_url": "https://example.org/"})
