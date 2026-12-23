"""Concise labels bound to the complete, independently checked event graph."""
import re
import unicodedata
from pathlib import Path

from jsonschema import Draft202012Validator

from .design_study.analysis import _record
from .state_io import save, text_digest


def select(spec):
    if "uml" in spec:
        from .uml_views import layout
        return layout(spec)
    actors = list(dict.fromkeys(event["actor"] for event in spec["events"]))
    edges = spec["edges"]
    parallel = bool(spec.get("forks") or spec.get("joins") or
                    any(r != "before" for _, r, _ in spec["relations"]))
    if parallel or len(edges) != len(spec["events"]) - 1:
        events = {e["id"]:e["actor"] for e in spec["events"]}
        forks = spec.get("forks", {})
        if len(actors) == 2 and len(forks) == 1 and not spec.get("joins") and len(edges) == len(events)-1:
            fork = next(iter(forks))
            if (sorted(events[b] for a,b,_ in edges if a == fork) == sorted(actors)
                    and all(a == fork or events[a] == events[b] for a,b,_ in edges)):
                return "swimlane"
        return "branch"
    kinds = {trace["kind"] for trace in spec.get("traces", {}).values()}
    if kinds & {"owner", "lifetime"}:
        return "timeline"
    if "state" in kinds:
        return "state"
    return "sequence" if len(actors) == 2 else "timeline"


def _short(maximum):
    return dict(type="string", minLength=1, maxLength=maximum, pattern=r"^\S(?:[^\r\n]*\S)?$")


def _facts(spec):
    return _record(**{f"condition_{i}": _record(
        when=_short(30), effect=_short(38), path=dict(type="string", enum=spec["dependencies"]),
        quote=dict(type="string", minLength=1))
        for i in range(1, len(spec["visual_checks"])+1)})


def evidence_notes(spec, facts, sources):
    notes = []
    for key in _facts(spec)["properties"]:
        fact = facts[key]
        quote = fact["quote"]
        if (fact["path"] not in spec["dependencies"] or not quote.strip()
                or quote not in sources[fact["path"]]):
            raise ValueError(f"Unverified condition: {key}")
        notes.append(fact["when"] + " → " + fact["effect"])
    return notes


def _overflow(spec, visual):
    if "uml" not in spec:
        return
    from .process_views import _wrap
    for i, note in enumerate(visual["notes"]):
        try:
            if len(_wrap(note,715,15)) <= 2:
                continue
        except ValueError:
            pass
        yield ("notes", i)


def schema(spec):
    title = _short(25)
    if "example_title" in spec:
        value = spec["example_title"]
        if not Draft202012Validator(title).is_valid(value) or not value.isprintable():
            raise ValueError("Invalid example title")
        title["enum"] = [value]
    checks = spec.get("visual_checks")
    if checks is not None:
        if not isinstance(checks, list) or not 1 <= len(checks) <= 5:
            raise ValueError("Expected one to five visual checks")
        for item in checks:
            if (not isinstance(item, dict) or set(item) != {"focus", "require"}
                    or not isinstance(item["focus"], str) or not item["focus"].strip()
                    or not isinstance(item["require"], list) or not item["require"]
                    or not all(isinstance(t, str) and t.strip() for t in item["require"])):
                raise ValueError("Expected a focus and required visible terms")
    result = _record(**({"facts": _facts(spec)} if "dependencies" in spec else {}),
        title=title, summary=_short(58),
        events=_record(**{e["id"]: _record(action=_short(21), result=_short(34)) for e in spec["events"]}),
        edges=_record(**{a+">"+b: _short(19) for a,b,_ in spec["edges"]}),
        notes=dict(type="array", items=_short(52), minItems=len(checks) if checks else 1, maxItems=len(checks) if checks else 5))
    if "uml" in spec:
        # Keep the original authoring targets. Hard guards bound actual layout.
        props = result["properties"]
        props["summary"]["maxLength"] = 88
        for event in props["events"]["properties"].values():
            event["properties"]["action"]["maxLength"] = 32
            event["properties"]["result"]["maxLength"] = 50
        for edge in props["edges"]["properties"].values():
            edge["maxLength"] = 36
        props["notes"]["items"]["maxLength"] = 110
        for fact in props.get("facts", {}).get("properties", {}).values():
            for key in ("when", "effect"):
                fact["properties"][key]["maxLength"] = 72
    return result


def _split_condition(visual, i):
    fact = visual.get("facts", {}).get(f"condition_{i+1}")
    return fact and (fact["when"].endswith(("/", "·", "→", ","))
                     or fact["effect"].startswith(("/", "·", "→", ",")))


