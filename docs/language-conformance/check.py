"""Check inventory references, never infer compiler results."""
import re
import sys
from collections import Counter
from pathlib import Path


STAGES = {
    'lex': 'Lexer/src/flat/lexer',
    'parse': 'Parser/src/flat/parser/flat',
    'parser-core': 'Parser-Core/src/flat/parser',
    'index': 'Declaration-Index/src/flat/semantic/declarations',
    'bind': 'Name-Binding/src/flat/semantic/binding',
    'type': 'Type-System/src/flat/semantic/types',
    'ir': 'Bound-IR/src/flat/bound',
    'emit': 'ES6-Bound-Writer/src/flat/writer/es6/bound',
    'node': 'ES6-Bound-Writer/src/flat/writer/es6/bound',
    'driver': 'Compiler/src/flat/compiler',
}
TEST = re.compile(r'^    (?:async )?test `([^`]+)`\(\) \{', re.M)


def read(path):
    if not path.is_file():
        raise ValueError(f'missing file: {path}')
    return path.read_text(encoding='utf-8')


def features(root):
    lines = iter(read(root / 'README.md').splitlines())
    for line in lines:
        if re.match(r'^\| Feature +\| Current coverage', line):
            break
    else:
        raise ValueError('missing README feature table')
    if not re.match(r'^\| -+ +\|', next(lines, '')):
        raise ValueError('missing README feature separator')
    names = []
    for line in lines:
        if not line.startswith('|'):
            break
        names.append(line.split('|')[1].strip())
    if not names or len(names) != len(set(names)):
        raise ValueError('empty or duplicate README features')
    return Counter(names)


def reference(root, key, value):
    packages = root / 'packages'
    if key == 'Java':
        source, _, method = value.partition('.')
        if not re.fullmatch(r'(?:\w+/)*\w+', source) or not method.isidentifier():
            raise ValueError('expected tree/path/Class.method')
        text = read(packages / 'Flat-Java-Compiler/src/main/flat/tree' / f'{source}.java')
        if not re.search(rf'^ +(?:public|default) [\w <>]+ {method}\(', text, re.M):
            raise ValueError('missing Java method declaration')
        return

    source, _, anchor = value.partition(': ')
    if key == 'node':
        source, _, helper = source.partition(' via ')
    if not re.fullmatch(r'(?:[\w-]+/)*\w[\w-]*', source) or not anchor.strip():
        raise ValueError('expected relative source: anchor')
    if key == 'Web':
        text = read(packages / 'Flat-Website/src/routes' / source / '+page.svelte')
        if anchor not in text:
            raise ValueError('missing documentation excerpt')
        return
    directory = STAGES[key] if key == 'parser-core' else 'Flat-' + STAGES[key]
    text = read(packages / directory / f'{source}_Test.flat')
    matches = [m for m in TEST.finditer(text) if m[1] == anchor]
    if len(matches) != 1:
        raise ValueError('expected one matching Flat test declaration')
    if key == 'node':
        body = text[matches[0].end():].split('\n    }', 1)[0]
        if helper:
            if not helper.isidentifier() or not re.search(rf'^ +(?:let \w+ = )?{helper}\(', body, re.M):
                raise ValueError('missing helper call')
            declaration = re.search(rf'^    async {helper}\([^)]*\)(?: -> ExecutionResponse)? \{{', text, re.M)
            if not declaration:
                raise ValueError('missing helper declaration')
            body = text[declaration.end():].split('\n    }', 1)[0]
        if not re.search(r'^ +(?:let \w+ = |return )?System\.execute\(\s*\["node",', body, re.M):
            raise ValueError('missing Node invocation')


def check(root, markdown):
    expected = features(root)
    mapped = Counter()
    families = set()
    sections = re.split(r'^## ', markdown, flags=re.M)[1:]
    for section in sections:
        title, _, body = section.partition('\n')
        if not title.strip() or title in families:
            raise ValueError(f'empty or duplicate family: {title}')
        families.add(title)
        keys = set()
        for line in body.splitlines():
            if not line.strip():
                continue
            field, _, value = line.partition(': ')
            key = field[2:]
            if not field.startswith('- ') or not value.strip():
                raise ValueError(f'{title}: malformed row: {line}')
            keys.add(key)
            if key == 'README':
                mapped[value] += 1
            elif key in STAGES or key in ('Web', 'Java'):
                try:
                    reference(root, key, value)
                except ValueError as error:
                    raise ValueError(f'{title}: {line}: {error}') from error
            elif key not in ('Open', 'Gap'):
                raise ValueError(f'{title}: unknown field: {key}')
        if not {'Java', 'Open'} <= keys:
            raise ValueError(f'{title}: require Java and Open')
        if bool(keys.intersection(STAGES)) == ('Gap' in keys):
            raise ValueError(f'{title}: provide Flat tests or an explicit Gap, not both')
    if mapped != expected:
        raise ValueError(f'README missing: {expected - mapped}; extra: {mapped - expected}')
    return len(families), len(mapped)


if __name__ == '__main__':
    here = Path(__file__).resolve().parent
    try:
        families, rows = check(here.parents[1], read(here.with_suffix('.md')))
    except (ValueError, OSError) as error:
        sys.exit(str(error))
    print(f'Checked references for {families} families and {rows} README rows; no compiler runs.')
