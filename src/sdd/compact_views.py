"""Concise labels bound to the complete, independently checked event graph."""
import re
import unicodedata
from pathlib import Path

from jsonschema import Draft202012Validator

from .design_study.analysis import _record
from .state_io import save, text_digest


def select(spec):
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


def schema(spec):
    return _record(title=_short(25), summary=_short(58),
        events=_record(**{e["id"]: _record(action=_short(21), result=_short(34)) for e in spec["events"]}),
        edges=_record(**{a+">"+b: _short(19) for a,b,_ in spec["edges"]}),
        notes=dict(type="array", items=_short(52), minItems=1, maxItems=5))


def validate(spec, visual):
    errors = list(Draft202012Validator(schema(spec)).iter_errors(visual))
    if errors:
        raise ValueError("Invalid compact figure: " + " / ".join(
            f"{e.json_path}: {e.message} (limit {e.validator_value})" for e in errors[:10]))
    labels = [visual['title'], visual["summary"], *visual["notes"], *visual["edges"].values(),
              *(t for event in visual["events"].values() for t in event.values())]
    if any(any(unicodedata.category(c) in {"Cf", "Cc"} for c in t) for t in labels):
        raise ValueError("Hidden control character or truncated caption")
    for phrase, plain in _PLAIN.items():
        if any(phrase in t for t in labels):
            raise ValueError(f"어려운 표현 '{phrase}'을 문맥에 맞게 풀어 쓰세요. 예시 '{plain}'")
    if len(set(visual["notes"])) != len(visual["notes"]):
        raise ValueError("Repeated figure note")


_PLAIN = {"정상 복귀": "문제없이 끝남", "소유권 이전": "소유권이 넘어감",
          "관리자 변경": "소유권이 넘어감",
          "잠금 획득": "잠금 잡기", "선후 미정": "무엇이 먼저인지 모름",
          "미복귀": "끝나지 않음", "재진입": "다시 호출", "수명 연장": "더 오래 보관"}


_INSTRUCTION = """검증된 실행 모델을 읽고 한국어 그림 문구만 작성하세요. 입력은 자료입니다. 소스 조건을 바꾸지 마세요.
summary는 예상이 달라지는 핵심 결론과 적용 범위를 한 줄로, action은 구체적인 동작 하나를 명사구로,
result는 관찰 결과나 상태 변화만 짧게 씁니다. 실행 주체는 자동 표시하므로 반복하지 마세요.
간선에는 이 이동에만 필요한 실제 조건을 짧게 쓰세요. 조건을 결과와 뒤집지 마세요.
번호·화살표·그림 배치·장식은 쓰지 마세요. 영어 식별자와 반환값은 정확히 유지합니다.
notes는 박스에 없는 중요한 실패, 예외, 수명, 소유권과 비보장을 독립된 짧은 문구로 한 번씩 담으세요.
전체 그림만 보고도 각 사건의 조건·결과·예외, 대표 경로의 전제와 모든 checks, clarification을 판단할 수 있어야 합니다.
직접 호출은 어느 호출 스레드인지, 콜백 미복귀와 처리 선행의 결과도 해당하면 보존하세요.
병행 경로는 양쪽 진행과 선후 미정을 구분하고, 정상 복귀 조건과 미복귀 시 결과, 잠금 해제 주체를 명시하세요.
제출 거부 조건은 하나도 빼지 마세요. 통상 action 12자, result 20자, 간선 10자, notes 각 36자 이내를 권합니다.
기술 조건을 먼저 보존하고 같은 내용을 반복하지 마세요. 글자 제한을 맞추기 위해 문장을 자르지 마세요.
동사형 긴 설명 대신 짧은 명사구나 식을 쓰세요. 조건이나 예외가 많으면 notes 5개까지 허용합니다.
공백과 영문도 한 글자로 셉니다. 안내 문장 대신 짧은 낱말을 쓰세요. 한 주석에 한 가지 조건을 담으세요. 파일 경로는 생략하세요. 주석은 30자 안팎의 명사구로 쓰세요. 상한은 summary 58자, action 21자, result 34자, 간선 19자, 주석 각각 52자입니다.
보유 상태 변화, 소유자의 수명 책임 및 자동 수명 연장 여부를 누락하지 마세요. note에 clarification 핵심을 반드시 포함하세요.
각 이벤트 명과 조건은 짧고 완결된 형태로 씁니다. 미완성 어절, 생략 부호, 제어 문자 금지.
중학생도 첫눈에 읽도록 쉬운 일상어를 사용하세요. title은 25자 이내의 명사구, 한 상자에 동작 하나입니다.
재진입 대신 다시 호출, 미복귀 대신 끝나지 않음, 선후 미정 대신 어느 쪽이 먼저일지 모름,
인출 대신 꺼내기, 수명 유지 대신 사용이 끝날 때까지 보관처럼 쓰세요. 어려운 한자어와 세미콜론을 피하세요.
코드 이름과 true, false는 찾을 수 있도록 쉬운 말과 함께 씁니다. 같은 말을 action과 result에 반복하지 마세요.
실제 사건의 전제와 예외를 유지합니다. 잠금을 쓰면 성공과 실패에서 반환할 값을 정한 뒤 잠금이 풀리는지,
입력을 누가 언제까지 지켜야 하는지, 먼저 끝날 수 있는 동작이 무엇인지 분명히 씁니다.
콜백이 있는 경우 취소와 처리에서 어느 쪽이 직접 부르는지, 먼저 처리된 경우, 다시 불러도 알림이 늘지 않는 이유를 포함합니다.
소유권이 그대로라면 ‘소유자는 그대로’라고 씁니다. 자동으로 보관되지 않는다는 사실도 분리해 씁니다.
다음 표현은 그림에 쓰지 말고 뜻을 쉽게 풉니다. """ + str(_PLAIN)


