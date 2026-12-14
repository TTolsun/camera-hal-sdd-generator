"""Execution observation above the independent input/configuration layer."""
from contextlib import nullcontext
from functools import partial, wraps

from .generation_run import observe, observed
from .validation_stage import staged as input_stage


def staged(function=None, *, owns_execution=False):
    if function is None:
        return partial(staged, owns_execution=owns_execution)

    @wraps(function)
    def verify_operation(*args, **kwargs):
        result = function(*args, **kwargs)
        execution = observed()
        if execution is not None and execution.publication_contract is not None:
            from .validation_stage import current
            # Keep existing transactional site rollback available until the
            # outer operation accepts its own input/head boundary as well.
            for undo in current().rollbacks:
                if undo not in execution.publication_contract.rollbacks:
                    execution.publication_contract.rollbacks.append(undo)
            execution.publication_contract.verify()
        return result
    checked = input_stage(verify_operation)
    @wraps(function)
    def wrapped(cfg, *args, **kwargs):
        # Audit owns an Execution with its explicitly independent review agent.
        model = args[0] if args and hasattr(args[0], 'evidence') else None
        observation = nullcontext() if owns_execution else observe(cfg, function.__name__, model)
        with observation:
            return checked(cfg, *args, **kwargs)
    return wrapped
