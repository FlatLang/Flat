#!/usr/bin/env python3
"""Inventory tracked Flat manifests without installing or executing packages."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / 'docs/dogfood-ecosystem-inventory.md'
REQUIRED = {'Airship', 'Flat-Project-Loading', 'Flat-Parser', 'Flat-Name-Binding',
            'Flat-Bound-IR', 'Flat-ES6-Bound-Writer', 'Flat-Compiler', 'FuCli'}
MAVEN = {'Flat', 'Flat-Java-Compiler', 'Flat-ES6', 'Flat-JS', 'Flat-Java'}
BUILD_ONLY = {'MySQL', 'Svg', 'Standard-Library'}


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'duplicate manifest key: {key}')
        result[key] = value
    return result


def dependency(url):
    match = re.fullmatch(r'(?:https://github\.com/|git@github\.com:|github:)FlatLang/([\w-]+)(?:\.git)?', url)
    if not match:
        raise ValueError(f'unrecognized dependency: {url}')
    return match[1]


def classify(root, name, data, files):
    package = f'packages/{name}'
    sources = data.get('sources', {})
    test = sources.get('test', {})
    if name in MAVEN:
        pom = f'{package}/pom.xml'
        if pom not in files or test or data['scripts']['build'] != [['mvn', 'install']]:
            raise ValueError('review legacy build')
        return 'legacy-maven', ['mvn', '-f', pom, 'install'], None, None

    airship = ['airship', '--use-links', '-f', package]
    flags = ['--flatc-runtime', 'flat', '-t', 'es6']
    if name in BUILD_ONLY:
        if test.get('mainClass') or not any(f.startswith(f'{package}/src/') and f.endswith('.flat') for f in files):
            raise ValueError('review build-only disposition')
        return 'build-only', airship + ['install'] + flags, None, None

    stability = name == 'Stability-Test'
    if not stability and sources.get('main', {}).get('source') != 'src':
        raise ValueError('review main source')
    main = test.get('mainClass')
    pattern = 'src' if stability else 'src/**/*_Test*.flat'
    matches = [f for f in files if f.startswith(f'{package}/src/') and f.endswith(f'/{main}.flat')]
    if (not main or test.get('source') != pattern or len(matches) != 1
            or not stability and '_Test' not in Path(matches[0]).name
            or not re.search(r'(?m)^\s*public static (?:async )?main\(', (root / matches[0]).read_text())):
        raise ValueError(f'missing or ambiguous tracked test entrypoint: {main}')
    if stability:
        flags += ['--runtime', 'node']
    run = airship + ['run', 'test']
    if stability:
        run += ['--target', 'es6']
    return ('stability' if stability else 'suite'), airship + ['install', 'test'] + flags, run, matches[0]


def closure(rows, name):
    # Test dependencies belong only to the selected root, not its providers.
    deps = rows[name]['dependencies']
    pending = list(deps.get('main', []))
    if rows[name]['run']:
        pending.extend(deps['test'])
    reached = {name}
    while pending:
        provider = pending.pop()
        if provider not in reached:
            reached.add(provider)
            pending.extend(rows[provider]['dependencies'].get('main', []))
    return sorted(reached - {name})


def inventory(root):
    tracked = subprocess.check_output(['git', 'ls-files', '-z', '--', 'packages'], cwd=root)
    files = set(tracked.decode().split('\0'))
    manifests = sorted(f for f in files if re.fullmatch(r'packages/[^/]+/flat\.json', f))
    overlays_by_package = {}
    for f in sorted(files):
        if re.fullmatch(r'packages/[^/]+/flat\.[^/]+\.json', f):
            overlays_by_package.setdefault(f.split('/')[1], []).append(f)
    rows = {}
    for path in manifests:
        name = path.split('/')[1]
        try:
            data = json.loads((root / path).read_text(encoding='utf-8'), object_pairs_hook=unique)
            kind, build, run, entry = classify(root, name, data, files)
            overlays = {Path(f).name: json.loads((root / f).read_text(encoding='utf-8'), object_pairs_hook=unique)
                        for f in overlays_by_package.get(name, [])}
            script = None
            if run:
                for layer in (data, overlays.get('flat.js.json', {}), overlays.get('flat.es6.json', {})):
                    script = layer.get('scripts', {}).get('test', script)
                if script != ('node dist/test.js' if name == 'Airship' else 'node dist/es6/test.js'):
                    raise ValueError(f'review ES6 test script: {script}')
                if name == 'Datastruct':
                    run += ['-t', 'es6']
            deps = {}
            for source, spec in data.get('sources', {}).items():
                refs = spec.get('dependencies', {})
                if any(ref != 'master' for ref in refs.values()):
                    raise ValueError(f'review dependency refs in {source}')
                deps[source] = sorted(map(dependency, refs))
            rows[name] = dict(manifest=path, name=data['name'], disposition=kind,
                              entrypoint=entry, build=build, run=run, dependencies=deps,
                              sources=data.get('sources', {}), overlays=overlays, script=script)
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            raise ValueError(f'{path}: {error}') from error
    for name, row in rows.items():
        for source, targets in row['dependencies'].items():
            missing = set(targets) - rows.keys()
            if missing:
                raise ValueError(f'{name}:{source}: missing workspace providers: {sorted(missing)}')
    providers = set()
    for name, row in rows.items():
        row['closure'] = closure(rows, name)
        if name in REQUIRED:
            providers.update(row['closure'])
    for name, row in rows.items():
        row['ordinary'] = 'required' if name in REQUIRED else 'provider' if name in providers else 'outside'
    return rows


def render(rows):
    counts = Counter(row['disposition'] for row in rows.values())
    edges = sum(len(targets) for row in rows.values() for targets in row['dependencies'].values())
    lines = ['# Flat ecosystem inventory', '',
             'Generated by `tools/dogfood_ecosystem.py --write`. See [dispositions and commands](dogfood-ecosystem.md).', '',
             f'{len(rows)} manifests; {edges} direct declarations (all `master`). ' +
             ', '.join(f'{count} {kind}' for kind, count in sorted(counts.items())) + '.', '',
             '| Package | Disposition | Ordinary | Test entrypoint | Direct providers by source (nonempty) |',
             '| --- | --- | --- | --- | --- |']
    for name, row in rows.items():
        entry = row['entrypoint']
        target = f'[{Path(entry).stem}](../{entry})' if entry else '—'
        deps = '<br>'.join(f'`{s}`: {", ".join(ds)}' for s, ds in sorted(row['dependencies'].items()) if ds)
        lines.append(f"| [{name}](../{row['manifest']}) | {row['disposition']} | {row['ordinary']} | {target} | {deps or '—'} |")
    lines += ['', '## Additional dependencies declared in target overlays', '',
              '| Package | Overlay | Source | Declaration | Ref |', '| --- | --- | --- | --- | --- |']
    for name, row in rows.items():
        for filename, overlay in row['overlays'].items():
            for source, spec in sorted(overlay.get('sources', {}).items()):
                for url, ref in sorted(spec.get('dependencies', {}).items()):
                    lines.append(f'| {name} | [{filename}](../packages/{name}/{filename}) | {source} | `{url}` | `{ref}` |')
    return '\n'.join(lines) + '\n'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--check', action='store_true', help='fail on stale Markdown')
    mode.add_argument('--write', action='store_true', help='refresh Markdown instead of printing JSON')
    args = parser.parse_args()
    rows = inventory(ROOT)
    if args.check:
        if REPORT.read_bytes() != render(rows).encode():
            parser.error('stale inventory; review changes and regenerate with --write')
    elif args.write:
        REPORT.write_bytes(render(rows).encode())
    else:
        print(json.dumps(rows, indent=2, sort_keys=True))
