"""Lexical leads, never assertions about dispatch or active build options."""
from collections import defaultdict
import re


_METHOD = re.compile(r'\b(\w+)::(~?\w+)\s*\([^;{}]*\)\s*(?:const\s*)?(?:noexcept\s*)?\{')
_CALL = re.compile(r'(?:->|\.|::)\s*(\w+)\s*\(|&\w+::(\w+)')
_AREAS = {
    "configuration": r"configur|validat|adjust|setformat|routing",
    "ownership": r"allocat|import|release|acquire|reuse|ownership",
    "ordering": r"queue|pending|submit|sequence|dequeue",
    "completion": r"complet|notify|callback|signall?ed|finished",
    "recovery": r"cancel|flush|abort|rollback|shutdown|stop|timeout",
    "synchronization": r"fence|mutex|lock_guard|semaphore|condition_variable",
    "control": r"delay|latency|controls?|exposure|metadata",
    "extension": r"register|factory|override|probe|match",
}


class Relations:
    def __init__(self):
        self.definitions = defaultdict(set)
        self.references = defaultdict(set)
        self.areas = defaultdict(dict)

    def add(self, path, code):
        for _, name in _METHOD.findall(code):
            self.definitions[name].add(path)
        for call, callback in _CALL.findall(code):
            self.references[call or callback].add(path)
        names = set(re.findall(r'\b[A-Za-z_]\w*', code))
        for area, pattern in _AREAS.items():
            hits = sorted(n for n in names if re.search(pattern, n, re.I))
            if hits:
                self.areas[area][path] = hits[:16]

    def links(self):
        edges = defaultdict(lambda: defaultdict(list))
        for name, targets in sorted(self.definitions.items()):
            callers = self.references.get(name, set()) - targets
            if len(targets) > 5 or len(callers) > 32:
                continue
            for src in sorted(callers):
                for dst in sorted(targets):
                    edges[src][dst].append(name)
                    edges[dst][src].append(name)
        return {p: dict(links) for p, links in edges.items()}
