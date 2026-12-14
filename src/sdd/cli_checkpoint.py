"""Atomic, receipt-bound checkpoints for completed CLI design units.

Only fully validated answers enter this store. Loading verifies original CLI
archives and reruns current deterministic checks and exact grounding verdicts.
It never turns an imported response into a new call or a human approval.
"""
from __future__ import annotations

import hashlib
import ast
import json
from pathlib import Path

from .call_records import canonical_request_hash, load_record
from .cli_provenance import verify_cli_receipt
from .state_io import save
from .trial_workspace import contained_path, reject_symlinks
from .llm import AgentError
from .validation_stage import current, load_json, InputChanged


def checksum(value):
    return canonical_request_hash(value)


def execution_identity(agent_config, schema):
    """Keep invocation details at the receipt/checkpoint boundary, byte-exact."""
    from .cli_agent import arguments
    return dict(runner=agent_config.runner, model=agent_config.model,
                command=agent_config.command, args=agent_config.args,
                arguments=arguments(agent_config, schema))


def validation_policy(*, check_field_validity=False):
    # Lexical/source/contract checks are distinct from model entailment policy.
    # Content hashes change with code; no compatibility aliases are added here.
    root = Path(__file__).parent
    policy = {name: hashlib.sha256((root / (name + '.py')).read_bytes()).hexdigest()
              for name in ('manuscript', 'semantic', 'duplicates', 'design_contracts', 'validate',
                           'reader_profiles', 'contract_schema', 'answer_contracts',
                           'reader_scope', 'product_context', 'explanation')}
    if check_field_validity:
        from .validation_stage import read_bytes
        policy['field_validity'] = hashlib.sha256(read_bytes(root / 'field_validity.py')).hexdigest()
    # All pure response helpers participate, including quote resolution and
    # normalization called transitively by the selected validation functions.
    policy['design_response'] = hashlib.sha256((root/'design_response.py').read_bytes()).hexdigest()
    selected = {'materialize', 'validate_answers', 'decode_unit', 'normalize_answer', '_validate_unit_response'}
    nodes = []
    for module in ('design_response', 'design_execution'):
        tree = ast.parse((root/(module+'.py')).read_text(encoding='utf-8'))
        nodes.extend(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in selected)
    if {node.name for node in nodes} != selected:
        raise ValueError('Design validation policy functions are missing')
    policy['design_validation'] = hashlib.sha256(ast.dump(ast.Module(body=nodes, type_ignores=[]),
                                                         include_attributes=False).encode()).hexdigest()
    return policy


def design_validation_policy(section):
    if section.get('_check_field_validity'):
        return validation_policy(check_field_validity=True)
    return validation_policy()


def validation_model(model):
    """Bind validator inputs without redrafting source-identical answers."""
    inputs = current()
    if inputs is not None:
        return inputs.memo(('validation-model', id(model)), lambda: _validation_model(model))
    return _validation_model(model)


def _validation_model(model):
    return checksum(dict(classes={name: item.bases for name, item in model.classes.items()},
                         functions=sorted(model.functions),
                         relations=sorted((r.source, r.target, r.type) for r in model.relations),
                         citations=sorted(model.citations())))


def style_policy(cfg):
    from .validation_stage import read_bytes
    return {path.name: hashlib.sha256(read_bytes(path)).hexdigest()
            for path in sorted(cfg.style_dir.glob('*.md'))}


def same_request_context(expected, actual):
    if actual.startswith(expected):
        return True  # Standard retries append the error after the full request.
    prefix, marker, suffix = expected.rpartition('\n출력:')
    if '\nDraft to check (untrusted, not evidence):\n' in actual:
        actual = actual.rpartition('\nDraft to check (untrusted, not evidence):\n')[0]
    return bool(marker and actual.startswith(prefix + '\n작성 조건: ')
                and actual.endswith(marker + suffix))  # Focused retries insert diagnostics before output.


class Capture:
    def __init__(self, agent):
        self.agent, self.receipts = agent, []

    def __getattr__(self, name):
        return getattr(self.agent, name)

    def chat(self, system, user, tag="prompt", response_schema=None, **kwargs):
        if response_schema is not None:
            kwargs['response_schema'] = response_schema
        raw = self.agent.chat(system, user, tag=tag, **kwargs)
        path = getattr(self.agent, 'last_receipt', None)
        if path is not None:
            self.receipts.append(Path(path))
        return raw