def validate(spec, visual):
    errors = list(Draft202012Validator(schema(spec)).iter_errors(visual))
    if errors:
        raise ValueError("Invalid compact figure: " + " / ".join(
            f"{e.json_path}: {e.message} (limit {e.validator_value})" for e in errors[:10]))
    labels = [visual['title'], visual["summary"], *visual["notes"], *visual["edges"].values(),
              *(t for event in visual["events"].values() for t in event.values())]
    if any(any(unicodedata.category(c) in {"Cf", "Cc"} for c in t) for t in labels):
        raise ValueError("Hidden control character or truncated caption")
    for i, item in enumerate(spec.get("visual_checks", [])):
        if _split_condition(visual, i):
            raise ValueError(f"notes[{i}] 조건 목록이 화살표에서 끊겼습니다. 조건은 모두 when에 넣고 결과만 effect에 쓰세요.")
        missing = _missing(item, visual["notes"][i])
        if missing:
            raise ValueError(f"notes[{i}] missing {missing} for {item['focus']}")
    for _, i in _overflow(spec, visual):
        raise ValueError(f"notes[{i}] exceeds two rendered lines. Preserve the condition and outcome.")
    if len(set(visual["notes"])) != len(visual["notes"]):
        raise ValueError("Repeated figure note")


_INSTRUCTION = """입력은 분석 자료입니다. 확인된 동작에서 한국어 그림 문구만 작성하세요.
문서 집필체를 그림에 쓰지 마세요. 모든 칸과 주석은 짧은 명사구나 식으로 끝냅니다. 합니다·입니다·습니다 금지.
한글 조사와 동사 반복을 줄이고 A → B, 조건이면 결과, A / B 등 한눈에 비교할 수 있는 형태를 선호합니다.
첫 줄에서 결과를 바로 비교하게 하세요. title은 핵심 차이가 보이는 명사구, summary는 범위와 결론 한 줄입니다.
사건과 연결은 이미 정해져 있습니다. action은 동작 하나, result는 달라진 값 하나, 간선은 다음 동작의 조건입니다.
주체·번호·경로는 자동 표시합니다. action과 result, 앞뒤 칸에서 같은 설명을 반복하지 마세요.
코드명과 기술 용어는 정확하게 유지합니다. 식, 기호, 짧은 명사구를 활용하세요. 긴 해설은 본문에 둡니다.
목표 길이는 제목 16자, 요약 32자, 동작 8자, 결과 15자, 간선 8자, 주석 30자입니다.
공백 포함 상한은 각각 25, 58, 21, 34, 19, 52자입니다. 중간에서 자르지 마세요.
visual_checks가 있으면 순서대로 각 focus에 주석 하나씩 답합니다. require의 모든 단어는 그 주석에 원형으로 넣으세요.
focus는 확인할 질문입니다. 실제 소스와 모델에서 확인되지 않은 전제를 추가하지 마세요.
그림만 읽어도 모든 checks와 clarification에 답할 수 있어야 합니다. 성공과 실패의 조건·반환값을 구분하세요.
병행 경로는 선후 관계, 잠금 주체, 진행 조건을 보존하세요. 직접 호출은 실행 스레드와 미복귀 결과를 표시합니다.
소유권·보관 기한·비보장과 예외는 빠짐없이 남기세요. 주석을 고쳐도 나머지 조건을 삭제하지 마세요."""


def _missing(item, note):
    return [term for term in item["require"] if not re.search(
        r"(?<![A-Za-z0-9_])" + re.escape(term) + r"(?![A-Za-z0-9_])", note)]


def _repair_fields(spec, visual):
    paths = [tuple(e.absolute_path) for e in Draft202012Validator(schema(spec)).iter_errors(visual)
             if e.validator in ("maxLength", "pattern") and e.absolute_path]
    paths.extend(_overflow(spec, visual))
    for i, item in enumerate(spec.get("visual_checks", [])):
        if i < len(visual["notes"]) and (_missing(item, visual["notes"][i]) or _split_condition(visual, i)):
            paths.append(("notes", i))
    return {f"field_{i}": list(path) for i, path in enumerate(dict.fromkeys(paths))}


def _patch(visual, fields, answer):
    from copy import deepcopy
    if set(fields) != set(answer):
        raise ValueError("Unexpected caption patch")
    result = deepcopy(visual)
    for key, path in fields.items():
        target = result
        for part in path[:-1]:
            target = target[part]
        target[path[-1]] = answer[key]
    return result


