"""Optional session-private GCC precompiled header for native syntax checks only."""
from pathlib import Path
import os,re,subprocess
import tempfile
from portal_check_cache import dependencies, statkey


_CONTEXT=re.compile(rb'\b__(?:BASE_FILE|INCLUDE_LEVEL|COUNTER|DATE|TIME|TIMESTAMP)__\b')
_OVERRIDE=('CPATH','C_INCLUDE_PATH','COMPILER_PATH','GCC_EXEC_PREFIX','SDKROOT','CLANG_CONFIG_FILE_SYSTEM_DIR',
           'CLANG_CONFIG_FILE_USER_DIR','DEPENDENCIES_OUTPUT','SUNPRO_DEPENDENCIES','LD_PRELOAD','LD_AUDIT',
           'GCC_COMPARE_DEBUG','LD_LIBRARY_PATH')

class RuntimeHeader:
    def __init__(self, core, epoch, header_name='runtime.h', verify_usage=False):
        if header_name not in ('runtime.h','runtime_base.h'):raise ValueError('unknown canonical runtime header')
        self.header_name=header_name
        self.verify_usage=verify_usage
        self.last_used=False
        self.tmp = tempfile.TemporaryDirectory(prefix='portal-check-')
        self.directory = Path(self.tmp.name)
        self.artifact = self.directory/(header_name+'.gch')
        self.flags = ['gcc', '-std=c11', '-Werror=return-type',
                      '-Werror=implicit-function-declaration', '-I', str(core)]
        self.enabled = False
        if 'linux-gnu' not in epoch.target:
            return
        header = core/header_name
        depfile = self.directory/'deps'
        def compile_header(flags):
            subprocess.run(self.flags + ['-x','c-header',str(header),'-MT','lt_dependency_graph',
                                         '-MF',str(depfile),*flags], capture_output=True,
                           check=True, timeout=15)
            return dependencies(depfile, header)
        try:
            if self.verify_usage:
                with epoch.gcc.open('rb') as f:
                    if f.read(4)!=b'\x7fELF' or any(os.environ.get(k) for k in _OVERRIDE):return
            deps = compile_header(['-M'])
            if not deps:
                return
            files = [header, *map(Path, deps)]
            if self.verify_usage and any(_CONTEXT.search(p.read_bytes()) for p in files):return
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

    def check_syntax(self, command, generated, fallback=None):
        self.last_used=False
        # Only match the exact driver invocation and the default macro set.
        plain = [*command,'-fsyntax-only']
        if self.enabled and command == [*self.flags,str(generated)] and self.unchanged():
            with generated.open('rb') as f:
                eligible = f.readline() == ('#include "'+self.header_name+'"\n').encode()
                if eligible and self.verify_usage:eligible=not _CONTEXT.search(f.read())
            if eligible:
                try:
                    flags=['-H'] if self.verify_usage else []
                    attempt = subprocess.run([*command[:-3],'-I',str(self.directory),
                                              *command[-3:],'-Werror=invalid-pch',*flags,'-fsyntax-only'],
                                             capture_output=True, timeout=15)
                    errors=attempt.stderr.splitlines()
                    trace=b'! '+str(self.artifact).encode()
                    verified=(errors in ([trace],[trace,b' '+str(generated).encode()])) if self.verify_usage else not errors
                    if not attempt.returncode and verified and self.unchanged():
                        self.last_used=self.verify_usage
                        return attempt
                except (OSError,subprocess.SubprocessError):
                    pass
        return fallback(command,generated) if fallback is not None else subprocess.run(plain, check=True)
