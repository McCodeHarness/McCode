"""Application-level path remapping for one Harness² trial workspace.

This module makes benign absolute references to the user's project resolve to
the private trial copy. It is not an OS sandbox: code running in terminal or
Python still executes with host filesystem permissions and can escape if it
constructs or discovers paths indirectly.
"""
import os,re
_BS=chr(92)
from pathlib import Path


def _coerce_path(value):
    text=str(value)
    if os.name=='nt':
        # Agents often copy MSYS/Git-Bash paths such as /a/project/file.
        # Windows Python treats those as rooted-without-drive, so convert the
        # single-drive-letter form explicitly. /tmp is deliberately untouched.
        match=re.match(r'^/([A-Za-z])(?:/|$)',text)
        if match:
            rest=text[2:].lstrip('/')
            text=match.group(1).upper()+':/'+rest
    return Path(text)


def _canonical(path):
    return Path(os.path.realpath(os.path.abspath(str(path))))


def _relative_within(path,root):
    try:rel=os.path.relpath(str(_canonical(path)),str(_canonical(root)))
    except (OSError,ValueError):return None
    if rel=='.':return ''
    if rel=='..' or rel.startswith('..'+os.sep) or os.path.isabs(rel):return None
    return rel


def _trim_root_text(value):
    text=str(value).strip()
    while len(text)>3 and text.endswith((_BS,'/')):text=text[:-1]
    return text


class TrialIsolation:
    """Path policy for one private trial tree."""

    def __init__(self,source_workspace,trial_workspace):
        self.source_raw=_trim_root_text(source_workspace)
        self.source_root=_canonical(_coerce_path(source_workspace))
        self.trial_root=_canonical(_coerce_path(trial_workspace))

    @classmethod
    def for_config(cls,cfg):
        if not cfg.get('_h2_trial') or not cfg.get('_h2_source_workspace'):
            return None
        return cls(cfg['_h2_source_workspace'],cfg['workspace'])

    def _inside_source(self,path):
        return _relative_within(path,self.source_root)

    def _inside_trial(self,path):
        return _relative_within(path,self.trial_root)

    def path(self,value,*,write=False):
        """Map a user/tool path. Source-root absolute paths become trial paths.

        Writes through McCode's file tools are confined to the trial tree. Reads
        of unrelated absolute paths remain allowed because the trial may need
        system/toolchain files, but write/edit operations reject them.
        """
        if value is None or not str(value).strip():raise ValueError('path must be non-empty')
        original=_coerce_path(value)
        if original.is_absolute():
            source_rel=self._inside_source(original)
            if source_rel is not None:return self.trial_root/source_rel if source_rel else self.trial_root
            trial_rel=self._inside_trial(original)
            if trial_rel is not None:return self.trial_root/trial_rel if trial_rel else self.trial_root
            if write:
                raise ValueError('Harness² trial file writes are confined to the trial workspace; '
                                 'use the copied project path or a workspace-relative path')
            return original
        candidate=self.trial_root/original
        rel=self._inside_trial(candidate)
        if rel is None:raise ValueError('Harness² trial paths may not escape the trial workspace')
        return self.trial_root/rel if rel else self.trial_root

    def relative_path(self,value,*,write=False):
        mapped=self.path(value,write=write)
        rel=self._inside_trial(mapped)
        if rel is None:raise ValueError('path is outside the Harness² trial workspace')
        return rel or '.'

    def cwd(self,value=None):
        """Map a command working directory and require it to stay in the trial."""
        if value is None or not str(value).strip():return self.trial_root
        mapped=self.path(value)
        rel=self._inside_trial(mapped)
        if rel is None:
            raise ValueError('Harness² trial commands must run inside the trial workspace')
        return self.trial_root/rel if rel else self.trial_root

    def _root_variants(self):
        canonical=_trim_root_text(self.source_root)
        forward=canonical.replace(_BS,'/')
        variants={self.source_raw,canonical,forward}
        if os.name=='nt':
            variants.add(canonical.replace(_BS,_BS+_BS))
            match=re.match(r'^([A-Za-z]):/(.*)$',forward)
            if match:variants.add('/'+match.group(1).lower()+('/'+match.group(2) if match.group(2) else ''))
        return sorted((_trim_root_text(v) for v in variants if _trim_root_text(v)),key=len,reverse=True)

    def rewrite_text(self,text):
        """Best-effort rewriting of explicit source-root mentions in user/code text.

        This is deliberately only a convenience layer for cooperative agents.
        It is not complete lexical analysis and must never be represented as an
        adversarial filesystem boundary.
        """
        if not isinstance(text,str) or not text:return text
        variants=self._root_variants()
        if not variants:return text
        # Do not rewrite a sibling prefix such as project-old or project2. A
        # match must end at a path separator, whitespace, quote, punctuation,
        # or the end of the string.
        separators='['+_BS+_BS+'/]'
        boundary='(?=$|'+separators+'|'+_BS+'s|['+re.escape('"`\'.,;:!?()[]{}<>')+'])'
        pattern=re.compile('(?:'+'|'.join(re.escape(v) for v in variants)+')'+boundary,
                           re.IGNORECASE if os.name=='nt' else 0)
        replacement=self.trial_root.as_posix()
        return pattern.sub(replacement,text)