def _editable(spec, old, paths):
    allowed = {("title",), ("summary",)}
    allowed.update(("notes", i) for i in range(len(old["notes"])))
    allowed.update(("events", e["id"], key) for e in spec["events"] for key in ("action", "result"))
    allowed.update(("edges", key) for key in old["edges"])
    if (not isinstance(paths, list) or not paths or any(
            not isinstance(path, list) or not all(type(p) in (str, int) for p in path)
            or tuple(path) not in allowed for path in paths)):
        raise ValueError("Invalid caption repair path")
    if "dependencies" in spec:
        paths = [part for path in paths for part in (
            [["facts", f"condition_{path[1]+1}", name] for name in ("when", "effect", "path", "quote")]
            if path[0] == "notes" else [path])]
    return {f"field_{i}": path for i, path in enumerate(paths)}


def _select_fields(config, root, data, spec, visual):
    """Let the reviewer target visible fields, never the graph or evidence scope."""
    from .behavior_draft import _write
    paths = [["title"], ["summary"]]
    paths.extend(["notes", i] for i in range(len(visual["notes"])))
    paths.extend(["events", e["id"], k] for e in spec["events"] for k in ("action", "result"))
    paths.extend(["edges", key] for key in visual["edges"])
    choices = {f"part_{i}": path for i, path in enumerate(paths)}
    dest = root/"selection"
    dest.mkdir()
    answer = _write(Path(config), dest, dict(data, choices=choices),
                    _record(parts=dict(type="array", minItems=1, items=dict(type="string", enum=list(choices)))),
                    None, "검토 의견을 해결하는 데 필요한 최소한의 그림 칸을 선택합니다. notes는 facts의 순서와 같고 0부터 셉니다. 관계없는 칸은 고정합니다.",
                    guidance_stage="그림")
    save(dest/"targets.json", [choices[k] for k in answer["parts"]])
    return _editable(spec, visual, [choices[k] for k in dict.fromkeys(answer["parts"])])


def _route_visuals(config, directory, model, report):
    from .behavior_draft import _write
    messages = {f"figure_{i}":[] for i in range(1, len(model["sections"])+1)}
    issues = [row for row in report["evaluations"].values() if not row["resolved"]]
    if report["passed"] or not issues or any(row["outcome"] != "visual" for row in issues):
        raise ValueError("Resolve non-figure defects before revising labels")
    labels = {key:section["visual"] for key, section in zip(messages, model["sections"], strict=True)}
    dest = directory/"routing"
    dest.mkdir(parents=True)
    contract = _record(**{str(i): dict(type="array", minItems=1,
                       items=dict(type="string", enum=list(messages))) for i in range(len(issues))})
    targets = _write(Path(config), dest, dict(issues=issues, figures=labels), contract, None,
                     "각 결함을 순서대로 0부터 대응하세요. 직접 지적된 그림만 선택하세요.",
                     guidance_stage="그림")
    for i, issue in enumerate(issues):
        for key in dict.fromkeys(targets[str(i)]):
            messages[key].append(issue)
    return messages


