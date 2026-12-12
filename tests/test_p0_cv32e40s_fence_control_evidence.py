"""Pure review of the pinned one-line CV32E40S fence control."""

import gzip
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import p0_cv32e40s_fence_control as control  # noqa: E402


def load(name: str) -> dict:
    return json.loads(gzip.decompress((ROOT / 'docs' / name).read_bytes()))


def test_one_line_control_and_saved_outcome() -> None:
    report = load('p0a-cv32e40s-fence-control-checkpoint.json.gz')
    baseline = load('p0a-cv32e40s-passive-rvfi-checkpoint.json.gz')
    post = load('p0a-cv32e40s-passive-rvfi-post-write-checkpoint.json.gz')
    _, b_wrapper, c_wrapper, d_wrapper, image, top, cpp, _, files, includes, line, _, _ = control.derive()

    assert report['status'] == 'captured'
    assert report['script_sha256'] == control.passive.sha(Path(control.__file__).read_bytes())
    assert report['wrapper']['changed_line_1based'] == line == 264
    assert report['wrapper']['before'].strip() == '.fencei_flush_ack_i  (0),'
    assert report['wrapper']['after'].strip() == ".fencei_flush_ack_i  (1'b1),"
    assert report['wrapper']['B_sha256'] == control.passive.sha(b_wrapper)
    assert report['wrapper']['C_sha256'] == control.passive.sha(c_wrapper)
    assert report['wrapper']['D_sha256'] == control.passive.sha(d_wrapper)
    assert report['image_sha256'] == control.passive.sha(image)
    assert report['private_top_sha256'] == control.passive.sha(top.encode())
    assert report['private_cpp_sha256'] == control.passive.sha(cpp.encode())
    assert report['selected_files'] == files == post['selected_files']
    assert report['includes'] == includes == post['includes']

    b = baseline['variants']['B']
    c = post['variants']['C']
    d = report['D']
    assert b['status'] == 'signature_missing' and c['status'] == d['status'] == 'pass'
    assert len(b['retired']) == 2545 and len(d['retired']) == len(c['retired']) == 2982
    assert b['retired'] == d['retired'][:2545]
    assert d['retired'] == c['retired']
    assert d['retired_mem_writes'] == c['retired_mem_writes']
    assert d['terminal_bound_snapshot'] == c['terminal_bound_snapshot']
    assert d['terminal_bound_snapshot']['tohost_word'] == '00000001'
    for name in ('register_effects', 'accepted_bus_events', 'final_state'):
        assert d['prior_parser'][name] == c['prior_parser'][name]
    assert d['retired'][2545]['order'] == 2546
    assert d['retired'][2545]['pc'] == '000034fc'
    assert d['retired'][2545]['insn'] == '0000100f'
    assert report['comparison']['D_progresses_beyond_B']
    assert report['comparison']['D_retired_tohost_writes'] == [{
        'order': 2981, 'slot': 0, 'address': '00020020', 'mask': 'f', 'value': '00000001'
    }]
    assert all(command['returncode'] == 0 for command in d['commands'])
    assert d['resource_gate']['mem_available_kib'] >= 12 * 1024 * 1024
    assert d['resource_gate']['tmp_free_bytes'] >= 4 * 1024 * 1024 * 1024


def test_D_argv_matches_C_after_disposable_root_normalization() -> None:
    d = load('p0a-cv32e40s-fence-control-checkpoint.json.gz')['D']
    c = load('p0a-cv32e40s-passive-rvfi-post-write-checkpoint.json.gz')['variants']['C']

    def normalized(commands: list[dict]) -> list[list[str]]:
        root = str(Path(commands[0]['cwd']).parent)
        return [[arg.replace(root, '<work>') for arg in command['argv']] for command in commands]

    assert normalized(d['commands']) == normalized(c['commands'])
