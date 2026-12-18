import pytest

from sdd.case_note import project, render
from sdd.export_site import MERMAID_ENTRY
from sdd.site_build import verify_site

REF = "src/request.cpp#L2-L3"
STEP = dict(label="요청 반환", text="완료 <script> [링크](other)", refs=[REF])
ANSWER = dict(title="완료 조건", summary="정지 경로", steps=[STEP], limit="장치 실행 미확인")


def test_project_rejects_unverified_sources_and_overflow():
    with pytest.raises(ValueError):
        project(ANSWER, {}, 1)
    with pytest.raises(ValueError):
        project(dict(ANSWER, steps=[STEP, STEP]), {REF: "test"}, 1)


def test_note_isolated_from_product_output(tmp_cfg, tmp_path):
    assets = tmp_path / "mermaid"
    assets.mkdir()
    (assets / MERMAID_ENTRY).touch()
    target = tmp_path / "note"
    render(tmp_cfg, ANSWER, {REF: "source"}, "a" * 40, target, assets)
    assert verify_site(target)["html_pages"] == 1
    html = (target / "index.html").read_text(encoding="utf8")
    assert "<script> [링크]" not in html and 'href="other"' not in html
    assert "요청 반환" in html
    with pytest.raises(FileExistsError):
        render(tmp_cfg, ANSWER, {REF: "new"}, "b" * 40, target, assets)
