"""Run a bounded experiment with independent writing and review profiles."""
import argparse
import hashlib
import json
from pathlib import Path

from ..config import load
from ..llm import Agent
from ..prompting import style_rules
from .analysis import analyze, corpus
from .author import markdown, write
from .evaluation import evaluate, validate_tasks


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def caller(profile, directory):
    agent = Agent(profile, directory)

    def ask(system, payload, schema):
        user = json.dumps(payload, ensure_ascii=False)
        return json.loads(agent.chat(system, user, "study", response_schema=schema))

    return ask


def run(args):
    cfg = load(args.config, require_explicit_cli=True)
    review = load(args.review_config, require_explicit_cli=True)
    if args.config.resolve() == args.review_config.resolve() or any(
        a.kind != "cli" for a in (cfg.agent, review.agent)
    ):
        raise ValueError("집필과 독립 검토에 사용할 CLI 설정 파일을 각각 지정하세요.")
    spec = json.loads(args.study.read_text(encoding="utf-8"))
    goal, tasks = spec["goal"], spec["tasks"]
    validate_tasks(tasks)
    sources = corpus(args.repo, args.commit, spec["files"], "source")
    reference_files = spec.get("references", [])
    refs = ({} if args.mode == "source" and reference_files == [] else
            corpus(args.repo, args.commit, reference_files, "assisted"))
    if sources.keys() & refs.keys():
        raise ValueError("대조 자료가 소스 목록과 겹칩니다.")
    inputs = sources if args.mode == "source" else {**sources, **refs}
    style = style_rules((cfg.style_dir / "README.md").read_text(encoding="utf-8"))
    limit = cfg.visuals.max_nodes
    out = args.out
    out.mkdir(parents=True, exist_ok=False)
    save(out / "inputs.json", dict(source_commit=args.commit, mode=args.mode, study=spec,
         generator=cfg.agent.label, reviewer=review.agent.label,
         sha256={p: hashlib.sha256(v.encode()).hexdigest() for p, v in {**sources, **refs}.items()}))
    feedback = None
    needs_analysis = True
    for index in range(1, args.rounds + 1):
        folder = out / str(index)
        folder.mkdir()
        generate = caller(cfg.agent, folder / "generation")
        judge = caller(review.agent, folder / "review")
        if needs_analysis:
            question = goal if not feedback else goal + "\n다음 지적을 원문과 다시 대조하세요.\n" + feedback
            knowledge = analyze(inputs, question, generate)
        save(folder / "knowledge.json", knowledge)
        draft = write(knowledge, goal, generate, feedback=feedback, max_nodes=limit, style=style)
        save(folder / "draft.json", draft)
        article = markdown(draft, max_nodes=limit)
        (folder / "article.md").write_text(article, encoding="utf-8")
        reference = json.dumps(refs, ensure_ascii=False) if refs else ""
        result = evaluate(article, sources, tasks, judge, reference=reference)
        save(folder / "evaluation.json", result)
        feedback = result["feedback"]
        needs_analysis = any(v["outcome"] == "analysis" for v in result["evaluations"].values())
        if result["passed"]:
            print(folder / "article.md")
            return 0
    return 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("config", "review-config", "repo", "study", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--mode", required=True, choices=["source", "assisted"])
    parser.add_argument("--rounds", type=int, choices=[1, 2], default=1)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