def compose(model, sources, config, directory, previous=None, feedback=None, editable=None, jobs=1):
    from .behavior_draft import _write
    from .trial_workspace import reject_symlinks
    if previous:
        previous = reject_symlinks(previous, recursive=True)
    messages = {}
    if feedback:
        from .state_io import read_json
        feedback = reject_symlinks(feedback, recursive=True)
        if (feedback/"design.json").is_file():
            original = read_json(feedback/"input.json")["manifest"]["behavior_model"]
            review = read_json(feedback/"design.json")
            if review["passed"] or not review["defects"]:
                raise ValueError("No rejected chapter to repair")
            messages = {f"figure_{i}":[] for i in range(1, len(model["sections"])+1)}
            for defect in review["defects"]:
                if defect["kind"] != "figure":
                    raise ValueError("Resolve non-figure defects before revising labels")
                matches = [i for i, section in enumerate(model["sections"], 1)
                           if any(e["outcome"] in defect["quote"] for e in section["events"])]
                if len(matches) != 1:
                    raise ValueError("Cannot identify a unique rejected figure")
                messages[f"figure_{matches[0]}"].append(defect)
        elif (feedback/"evaluation.json").is_file():
            original = read_json(feedback/"input.json")["manifest"]["behavior_model"]
            if original != model:
                raise ValueError("Mismatched rejected behavior model")
            messages = _route_visuals(config, directory, model, read_json(feedback/"evaluation.json"))
        else:
            original = read_json(feedback.parent/"original-input.json")["behavior_model"]
            messages = read_json(feedback/"feedback-history.json")
        if original != model:
            raise ValueError("Mismatched rejected behavior model")
        if not any(messages.values()):
            raise ValueError("No rejected figure to repair")
    if editable is not None:
        rejected = {item["id"] for i, item in enumerate(model["sections"], 1)
                    if messages.get(f"figure_{i}")}
        if not rejected or not isinstance(editable, dict) or set(editable) != rejected:
            raise ValueError("Select fields for rejected sections only")
    from .behavior_draft import ordered
    def caption(entry):
        i, spec = entry
        defects = messages[f"figure_{i}"] if feedback else []
        if feedback and not defects:
            return
        old = spec.pop("visual", None)
        key = spec["id"]
        if not re.fullmatch(r"[a-zA-Z0-9][\w.-]*", key):
            raise ValueError("Invalid figure identifier")
        folder = root = directory/key
        folder.mkdir(parents=True)
        structured = "dependencies" in spec
        source = {path: sources[path] for path in spec.get("dependencies", [e["path"] for e in spec["events"]])}
        data = dict(kind=select(spec), section=spec, sources=source,
                    profile=text_digest(Path(config).read_text("utf8")))
        if defects:
            data.update(previous=old, feedback=defects, preserve="기존 사실과 이미 수정한 예외는 모두 보존하세요. "
                        "주석 자리가 부족하면 호출 동작의 결과 칸과 조건 칸으로 나누세요. 긴 영문 코드 이름이 있는 주석은 공백 포함 35자 안으로, 주석 하나에 한 사실만 담으세요. 같은 설명은 다른 상자와 나누세요. "
                        "새 질문에 없는 기존 예외도 삭제하지 마세요.")
        fields = _editable(spec, old, editable[key]) if editable is not None else {}
        if structured and defects and not fields:
            fields = _select_fields(config, root, data, spec, old)
        visual = old
        locked = list(fields.values())
        for attempt in range(5 if structured else 3):
            dest = folder if not attempt else folder/"repair"
            dest.mkdir(exist_ok=True)
            prior = previous/dest.relative_to(directory.parent) if previous else None
            contract = schema(spec)
            # Check lengths after decoding to avoid clipping a fact mid-word.
            for entry in contract["properties"]["events"]["properties"].values():
                for field in entry["properties"].values():
                    field.pop("maxLength")
            for field in contract["properties"]["edges"]["properties"].values():
                field.pop("maxLength")
            contract["properties"]["title"].pop("maxLength")
            contract["properties"]["summary"].pop("maxLength")
            contract["properties"]["notes"]["items"].pop("maxLength")
            if fields:
                save(dest/"fields.json", fields)
                contract = _record(**{key: dict(type="string", minLength=1) for key in fields})
                if structured:
                    for key, path in fields.items():
                        if path[0] == "facts" and path[-1] == "path":
                            contract["properties"][key]["enum"] = spec["dependencies"]
                data.update(fields=fields, output="fields에 지정한 항목만 반환하세요. 배열 위치는 0부터 셉니다.")
            instruction = _INSTRUCTION
            if "example_title" in spec:
                instruction += ("\nexample_title은 실제로 일어난 한 실행 예의 범위입니다. 제목을 그대로 쓰세요. "
                                "이 예에서 선택한 행동과 모든 경우에 필수인 조건을 구분하고 생략 가능한 행동의 대안도 분명히 쓰세요.")
            if "uml" in spec:
                instruction += ("\n제목은 한눈에 읽히는 자연스러운 명사구입니다. 억지로 줄인 조어와 한자어를 피하세요. "
                                "반환 성공을 요약하면 필수 선행 상태와 정상 복귀 조건도 함께 쓰세요. "
                                "조건이 길면 요약에는 핵심 원인과 효과만 두고 구체적 반환값은 해당 사건에 쓰세요. "
                                "요약에 결과가 성립하는 전제를 넣으세요. 행동과 결과에서 같은 말을 반복하지 마세요. "
                                "사건의 핵심 인자, 잠금 획득과 해제 원인, 결과를 선택하는 입력과 선행 상태까지 남기세요. "
                                "단계별 조건은 별도 간선에 두고 result에서는 중복하지 마세요. "
                                "주석 길이는 가급적 38자 이내로 맞추세요.")
                instruction += ("\nUML 표기는 생성기가 담당합니다. action에는 사건 이름, result에는 짧은 효과, "
                                "edges에는 다음 동작의 실제 조건만 쓰세요. 대괄호는 자동으로 붙습니다. "
                                "입력에 따라 결과가 달라지면 두 값을 연결하세요. 등록 위치, 호출 주체와 복귀 전제를 유지하세요. "
                                "조건 목록은 한 칸에 넣고 읽을 수 있는 띄어쓰기를 유지하세요.")
            if structured:
                instruction += "\n생성기가 when과 effect 사이에 →를 넣습니다. 여러 조건은 when에 모두 넣고 결과는 effect에 씁니다. 예시: when=조건A/조건B/조건C 중 하나, effect=함수명 거부 false. 구분자 양옆의 공백을 줄이세요."
            if structured and fields:
                instruction += "\nfacts의 when은 21자, effect는 28자 이내로 분리합니다. 둘을 합쳐 필수어를 보존하세요. path와 quote는 입력의 실제 경로와 소스 원문 그대로입니다."
            if structured and not fields:
                contract["properties"].pop("notes")
                contract["required"].remove("notes")
                for fact in contract["properties"]["facts"]["properties"].values():
                    for field in ("when", "effect"):
                        fact["properties"][field].pop("maxLength")
                instruction += """
notes는 직접 작성하지 않습니다. visual_checks 순서대로 facts 한 항목씩 작성합니다. path와 quote는 근거 파일과 실제 한 줄 그대로입니다.
when은 조건, effect는 결과로 나눕니다. 두 값을 합쳐 35자 안팎, 공백 포함 최대 49자입니다. when 30자, effect 38자 이내.
기술 조건이 길면 조건과 효과로 나누고 불필요한 조사와 어미를 덜어내세요. 단어를 자르지 마세요.
거부와 무관한 비보장·제한 없음은 거부 조건에 섞지 마세요. 여러 호출 중 하나에만 적용되는 조건은 해당 호출로 한정하세요.
필수 단어는 둘 중 하나에 꼭 넣으세요. 상자에는 traces의 전후 상태가 자동으로 붙습니다. 결과에 이를 반복하지 말고 반환값 또는 효과만 쓰세요."""
            if "uml" in spec:
                instruction = instruction.replace("공백 포함 상한", "공백 포함 권장 길이").replace(
                    "공백 포함 최대 49자", "공백 포함 권장 49자")
                instruction += "\n주석은 자동으로 두 줄까지 배치합니다. 길이 때문에 필수 조건이나 예외를 생략하지 마세요."
            if fields:
                guidance = "기술 검토가 지적한 주체와 조건을 명확히 복원하세요. " if defects else ""
                instruction += f"""
최우선 과제는 fields의 항목만 다시 쓰는 것입니다. {guidance}길이 초과 문장은 원래 길이의 절반을 목표로 하세요.
어미나 조사만 바꾸지 마세요. A 시 B를 반환합니다 → A → B처럼 식으로 바꾸세요.
여러 반환값은 / 로 묶되 조건과 결과를 뒤집지 마세요. 필수 영문 단어와 전제를 보존합니다."""
            answer = _write(Path(config), dest, data, contract, prior, instruction, guidance_stage="그림")
            visual = _patch(visual, fields, answer) if fields else answer
            try:
                if structured:
                    visual["notes"] = evidence_notes(spec, visual["facts"], sources)
                validate(spec, visual)
                break
            except ValueError as error:
                save(dest/"rejection.json", dict(reason=str(error)))
                if attempt == (4 if structured else 2):
                    raise
                if structured and "notes" not in visual:
                    fields = {}
                else:
                    fields = _repair_fields(spec, visual)
                if structured:
                    paths = []
                    for path in fields.values():
                        if path[0] == "notes":
                            paths.extend([["facts", f"condition_{path[1]+1}", field]
                                          for field in ("when", "effect")])
                        else:
                            paths.append(path)
                    fields = {f"field_{i}": list(p) for i, p in enumerate(dict.fromkeys(map(tuple, paths)))}
                if not fields and structured and locked:
                    fields = {f"field_{i}": path for i, path in enumerate(locked)}
                if locked and (not fields or any(path not in locked for path in fields.values())):
                    raise ValueError("Fix requires another caption path") from error
                data = dict(data, previous=visual, feedback=str(error),
                            fix="지적된 문구만 수정하세요. require와 기술 조건을 유지하고 중복을 줄이세요.")
                folder = dest
        save(root/"visual.json", visual)
        spec["visual"] = visual

    entries = list(enumerate(model["sections"], 1))
    if len({s["id"].casefold() for _,s in entries}) != len(entries):
        raise ValueError("Conflicting figure directories")
    ordered(entries, caption, jobs)
