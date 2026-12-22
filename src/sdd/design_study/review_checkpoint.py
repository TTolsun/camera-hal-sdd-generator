"""Audit completed source-only chapter reviews before resuming an interrupted book.

No runner is invoked. A historical verdict is never promoted to a fresh review.
"""
import json
from pathlib import Path

from ..call_records import iter_records
from ..cli_agent import arguments
from ..cli_provenance import verify_cli_receipt
from ..cli_schema import validate_original
from ..trial_workspace import reject_symlinks
from .author import checked, markdown
from .evaluation import evaluate
from .reuse import digest


def decoded_response(record):
    """Decode the response stored with a call receipt."""
    return json.loads(record.raw)


def check_copies(record, folder, original=None):
    """A study response has two human-readable copies alongside its CLI receipt."""
    expected = json.dumps(decoded_response(record), ensure_ascii=False, indent=2) + "\n"
    if original and original != folder and (original/"response.json").read_text("utf8") != expected:
        raise ValueError("Changed retry response summary")
    for name, content in (("response.json", expected), ("001_study.response.md", record.raw + "\n")):
        path = folder / name
        if not path.is_file() or path.read_text("utf8") != content.replace("\r\n", "\n"):
            raise ValueError(f"Changed or missing response copy: {path}")


def verified_call(record, review, reviewer, system, payload, schema):
    request = dict(system=system, user=json.dumps(payload, ensure_ascii=False), response_schema=schema)
    if not record or record.request != request:
        raise ValueError("이전 요청과 입력 불일치로 검토 기록을 재사용할 수 없습니다.")
    return verified_response(record, review, reviewer, schema)


def verified_response(record, review, reviewer, schema):
    """Check receipt, command arguments and schema before reusing a matching request."""
    verify_cli_receipt(record.request, record.raw, record.receipt, review / "calls", reviewer)
    if record.receipt["provider"]["arguments"] != reviewer.command[1:] + arguments(reviewer, schema):
        raise ValueError("검토 실행 설정이 변경되었습니다.")
    validate_original(record.raw, schema)
    return decoded_response(record)


def verified_chapter(root, checkpoint, name, spec, prepared, commit, reviewer, limit):
    """Return the original folder, article and evidence in the shape expected by finish()."""
    sources, references, _ = prepared
    if (references or not sources or checkpoint["source"] != commit or
            spec["source_commit"] != commit or name not in checkpoint["verified"]):
        raise ValueError("검토한 소스 커밋과 장을 확인하세요.")
    row = checkpoint["verified"][name]
    rel = Path(row["folder"])
    if rel.is_absolute() or rel.drive or ".." in rel.parts or rel.parent.name != name:
        raise ValueError("검토한 장의 경로가 다릅니다.")
    folder = root / rel
    reject_symlinks(folder, recursive=True)
    if not folder.resolve().is_relative_to(root.resolve()):
        raise ValueError("검토 폴더가 작업 경로를 벗어났습니다.")
    inputs = json.loads(reject_symlinks(folder.parent / "inputs.json").read_bytes())
    if (inputs["source_commit"] != commit or inputs["mode"] != "source" or inputs["study"] != spec
            or inputs["sha256"] != {k: digest(v.encode()) for k, v in sources.items()}):
        raise ValueError("장별 입력이나 소스 발췌가 변경되었습니다.")
    raw = (folder / "article.md").read_bytes()
    draft = json.loads((folder / "draft.json").read_bytes())
    knowledge = json.loads((folder / "knowledge.json").read_bytes())
    checked(draft, knowledge, limit)
    article = markdown(draft, max_nodes=limit)
    if digest(raw) != row["sha256"] or raw != article.encode():
        raise ValueError("검토한 원고가 변경되었습니다.")
    review = folder / "review"
    records = iter(iter_records(review))

    def audit(system, payload, schema):
        return verified_call(next(records, None), review, reviewer, system, payload, schema)

    # Compare the entire historical decision, including the blind answer and
    # the independent source check, without writing a new evaluation or receipt.
    decision = evaluate(article, sources, spec["tasks"], audit)
    if (not decision["passed"] or next(records, None) is not None
            or decision != json.loads((folder / "evaluation.json").read_bytes())):
        raise ValueError("원고와 검토 통과 기록이 일치하지 않습니다.")
    return folder, article, prepared
