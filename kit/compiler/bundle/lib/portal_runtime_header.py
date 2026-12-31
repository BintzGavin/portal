"""Optional session-private GCC precompiled header for native syntax checks only."""
from pathlib import Path
import subprocess
import tempfile
from portal_check_cache import dependencies, statkey


class RuntimeHeader:
    def __init__(self, core, epoch):
        self.tmp = tempfile.TemporaryDirectory(prefix='portal-check-')
        self.directory = Path(self.tmp.name)
        self.artifact = self.directory/'runtime.h.gch'
        self.flags = ['gcc', '-std=c11', '-Werror=return-type',
                      '-Werror=implicit-function-declaration', '-I', str(core)]
        self.enabled = False
        if 'linux-gnu' not in epoch.target:
            return
        header = core/'runtime.h'
        depfile = self.directory/'deps'
        def compile_header(flags):
            subprocess.run(self.flags + ['-x','c-header',str(header),'-MT','lt_dependency_graph',
                                         '-MF',str(depfile),*flags], capture_output=True,
                           check=True, timeout=15)
            return dependencies(depfile, header)
        try:
            deps = compile_header(['-M'])
            if not deps:
                return
            files = [header, *map(Path, deps)]
            # Include directories detect new shadowing headers. Epoch also
            # protects driver, SDK, search path, Python and environment.
            self.guard = {p:statkey(p) for p in {*files, *(p.parent for p in files)}}
            actual = compile_header(['-MD','-o',str(self.artifact)])
            if actual != deps or not epoch.stable():
                return
            self.guard[self.artifact] = statkey(self.artifact)
            self.guard[self.directory] = statkey(self.directory)
            self.enabled = self.unchanged()
        except (OSError, ValueError, subprocess.SubprocessError):
            pass

    def unchanged(self):
        try:
            return all(statkey(p) == stamp for p, stamp in self.guard.items())
        except OSError:
            return False

    def check_syntax(self, command, generated):
        # Only match the exact driver invocation and the default macro set.
        plain = [*command,'-fsyntax-only']
        if self.enabled and command == [*self.flags,str(generated)] and self.unchanged():
            with generated.open('rb') as f:
                eligible = f.readline() == b'#include "runtime.h"\n'
            if eligible:
                try:
                    attempt = subprocess.run([*command[:-3],'-I',str(self.directory),
                                              *command[-3:],'-Werror=invalid-pch','-fsyntax-only'],
                                             capture_output=True, timeout=15)
                    if not attempt.returncode and not attempt.stderr and self.unchanged():
                        return attempt
                except (OSError,subprocess.SubprocessError):
                    pass
        return subprocess.run(plain, check=True)
