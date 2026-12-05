import ast
from pathlib import Path

def test_sources_compile_and_no_requests():
    for folder in ('utils','commands'):
        for p in Path(folder).glob('*.py'):
            source = p.read_text(encoding="utf-8")
            ast.parse(source)
            assert 'requests.get(' not in source
