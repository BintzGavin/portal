"""Native syntax check plus optional GCC dependency receipt.

Call the observer only after a successful *actual* native check. The observer
runs inside the generated source's temporary directory lifetime. Receipt
collection is opt-in; the ordinary compiler invocation remains unchanged.
"""
import subprocess

def run_check(command, generated, observe=None):
    if hasattr(observe, 'check_syntax'):
        return observe.check_syntax(command, generated)
    plain = [*command, '-fsyntax-only']
    if observe is None or command[0] != 'gcc':
        return subprocess.run(plain, check=True)
    depfile = generated.with_name('program-deps.d')
    decorated = [*plain, '-MD', '-MF', str(depfile), '-MT', 'lt_dependency_graph']
    try:
        result = subprocess.run(decorated, check=True)
    except subprocess.CalledProcessError as failure:
        # Keep the ordinary command in the compiler's failure diagnostic.
        raise subprocess.CalledProcessError(failure.returncode, plain,
                                            output=failure.output,
                                            stderr=failure.stderr) from failure
    observe(depfile, generated)
    return result