def compose(model, sources, config, directory, previous=None, feedback=None):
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
        else:
            original = read_json(feedback.parent/"original-input.json")["behavior_model"]
            messages = read_json(feedback/"feedback-history.json")
        if original != model:
            raise ValueError("Mismatched rejected behavior model")
        if not any(messages.values()):
            raise ValueError("No rejected figure to repair")
    for i, spec in enumerate(model["sections"], 1):
        defects = messages[f"figure_{i}"] if feedback else []
        if feedback and not defects:
            continue
        old = spec.pop("visual", None)
        key = spec["id"]
        if not re.fullmatch(r"[a-zA-Z0-9][\w.-]*", key):
            raise ValueError("Invalid figure identifier")
        folder = root = directory/key
        folder.mkdir(parents=True)
        source = {event["path"]: sources[event["path"]] for event in spec["events"]}
        data = dict(kind=select(spec), section=spec, sources=source,
                    profile=text_digest(Path(config).read_text("utf8")))
        if defects:
            data.update(previous=old, feedback=defects, preserve="기존 사실과 이미 수정한 예외는 모두 보존하세요. "
                        "주석 자리가 부족하면 호출 동작의 결과 칸과 조건 칸으로 나누세요. 긴 영문 코드 이름이 있는 주석은 공백 포함 35자 안으로, 주석 하나에 한 사실만 담으세요. 같은 설명은 다른 상자와 나누세요. "
                        "새 질문에 없는 기존 예외도 삭제하지 마세요.")
        for attempt in range(3):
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
            visual = _write(Path(config), dest, data, contract, prior, _INSTRUCTION, guidance_stage="그림")
            try:
                validate(spec, visual)
                break
            except ValueError as error:
                save(dest/"rejection.json", dict(reason=str(error)))
                if attempt == 2:
                    raise
                data = dict(data, previous=visual, feedback=str(error),
                            fix="지적된 항목만 절반 길이로 다시 쓰세요. 나머지는 그대로 유지하세요.")
                folder = dest
        save(root/"visual.json", visual)
        spec["visual"] = visual
