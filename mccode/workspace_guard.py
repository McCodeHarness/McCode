"""Read-only workspace classification for the chat task safety checkpoint."""
from pathlib import Path
import re

BUILD_DIRS={'backup','release','releases','dist','build','builds','exe-stage',
            'exe-release','compile-cache','artifacts','out','target'}
SOURCE_DIRS={'src','source','app','lib','mccode','web','tests','test','server','scripts'}
SOURCE_MANIFESTS={'pyproject.toml','requirements.txt','setup.py','pipfile',
                  'environment.yml','package.json','tsconfig.json','bun.lockb',
                  'pnpm-lock.yaml','pubspec.yaml','cargo.toml','go.mod','pom.xml',
                  'build.gradle','build.gradle.kts','package.swift','gemfile'}
SOURCE_EXTENSIONS=re.compile(r'\.(?:py|pyw|js|jsx|ts|tsx|mjs|cjs|html|css|scss|dart|rs|go|java|kt|kts|cs|fs|swift|rb|php|vue|svelte)$',re.I)


def _inventory(folder):
    try:
        entries=list(folder.iterdir())[:1000]
    except OSError:
        return None
    dirs=[entry for entry in entries if entry.is_dir() and not entry.name.startswith('.')]
    files=[entry for entry in entries if entry.is_file()]
    names={entry.name.lower() for entry in entries}
    source_dirs=sum(entry.name.lower() in SOURCE_DIRS for entry in dirs)
    source_files=sum(bool(SOURCE_EXTENSIONS.search(entry.name)) for entry in files)
    manifests=bool(names & SOURCE_MANIFESTS) or any(name.endswith(('.sln','.csproj')) for name in names)
    return {'entries':entries,'dirs':dirs,'files':files,'names':names,
            'source_dirs':source_dirs,'source_files':source_files,
            'is_source':bool(manifests or source_dirs or source_files)}


def inspect(path):
    """Return the workspace kind and a sibling source candidate, if verified."""
    folder=Path(path or '')
    inventory=_inventory(folder)
    result={'path':str(folder),'kind':'unknown','paired_source':None}
    if inventory is None:return result
    dirs=inventory['dirs'];files=inventory['files'];names=inventory['names']
    build_folders=sum(entry.name.lower() in BUILD_DIRS for entry in dirs)
    build_output=(len(files)<=4 and build_folders>=2 and
                  inventory['source_files']==0 and inventory['source_dirs']==0 and
                  not (names & SOURCE_MANIFESTS))
    result['kind']='build-output' if build_output else ('source' if inventory['is_source'] else 'unknown')
    if not build_output:return result
    leaf=folder.name
    source_name=re.sub(r'(?:[-_.\s]+build(?:[-_.\s]+fast)?|[-_.\s]+(?:dist|release|artifacts?|output))$','',leaf,flags=re.I).strip()
    if not source_name or source_name.lower()==leaf.lower():return result
    try:
        candidate=next((child for child in folder.parent.iterdir()
                        if child.is_dir() and child.name.lower()==source_name.lower()),None)
    except OSError:
        candidate=None
    if candidate:
        source=_inventory(candidate)
        if source and source['is_source']:
            result['paired_source']={'path':str(candidate),'name':candidate.name}
    return result
