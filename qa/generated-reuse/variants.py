"""Frozen native artifact identity controls. No candidate source dependence.
All original files remain untouched. Use graph-v1 and exact source root.
"""
def variants(source):
    import re
    live,n=re.subn(r'\bfn\s+main\s*\(', 'fn original_entry_artifact_identity(', source, count=1)
    assert n==1
    live+='\nfn main()->i64{return original_entry_artifact_identity()+1;}\n'
    # Real edit classes: comment, whitespace formatting, new unused utility,
    # changed implementation of that unreferenced utility, then a real live edit.
    return {
        'original':source,
        'comment':'// Updated developer documentation; no execution change.\n'+source,
        'whitespace':'\n\n'+source+'\n\n',
        'add_dead':source+'\nfn auxiliary_report_probe_unused(x:i64)->i64{return x+19;}\n',
        'edit_dead':source+'\nfn auxiliary_report_probe_unused(x:i64)->i64{return x+37;}\n',
        'live_change':live,
        'invalid_dead':source+'\nfn auxiliary_report_probe_unused(x:i64)->i64{return "not an integer";}\n',
    }
# Root controls: exact source identity must not match after edits; generated
# C digest may match only after fresh successful emission. Invalid dead helper
# must still fail semantic validation. Add live observable edit separately.
