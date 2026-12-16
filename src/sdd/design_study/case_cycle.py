"""Research each selected question separately and return accepted cases in priority order."""
from concurrent.futures import ThreadPoolExecutor
from copy import copy, deepcopy
from hashlib import sha256
import json
import re

from .analysis import _record
from .problems import IncompleteEvidence, _pin, investigate
from .replanned_book import _compose


def indexed(ask_at, evidence_limit=8):
    """Resolve numbered evidence to verbatim source lines before the independent review."""
    def factory(agent, folder):
        ask = ask_at(agent, folder)
        if folder.name != "generation":
            return ask

        def write(system, payload, schema):
            sources, lines = {}, {}
            for file, text in payload["records"].items():
                numbered = []
                for line in text.splitlines():
                    quote = line.strip()
                    if len(quote) <= 300 and re.search(r"\w{2}", quote):
                        key = len(lines) + 1
                        lines[key] = dict(file=file, quote=quote)
                        line = f"{key} {line}"
                    numbered.append(line)
                sources[file] = "\n".join(numbered)
            if not lines:
                raise ValueError("인용 가능한 줄이 없습니다.")
            output = deepcopy(schema)
            evidence = output["properties"]["sections"]["items"]["properties"]["evidence"]
            evidence["maxItems"] = evidence_limit
            evidence["items"] = _record(line=dict(type="integer", minimum=1, maximum=len(lines)))
            instruction = ("\n이번 집필에서 evidence는 file과 quote 대신 원문 앞의 전역 번호 line으로 지정하세요. "
                           "절마다 주장을 직접 지지하는 줄만 고르세요. 번호는 본문에 쓰지 마세요. "
                           "코드 표기용 역따옴표, 꺾쇠, 대괄호, 화살표 기호는 쓰지 마세요. "
                           "기존 장에 합쳐질 사례이므로 다른 장이나 문서로 이동하는 안내는 생략하세요.")
            draft = deepcopy(ask(system + instruction, dict(payload, records=sources), output))
            for section in draft["sections"]:
                refs = [lines[entry["line"]] for entry in section["evidence"]]
                section["evidence"] = [r for i, r in enumerate(refs) if r not in refs[:i]]
            return draft
        return write
    return factory


def collect(args, cfg, review, ko, selected, records, ask_at):
    def one(pair):
        i, problem = pair
        local = copy(args)
        local.out = args.out / f"case-{i}"
        if not args.verify:
            local.out.mkdir(exist_ok=True)
        article = ko[problem["anchor"]]
        key = problem["file"]
        seed = {key: records[key]} if key.startswith("history/") else {}
        try:
            found = investigate(local, cfg, problem, article, lambda p: ask_at(cfg.agent, p), seed=seed)
        except IncompleteEvidence as exc:
            item = dict(problem=problem, status="deferred", reason=str(exc))
            _pin(local, local.out / "result.json", item)
            return item, None
        context = dict(existing=article, instruction=(
            "기존 설명과 중복되지 않는 설계 선택을 두세 절로 이어 쓰세요. 첫 문단에서 구체적인 실패를 "
            "먼저 보여 주세요. 역사 기록의 동기와 현재 구현을 분리하고 발췌에 없는 타 기종 보장은 피하세요. "
            "인용은 한 줄 안에서 짧게, 연속된 단어를 원문 그대로 고르세요."))
        writer = indexed(ask_at, getattr(args, "evidence_lines", 8))
        text, cited, attempt, draft = _compose(local.out, cfg, review, problem, found, context, writer, None)
        links = [name if name in seed else "source/" + name for name in cited]
        case = dict(question=problem["question"], owner=problem["anchor"], story=text)
        item = dict(problem=problem, status="accepted", attempt=attempt, links=links,
                    sources=[name for name in found if name not in seed],
                    evidence=sha256(json.dumps(found, sort_keys=True).encode()).hexdigest(),
                    story=sha256(text.encode()).hexdigest(),
                    visuals=[dict(heading=s["heading"], reason=s["visual_reason"], nodes=len(s["nodes"]))
                             for s in draft["sections"]])
        _pin(local, local.out / "result.json", item)
        return item, case

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        return list(pool.map(one, enumerate(selected, 1)))
