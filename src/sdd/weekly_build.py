"""Optional trusted CI adapter. Never execute instructions from source, Wiki or model output."""
import json
import subprocess

from .state_io import json_digest


def validate(config):
    if "build" not in config:
        return
    spec = config["build"]
    if not config.get("incremental") or not isinstance(spec, dict):
        raise ValueError("build requires incremental: true and a local adapter")
    validate_spec(spec)


def validate_spec(spec):
    for field in ("product", "variant", "target", "toolchain"):
        if not isinstance(spec.get(field), str) or not spec[field].strip():
            raise ValueError(f"missing build.{field}")
    for field in ("probe", "trigger"):
        if field == "trigger" and field not in spec:
            continue
        cmd = spec.get(field)
        if not isinstance(cmd, list) or not cmd or not all(isinstance(x, str) and x for x in cmd):
            raise ValueError(f"build.{field} must be an argument list")
    if type(spec.get("timeout", 600)) is not int or spec.get("timeout", 600) <= 0:
        raise ValueError("invalid build timeout")


def resolve(base, spec, pins, changes, *, repo=None, stages=None, indexed=None):
    identity = dict(pins=pins, **{k: spec[k] for k in ("product", "variant", "target", "toolchain")})
    key = json_digest(identity)
    payload = dict(inputs=identity, request_sha256=key, changed_paths=changes)
    if repo is not None:
        payload["repo"] = repo
    if indexed is not None:
        payload["indexed"] = indexed
    request = json.dumps(payload)

    def call(stage):
        if stage not in spec:
            raise ValueError("빌드 근거가 필요하지만 승인된 trigger가 없습니다.")
        if stages is not None:
            stages.append(stage)
        result = subprocess.run(spec[stage], input=request, cwd=base, check=True,
                                capture_output=True, encoding="utf8", timeout=spec.get("timeout", 600))
        data = json.loads(result.stdout)
        if not isinstance(data, dict) or data.get("request_sha256") != key:
            raise ValueError("빌드 조회 응답의 요청 지문 불일치")
        return data

    result = call("probe")
    if result.get("status") == "skip":
        return None
    if result.get("status") == "missing" or (
            result.get("status") == "ready" and isinstance(result.get("inputs"), dict)
            and result["inputs"].keys() == identity.keys() and result["inputs"] != identity):
        result = call("trigger")
    if (result.get("status") != "ready" or result.get("inputs") != identity
            or not isinstance(result.get("build_id"), str) or not result["build_id"].strip()
            or not isinstance(result.get("dependencies"), dict) or not result["dependencies"]
            or result.get("sha256") != json_digest(result["dependencies"])):
        raise ValueError("현재 소스·제품과 일치하는 빌드 근거를 확인하지 못했습니다.")
    return {k: result[k] for k in ("build_id", "request_sha256", "sha256", "dependencies")}
