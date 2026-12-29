"""Focused binary-format regression test; uses temporary project-local files."""
import tempfile
import sys
from pathlib import Path
from wig_inspect import inspect
from wig_write import build
from copy import deepcopy

root = Path(__file__).resolve().parents[1]
tmp = root/'art/build/head-v250'
tmp.mkdir(parents=True, exist_ok=True)
document = {
    'root': 'root',
    'groups': [{'name': 'wig_mustache', 'strands': [{
        'name': 'hair_0000', 'uv': (0.25, 0.75), 'bones': ['head', 'jaw'],
        'points': [
            {'position': (1, 2, 3), 'weights': {'head': 1.0}},
            {'position': (2, 3, 4), 'weights': {'head': 0.25, 'jaw': 0.75}},
        ],
    }]}],
}
with tempfile.TemporaryDirectory(dir=tmp) as directory:
    path = Path(directory)/'nonzero_uv.wig'
    data = build(document)
    path.write_bytes(data)
    parsed = inspect(path)
    group = parsed['groups'][0]
    assert parsed['bytes_consumed'] == len(data)
    assert group['uv_pairs'] == {'(0.25, 0.75)': 1}
    assert group['bone_count_histogram'] == {2: 1}
    assert group['point_count_histogram'] == {2: 1}
    assert group['max_weight_sum_error'] < 1e-6
    # Vanilla uses more than eight palette bones, while each point has eight
    # index/weight slots. A high index exercises that distinction.
    extended = deepcopy(document)
    strand = extended['groups'][0]['strands'][0]
    strand['bones'] = [f'bone_{i}' for i in range(15)]
    strand['points'] = [
        {'position': (0, 0, 0), 'weights': {'bone_14': 1.0}},
        {'position': (1, 0, 0), 'weights': {f'bone_{i}': 0.125 for i in range(8)}},
    ]
    path = Path(directory)/'wide_palette.wig'
    path.write_bytes(build(extended))
    parsed = inspect(path)
    assert parsed['groups'][0]['bone_count_histogram'] == {15: 1}
    assert parsed['groups'][0]['max_weight_sum_error'] < 1e-6
    if '--sdk-fixture' in sys.argv:
        (tmp/'wig-sdk-wide-palette.wig').write_bytes(path.read_bytes())
    strand['points'][0]['weights'] = {f'bone_{i}': 1/9 for i in range(9)}
    try:
        build(extended)
        raise AssertionError('nine point weights must be rejected')
    except ValueError as exc:
        assert str(exc) == 'too many influences'
print('WIG binary round-trip OK (UV, 15-bone palette, maximum eight point weights)')