class UnitStore:
    _indexes = {}

    def __init__(self, cfg, identity, *, calls=None, comparison_scope=None):
        self.cfg, self.identity = cfg, identity
        self.comparison_scope = comparison_scope
        self._diagnostic_records = None
        self.path = cfg.build_dir / 'cli-checkpoints' / (checksum(self.draft_identity(identity)) + '.json')
        self.canonical_path = self.path
        self.calls = calls if calls is not None else cfg.build_dir / 'prompts' / 'calls'
        inputs = current()
        indexes = inputs.values.setdefault(('checkpoint-indexes',), {}) if inputs is not None else {}
        if not self.path.exists() and self.path.parent.exists():
            directory = reject_symlinks(self.path.parent).resolve()
            if directory not in indexes:
                index = {}
                comparisons = []
                for candidate in directory.glob('*.json'):
                    reject_symlinks(candidate)
                    try:
                        data = load_json(candidate)
                        payload = data['payload']
                        if data['sha256'] != checksum(payload):
                            raise ValueError('checkpoint checksum mismatch')
                        key = checksum(self.compatible_identity(payload['identity']))
                        index.setdefault(key, candidate)
                        comparisons.append((candidate, dict(identity=payload['identity'],
                            receipts=payload.get('receipts'), comparison_scope=payload.get('comparison_scope'))))
                    except (ValueError, KeyError, TypeError, OSError) as exc:
                        raise ValueError(f'CLI checkpoint is damaged: {candidate}: {exc}') from exc
                indexes[directory] = index
                self._diagnostic_records = comparisons
                if inputs is not None:
                    inputs.values[('checkpoint-diagnostic-inputs', directory)] = comparisons
            compatible = indexes[directory].get(checksum(self.compatible_identity(identity)))
            if compatible is not None:
                self.path = compatible

    @staticmethod
    def draft_identity(identity):
        excluded = {'validation_policy', 'validation_model', 'validation_answers', 'grounding_policy'}
        result = {key: value for key, value in identity.items() if key not in excluded}
        if identity.get('purpose') == 'cross-document-consistency':
            # The original native request STILL contains its revision. Only
            # this provenance value is masked in the lookup key. read() checks
            # the original full request byte-for-byte against its receipt.
            request = identity['request']
            user = json.loads(request['user'])
            revision = user.get('source_commit')
            if not isinstance(revision, str) or not revision or revision != identity.get('source_commit'):
                raise ValueError('Contract checkpoint revision is not bound to its native request')
            literal = json.dumps(user, ensure_ascii=False, separators=(',', ':'))
            if literal != request['user']:
                raise ValueError('Contract checkpoint requires the canonical literal native request')
            user['source_commit'] = '@source-revision'
            result.pop('source_commit')
            result['request'] = {**request, 'user': json.dumps(user, ensure_ascii=False, separators=(',', ':'))}
        return result

    @classmethod
    def compatible_identity(cls, identity):
        result = cls.draft_identity(identity)
        if isinstance(result.get('topic'), dict):
            result['topic'] = {key: value for key, value in result['topic'].items() if key != 'title'}
            if isinstance(result['topic'].get('answer_contract'), dict):
                result['topic']['answer_contract'] = {key: value for key, value in result['topic']['answer_contract'].items()
                                                       if key != 'reject_patterns'}
        # Actual system/user/schema and execution identity must STILL match.
        # Generation also retains its source revision. The contract-only
        # revision provenance exception is defined in draft_identity above.
        return result

    def _records(self, paths):
        rows = []
        for name in paths:
            path = contained_path(self.calls, name)
            record = load_record(path, root=self.calls)
            verify_cli_receipt(record.request, record.raw, record.receipt, self.calls, self.cfg.agent)
            arguments = record.receipt['provider'].get('arguments')
            # A historical receipt without actual CLI arguments is insufficient
            # for this optimization; ordinary manuscript provenance is separate.
            from .cli_agent import arguments as invocation_arguments
            # Validating an archived call does not execute its historical binary.
            # Keep the exact configured prefix arguments without resolving PATH.
            expected = self.cfg.agent.command[1:] + invocation_arguments(self.cfg.agent, record.request['response_schema'])
            if arguments != expected:
                raise ValueError('CLI checkpoint arguments mismatch')
            rows.append(record)
        return rows

    def read(self):
        if not self.path.exists():
            self._observe_read(None)
            return None
        try:
            reject_symlinks(self.path)
            data = load_json(self.path)
            payload = data['payload']
            if (data['sha256'] != checksum(payload)
                    or checksum(self.compatible_identity(payload['identity'])) != checksum(self.compatible_identity(self.identity))
                    or not isinstance(payload['receipts'], list) or not payload['receipts']):
                raise ValueError('checkpoint identity or checksum mismatch')
            records = self._records(payload['receipts'])
            contract = self.identity.get('purpose') == 'cross-document-consistency'
            request = payload['identity']['request'] if contract else self.identity['request']
            if not any(row.raw == payload['raw'] and row.request['system'] == request['system']
                       and (row.request['user'] == request['user'] if contract
                            else same_request_context(request['user'], row.request['user']))
                       and row.request.get('response_schema') == request['response_schema'] for row in records):
                raise ValueError('validated response has no completed CLI receipt')
            cached = payload, Reviewer(records)
            self._observe_read(cached)
            return cached
        except (ValueError, OSError, KeyError, TypeError) as exc:
            raise ValueError(f'CLI checkpoint is damaged; previous output preserved: {self.path}: {exc}') from exc

    def explain(self, cached=None):
        """Describe a verified hit or comparable misses, without changing read()."""
        from .reuse_decision import explain
        if cached is not None:
            return explain(self.identity, [(self.path, cached[0])], verified=True)
        try:
            return self._explain_comparisons()
        except InputChanged:
            raise  # Input mutation is a real integrity failure, not a diagnostic.
        except (ValueError, TypeError, KeyError, AttributeError, OSError) as exc:
            result = explain(self.identity)
            result['reason_codes'].append('diagnostic-unavailable-current-gates-required')
            result['diagnostic_error'] = type(exc).__name__
            return result

    def _explain_comparisons(self):
        from .reuse_decision import explain, scope
        unit = self.comparison_scope or scope(self.identity)
        if unit is None or not self.path.parent.exists():
            return explain(self.identity)
        directory = reject_symlinks(self.path.parent).resolve()
        inputs = current()
        unavailable = []
        # Reuse ONLY inputs that the existing compatibility lookup already read.
        # Diagnostics must not enlist an unrelated archive in stage validation.
        rows = (inputs.values.get(('checkpoint-diagnostic-inputs', directory), [])
                if inputs is not None else self._diagnostic_records)
        if rows is None:
            rows = []
            for path in sorted(directory.glob('*.json')):
                try:
                    reject_symlinks(path)
                    # Standalone, non-authorizing comparison snapshot. Never
                    # use the staged loader or feed this into read()/reuse.
                    data = json.loads(path.read_bytes())
                    payload = data['payload']
                    if data['sha256'] != checksum(payload):
                        raise ValueError('checksum mismatch')
                    rows.append((path,payload))
                except (ValueError, TypeError, KeyError, AttributeError, OSError):
                    unavailable.append(path.name)
        candidates = []
        for path, payload in rows:
            try:
                if (not isinstance(payload.get('identity'), dict)
                        or not isinstance(payload.get('receipts'), list)
                        or any(not isinstance(name,str) for name in payload['receipts'])):
                    raise ValueError('comparison metadata unavailable')
                candidate_scope = payload.get('comparison_scope') or scope(payload['identity'])
                if candidate_scope is not None and tuple(candidate_scope) == tuple(unit):
                    candidates.append((path,payload))
            except (ValueError, TypeError, KeyError, AttributeError):
                unavailable.append(path.name)
        result = explain(self.identity, candidates)
        if unavailable:
            result['unavailable_comparisons'] = unavailable
        return result

    def _observe_read(self, cached):
        # Observe the receipt boundary without changing consistency's semantic
        # policy or wire payload. Its existing validator/status still decides
        # success. This hook neither authorizes a hit nor catches read failures.
        if self.identity.get('purpose') != 'cross-document-consistency':
            return
        from .generation_run import observed
        execution = observed()
        if execution is not None and execution.current is not None:
            key = execution.report.get('current_task')
            if key:
                self._observed_explanation = self.explain(cached)
                execution.decision(key, dict(action='revalidate-review' if cached else 'review-new',
                    stage='before-work', resolve_on_status=True, **self._observed_explanation,
                    receipts=cached[0]['receipts'] if cached else []))

    def write(self, raw, statements, capture):
        if not capture.receipts:
            # A custom ChatPort without an archive is allowed, but cannot certify
            # a durable checkpoint as a real CLI call.
            return
        try:
            paths = [path.resolve().relative_to(self.calls.resolve()).as_posix() for path in capture.receipts]
            self._records(paths)
            payload = dict(identity=self.identity, raw=raw, statements=statements, receipts=paths)
            if self.comparison_scope is not None:
                payload['comparison_scope'] = list(self.comparison_scope)
            data = dict(schema=1, payload=payload, sha256=checksum(payload))
            if current() is not None:
                current().verify()
            save(self.canonical_path, data, newline='\n')
            if current() is not None:
                current().produced(self.canonical_path, (json.dumps(data, ensure_ascii=False, indent=2)+'\n').encode())
            self.path = self.canonical_path
            directory = self.path.parent.resolve()
            indexes = current().values.get(('checkpoint-indexes',), {}) if current() is not None else {}
            if directory in indexes:
                indexes[directory][checksum(self.compatible_identity(self.identity))] = self.path
            if self.identity.get('purpose') == 'cross-document-consistency':
                from .generation_run import observed
                execution = observed()
                key = execution.report.get('current_task') if execution is not None else None
                if key:
                    execution.decision(key, dict(action='review-new', stage='validated',
                        **getattr(self, '_observed_explanation', self.explain((payload, None))),
                        receipts=paths, current_receipts_verified=True))
        except (ValueError, OSError) as exc:
            raise AgentError(f'CLI checkpoint persistence failed; previous output preserved: {exc}') from exc


class Reviewer:
    def __init__(self, records):
        self.records = {canonical_request_hash(row.request): row.raw for row in records}

    def chat(self, system, user, **kwargs):
        key = canonical_request_hash(dict(system=system, user=user, response_schema=kwargs.get('response_schema')))
        if key not in self.records:
            raise ValueError('CLI checkpoint lacks the exact current grounding review receipt')
        return self.records[key]
