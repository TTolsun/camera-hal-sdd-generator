"""Evidence-bound architecture and runtime diagrams for reader editions."""
import json
import re
from html import escape

from .design_study.analysis import corpus
from .state_io import save, text_digest, replace_text


def _label(value, code=False):
    if not isinstance(value,str) or not re.fullmatch(
            r"[a-zA-Z_]\w{0,35}" if code else r"[\w .()+/-]{1,42}",value) or not value.strip():
        raise ValueError("Invalid UML identifier or label")
    return value


def _body(text, name):
    # A deliberately small, fail-closed subset of ordinary C++ declarations.
    match = re.findall(r"\b(?:class|struct)\s+" + re.escape(name)
                       + r"\s*(?:final\s*)?(?:\:\s*[^;{]+)?\{([^{}]*)\}\s*;", text)
    if len(match)!=1:
        raise ValueError(f"Ambiguous or unsupported class declaration: {name}")
    return match[0]


def _cpp(text):
    return re.sub(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"', " ", text, flags=re.S)


def _components(units, sources, limit):
    if not 2 <= len(units) <= min(4,limit):
        raise ValueError("Expected two to four focused components within the node limit")
    names = [_label(u["name"],True) for u in units]
    if len(set(names)) != len(names):
        raise ValueError("Duplicate component")
    rows = []
    for i,u in enumerate(units):
        body = _body(_cpp(sources[u["header"]]),names[i])
        row = dict(name=names[i], role=_label(u["role"]), path=u["header"])
        if i+1<len(units):
            var,op = _label(u["member"],True),_label(u["operation"],True)
            other = names[i+1]
            member = re.search(r"\b"+other+r"\b\s*[>*&]*\s+"+var+r"\s*;",body)
            target = _body(_cpp(sources[units[i+1]["header"]]),other)
            call = re.search(r"\b"+var+r"\s*(?:->|\.)\s*"+op+r"\s*\(",_cpp(sources[u["source"]]))
            if not (member and call and re.search(r"\b"+op+r"\s*\(",target)):
                raise ValueError("Unverified component dependency")
            row.update(operation=op, target=other, implementation=u["source"], call=call.group())
        rows.append(row)
    return dict(kind="component",title="구성 요소와 호출 관계",rows=rows,
                summary=f'{names[0]}에서 출발해 {names[-1]}까지 호출을 따라가세요. 점선은 앞쪽 모듈이 뒤쪽 모듈의 기능을 사용한다는 뜻입니다. 각 모듈은 대표 클래스로 표시했습니다.')


def _hierarchy(item,sources,limit):
    text = _cpp(sources[item["header"]])
    base,op = _label(item["base"],True),_label(item["operation"],True)
    if not re.search(r"\bvirtual\s+void\s+"+op+r"\s*\(\s*\)\s*=\s*0\s*;",_body(text,base)):
        raise ValueError("Expected a pure virtual void operation")
    children = re.findall(r"\bclass\s+(\w+)\s*(?:final\s*)?:\s*public\s+"+base+r"\s*\{",text)
    if not 1 <= len(children) <= min(3,limit-1):
        raise ValueError("Unsupported hierarchy size")
    for name in children:
        if not re.search(r"\bvoid\s+"+op+r"\s*\(\s*\)\s*override\s*;",_body(text,_label(name,True))):
            raise ValueError("Missing override in selected hierarchy")
    return dict(kind="class",title="공통 계약과 개별 구현",base=base,operation=op,rows=children,
                summary=f'{base}는 {op}()를 순수 가상 함수로 선언합니다. 하위 클래스는 같은 함수의 구현을 각각 제공합니다. 빈 삼각형은 기반 클래스를 가리키고, 기울임꼴은 추상 클래스와 추상 연산을 나타냅니다.')


def _runtime(item, sources, limit):
    record = json.loads(sources[item["record"]])
    inputs = item["inputs"]
    if not inputs or len(set(inputs))!=len(inputs) or record["inputs"]!={k:text_digest(sources[k]) for k in inputs}:
        raise ValueError("Runtime observation belongs to different source files")
    env, artifact = _label(record["environment"]),_label(record["artifact"])
    points = record["samples"]
    if (not isinstance(points,list) or not 2<=len(points)<=min(32,limit)
            or any(not isinstance(p,list) or len(p)!=2 or any(type(v)!=int or abs(v)>10**12 for v in p)
                   for p in points) or points[0][0]!=0 or any(a[0]>=b[0] for a,b in zip(points,points[1:]))
            or len({p[1] for p in points})>8):
        raise ValueError("Invalid timing samples or node limit")
    scope = item["scope"]
    if not isinstance(scope,str) or not scope.isprintable() or not 1<=len(scope)<=240:
        raise ValueError("Missing observation scope")
    signal = _label(item["signal"])
    return [dict(kind="deployment",title="시험 프로그램의 실행 환경",rows=[env,artifact],
                 summary=f'이 기록은 {env}에서 {artifact}를 실행한 결과입니다. 실제 제품의 배치 구성은 별도 확인이 필요합니다.'),
            dict(kind="timing",title=signal+" 변화",rows=points,signal=signal,axis="경과 시간 (µs)",
                 summary=scope+f" 마지막 관측값은 {points[-1][1]}입니다.")]


def build(config, sources, limit):
    if not config or not set(config)<= {"components","hierarchy","runtime"}:
        raise ValueError("Unknown architecture evidence")
    result = []
    for key in ("components","hierarchy","runtime"):
        if key not in config:
            continue
        item = config[key]
        if key=="components":
            views = [_components(item,sources,limit)]
            paths = list(dict.fromkeys(u[k] for u in item for k in ("header","source") if k in u))
        elif key=="hierarchy":
            views = [_hierarchy(item,sources,limit)]
            paths = [item["header"]]
        else:
            views = _runtime(item,sources,limit)
            paths = [item["record"],*item["inputs"]]
        for view in views:
            view.update(uml=dict(type=view["kind"]),evidence={p:text_digest(sources[p]) for p in paths})
            result.append(view)
    return result


def class_notation(view, root):
    labels = [e for e in root.iter() if e.tag.endswith("}text")]
    italic = [i for i,e in enumerate(labels) if e.get("font-style") == "italic"]
    if (italic != [1, 2] or labels[1].text != view["base"]
            or labels[2].text != view["operation"]+"() : void"):
        raise ValueError("Missing or misplaced abstract UML notation")
    return dict(abstract_class=labels[1].text, abstract_operation=labels[2].text,
                italic_text_indices=italic, concrete_operations="upright")


def project(args, config, commit, limit):
    from .atlas_drawing import render
    files = [u[k] for u in config.get("components",[]) for k in ("header","source") if k in u]
    if "hierarchy" in config:
        files.append(config["hierarchy"]["header"])
    if "runtime" in config:
        files.extend([config["runtime"]["record"],*config["runtime"]["inputs"]])
    sources = corpus(args.repo,commit,list(dict.fromkeys(files)),"assisted")
    views = build(config,sources,limit)
    root = args.out/"atlas"
    from xml.etree import ElementTree
    guide = []
    if "components" in config:
        guide.append(f"신입 개발자는 {views[0]['rows'][0]['name']}에서 호출을 따라가며 어느 모듈이 다음 작업을 맡는지 확인하세요.")
    if "hierarchy" in config:
        guide.append("구현을 바꿀 때는 클래스 그림에서 모든 하위 클래스가 지켜야 하는 공통 계약을 먼저 찾으세요.")
    if "runtime" in config:
        guide.append("시험 결과를 해석할 때는 실행 환경부터 확인하세요. 시간과 값은 이 시험에서 관측한 기록이며 제품의 성능이나 한계를 보장하지 않습니다.")
    parts = ["# 구조와 실행 환경", " ".join(guide)]
    for i,v in enumerate(views,1):
        svg = render(v)
        v["visible_text"] = [e.text for e in ElementTree.fromstring(svg).iter() if e.tag.endswith("}text")]
        if v["kind"] == "class":
            v["uml"]["notation"] = class_notation(v, ElementTree.fromstring(svg))
        replace_text(root/f"{i}.svg",svg)
        refs = ", ".join(escape(p) for p in v["evidence"])
        parts.extend(["## "+v["title"],escape(v["summary"]),f"<!-- uml-{i} -->",
                      f"<details><summary>근거 파일</summary><p>{refs}</p></details>"])
    save(root/"views.json",views)
    return "\n\n".join(parts)+"\n", views, sources


def embed(body,root,views):
    for i,v in enumerate(views,1):
        raw = (root/f"{i}.svg").read_text("utf8")
        body = body.replace(f"<!-- uml-{i} -->",'<pre class="mermaid">'+raw+'</pre>')
    return body
