"""Frozen P2-C / M2 known-good checked-wrapper reproducibility repeat.

Runs the accepted opt-in generic typed F03x public final job exactly once from
the same pinned config/source/manifest/neutral 1.2 wrapper-generic selection
and compares the executed result against the saved accepted comparison
evidence. This is same-route deterministic generation/validation at
signature-smoke level; it is not CFG-02 historical equality, ISA correctness,
general template/adapter support, M2/P2-C/P4-C closure, or a new mandatory
gate. The saved comparison report is preserved byte-for-byte; the actual
Wrapper HEAD is recorded only as execution identity and never gated.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import p4c_f03x_typed_route_compare as accepted  # noqa: E402

REPORT = ROOT / 'docs/p2c-f03x-typed-repeat-2026-12-10.json'
SAVED_REPORT = ROOT / 'docs/p4c-f03x-typed-route-compare-2026-12-10.json'
MANIFEST = ROOT / 'tests/fixtures/f03x_typed_vhdl_binding.json'

SAVED_REPORT_SHA256 = '49cc4e3290bb44e1a2bc21f38456be6a24ef303b39c61b78ee3de119715be05f'
MANIFEST_SHA256 = '16dbc960a184aacb48f19a59bbb3ea9af80997c18fb5a78425ae782aa36c63a4'
MAIN_PY_SHA256 = '1e2eb68f80bd5532c18e5d4a83e646965fe58b6c68a05b3edf3b29038d0fecac'
ACCEPTED_WRAPPER_SHA256 = 'a7c6dec66126748d8a3a04d40edb3768ff78ac998d38037cd25f9f298a71a575'

# Exactly the accepted comparison fields of p4c_f03x_typed_route_compare;
# duration_seconds is deliberately excluded.
COMPARISON_FIELDS = ('selected_sources', 'source_libraries', 'work_library',
                     'vhdl_standard', 'flags', 'generic', 'generic_types',
                     'calls', 'validator', 'exception', 'artifact',
                     'wrapper_sha256', 'harness_generic')


class PreflightDrift(RuntimeError):
    """A pinned input drifted before the single bounded job could run."""


def digest(path: Path) -> str:
    return accepted.sha(Path(path))


def persist(report: dict) -> None:
    """Replace the evidence report atomically before entering another stage."""
    staged = REPORT.with_suffix('.json.tmp')
    staged.write_text(json.dumps(report, indent=2) + '\n')
    staged.replace(REPORT)


def gate_drifts(saved_pins: dict, live: dict) -> list[str]:
    """Pure drift gate over the acceptance-boundary pins.

    Compares live digests/revision against the saved pins for config, patch,
    overlay, manifest, main.py, source revision and the nine selected source
    bytes. The Wrapper HEAD is never part of this gate.
    """
    drifts = []
    for key in ('config', 'patch', 'overlay', 'manifest', 'main_py', 'revision'):
        if live[key] != saved_pins[key]:
            drifts.append(f'{key}: live {live[key]} != saved {saved_pins[key]}')
    saved_sources = [(item['path'], item['sha256'])
                     for item in saved_pins['selected_source_sha256']]
    live_sources = [(item['path'], item['sha256'])
                    for item in live['selected_sources']]
    if live_sources != saved_sources:
        for index, (expected, actual) in enumerate(zip(saved_sources, live_sources)):
            if expected != actual:
                drifts.append(f'selected_sources[{index}]: live {actual} != saved {expected}')
                break
        else:
            drifts.append(f'selected_sources: live count {len(live_sources)} '
                          f'!= saved count {len(saved_sources)}')
    return drifts


def collect_live(pins: dict) -> dict:
    source = Path(pins['source_path'])
    revision = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=source, check=True,
                              capture_output=True, text=True).stdout.strip()
    return {'config': digest(Path(pins['config_path'])),
            'patch': digest(Path(pins['patch_path'])),
            'overlay': digest(Path(pins['overlay_path'])),
            'manifest': digest(MANIFEST),
            'main_py': digest(ROOT / 'main.py'),
            'revision': revision,
            'selected_sources': [
                {'path': item['path'], 'sha256': digest(source / item['path'])}
                for item in pins['selected_source_sha256']]}


def preflight() -> tuple[dict, dict, dict]:
    """Gate every pinned input before any job; return (saved report, pins, live)."""
    saved_sha = digest(SAVED_REPORT)
    if saved_sha != SAVED_REPORT_SHA256:
        raise PreflightDrift(f'saved report bytes drift: {saved_sha} != {SAVED_REPORT_SHA256}')
    saved = json.loads(SAVED_REPORT.read_text())
    pins = saved['pins']
    manifest_sha = digest(MANIFEST)
    if manifest_sha != MANIFEST_SHA256:
        raise PreflightDrift(f'manifest bytes drift: {manifest_sha} != {MANIFEST_SHA256}')
    main_sha = digest(ROOT / 'main.py')
    if main_sha != MAIN_PY_SHA256:
        raise PreflightDrift(f'main.py bytes drift: {main_sha} != {MAIN_PY_SHA256}')
    if pins['manifest'] != MANIFEST_SHA256 or pins['main_py'] != MAIN_PY_SHA256:
        raise PreflightDrift('saved report internal pins disagree with the accepted pins')
    live = collect_live(pins)
    drifts = gate_drifts(pins, live)
    if drifts:
        raise PreflightDrift(f'pin drift: {drifts[0]}'
                             + (f' (+{len(drifts) - 1} more)' if len(drifts) > 1 else ''))
    from core.typed_vhdl_binding_manifest import load_typed_vhdl_binding_manifest
    identity = load_typed_vhdl_binding_manifest(MANIFEST).identity
    if ((identity.config_sha256, identity.patch_sha256, identity.overlay_sha256,
         identity.source_revision)
            != (pins['config'], pins['patch'], pins['overlay'], pins['revision'])
            or [(item.path, item.sha256) for item in identity.selected_sources]
            != [(item['path'], item['sha256']) for item in pins['selected_source_sha256']]):
        raise PreflightDrift('manifest identity no longer projects the saved pins')
    flat = json.loads(Path(pins['config_path']).read_text())
    if (len(flat['files']) != 9
            or flat['files'] != [item['path'] for item in pins['selected_source_sha256']]):
        raise PreflightDrift('flat config selected source pin drift')
    shadow = pins['neutral_shadow']
    if (shadow['source_revision'] != pins['revision']
            or shadow['source_sets']['files'] != flat['files']):
        raise PreflightDrift('saved neutral shadow no longer matches the pinned selection')
    return saved, pins, live


def prepare_private(pins: dict, private: Path) -> Path:
    """Mirror the typed job layout of p4c_f03x_typed_route_compare.main_cli."""
    config = Path(pins['config_path'])
    patch = Path(pins['patch_path'])
    flat = json.loads(config.read_text())
    cfg_dir = private / 'config' / 'cores'
    cfg_dir.mkdir(parents=True)
    shutil.copyfile(config, cfg_dir / 'F03x.json')
    link = private / 'config' / 'comments' / flat['patch']
    link.parent.mkdir(parents=True)
    link.symlink_to(patch)
    # Same json.dumps form that produced the accepted neutral_shadow_sha256.
    shadow_path = private / 'f03x_shadow.json'
    shadow_path.write_text(json.dumps(pins['neutral_shadow']))
    if digest(shadow_path) != pins['neutral_shadow_sha256']:
        raise PreflightDrift('neutral shadow digest does not reproduce the accepted '
                             + pins['neutral_shadow_sha256'])
    return cfg_dir


def canonical_snapshot(pins: dict) -> dict[str, str]:
    source = Path(pins['source_path'])
    paths = [Path(pins['config_path']), Path(pins['patch_path']),
             Path(pins['overlay_path']), MANIFEST]
    paths += [source / item['path'] for item in pins['selected_source_sha256']]
    return {str(path): digest(path) for path in paths}


def comparable(case: dict) -> dict:
    return {key: case.get(key) for key in COMPARISON_FIELDS}


def leaf_differences(left: object, right: object, prefix: str = '') -> list[dict]:
    """Element-wise localization of the accepted field comparator's verdict."""
    if isinstance(left, dict) and isinstance(right, dict):
        result = []
        for key in sorted(set(left) | set(right)):
            result += leaf_differences(left.get(key, '<absent>'),
                                       right.get(key, '<absent>'),
                                       f'{prefix}.{key}' if prefix else key)
        return result
    if isinstance(left, list) and isinstance(right, list):
        if left == right:
            return []
        result = []
        for index in range(max(len(left), len(right))):
            if index >= len(left):
                result.append({'path': f'{prefix}[{index}]',
                               'classification': accepted.classify(prefix),
                               'repeat': '<absent>', 'accepted_saved': right[index]})
            elif index >= len(right):
                result.append({'path': f'{prefix}[{index}]',
                               'classification': accepted.classify(prefix),
                               'repeat': left[index], 'accepted_saved': '<absent>'})
            else:
                result += leaf_differences(left[index], right[index],
                                           f'{prefix}[{index}]')
        return result
    if left == right:
        return []
    return [{'path': prefix, 'classification': accepted.classify(prefix),
             'repeat': left, 'accepted_saved': right}]


def repeat_success(case: dict) -> dict:
    validator = case.get('validator') or {}
    return {'artifact': case.get('artifact') is True,
            'no_exception': case.get('exception') is None,
            'validator_pass': validator.get('status') == 'pass',
            'smoke_only': validator.get('smoke_only') is True,
            'wrapper_sha256_exact': case.get('wrapper_sha256') == ACCEPTED_WRAPPER_SHA256}


def summarize_private(private: Path) -> dict:
    def listing(base: Path):
        if not base.exists():
            return None
        items = sorted(str(path.relative_to(base)) for path in base.rglob('*'))
        return {'count': len(items), 'paths_sample': items[:40]}
    return {'output': listing(private / 'output'), 'build': listing(private / 'build')}


def run() -> dict:
    report: dict = {
        'kind': 'p2c-f03x-typed-repeat-reproducibility',
        'scope': ('same-route deterministic generation/validation of the accepted opt-in '
                  'generic typed F03x route at signature-smoke level; not CFG-02 historical '
                  'equality, ISA correctness, general template/adapter support, M2/P2-C/P4-C '
                  'closure, or a new mandatory gate'),
        'limits': {'ghdl_builds': 1, 'serial': True, 'seconds_per_job': 120},
        'accepted': {'report': str(SAVED_REPORT), 'case': 'cases.typed',
                     'report_sha256': SAVED_REPORT_SHA256,
                     'wrapper_sha256': ACCEPTED_WRAPPER_SHA256},
        'comparison_fields': list(COMPARISON_FIELDS),
        'comparison_method': ('accepted p4c_f03x_typed_route_compare differences() over the '
                              'accepted comparison_fields; duration_seconds excluded; private '
                              'path differences normalized only by the existing normalizer; '
                              'difference value keys renamed repeat/accepted_saved'),
        'promoted': False,
        'm2_closed': False, 'p2c_closed': False, 'p4c_closed': False,
        'isa_claimed': False, 'mandatory_gate': False,
    }
    persist(report)
    saved = None
    pins = None
    case = None
    try:
        saved, pins, live = preflight()
        report['saved_pins'] = {key: pins[key] for key in
                                ('config', 'patch', 'overlay', 'manifest', 'revision',
                                 'neutral_shadow_sha256')}
        report['gates'] = {'saved_report_sha256': digest(SAVED_REPORT),
                           'manifest_sha256': digest(MANIFEST),
                           'main_py_sha256': digest(ROOT / 'main.py'),
                           'wrapper_head_gate': False}
        report['live_pins'] = live
        head = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, check=True,
                              capture_output=True, text=True).stdout.strip()
        ghdl = subprocess.run(['ghdl', '--version'], check=True, capture_output=True,
                              text=True).stdout.splitlines()[0]
        report['execution_identity'] = {
            'wrapper_head': head,
            'wrapper_head_accepted': pins['wrapper_base'],
            'ghdl': ghdl,
            'ghdl_accepted': pins['ghdl'],
            'ghdl_matches_saved': ghdl == pins['ghdl'],
            'python': sys.version.split()[0],
        }
        report['accepted_case_projection'] = comparable(saved['cases']['typed'])
        persist(report)
        canonical_before = canonical_snapshot(pins)
        report['canonical_before'] = canonical_before
        persist(report)
        with tempfile.TemporaryDirectory(prefix='p2c-f03x-typed-repeat-') as directory:
            private = Path(directory)
            cfg_dir = prepare_private(pins, private)
            case = accepted.run_case('typed', private, cfg_dir,
                                     Path(pins['source_path']),
                                     Path(pins['overlay_path']), MANIFEST)
            report['case'] = case
            report['private_config_mutated'] = digest(cfg_dir / 'F03x.json') != pins['config']
            report['private_output_summary'] = summarize_private(private)
            persist(report)
        report['canonical_after'] = canonical_snapshot(pins)
        report['canonical_inputs_mutated'] = report['canonical_after'] != canonical_before
    except Exception as error:
        report['diagnostic'] = f'{type(error).__name__}: {error}'
    finally:
        if case is not None and saved is not None:
            success = repeat_success(case)
            report['repeat_success'] = success
            report['repeat_successful'] = all(success.values())
            repeat_view = comparable(case)
            saved_view = comparable(saved['cases']['typed'])
            diffs = accepted.differences(repeat_view, saved_view)
            report['comparison'] = {
                'availability': 'available',
                'equal': not diffs,
                'differences': [{'path': item['path'],
                                 'classification': item['classification'],
                                 'repeat': item['interim'],
                                 'accepted_saved': item['typed']} for item in diffs],
                'leaf_differences': leaf_differences(repeat_view, saved_view),
            }
            canonical_mutated = report.get('canonical_inputs_mutated')
            private_mutated = report.get('private_config_mutated')
            intact = canonical_mutated is False and private_mutated is False
            if report['repeat_successful'] and intact:
                report['status'] = 'reproduced'
            else:
                report['status'] = 'not_reproduced'
                if not intact:
                    report.setdefault(
                        'diagnostic',
                        f'input integrity unproven: canonical mutated={canonical_mutated}, '
                        f'private config mutated={private_mutated}')
        else:
            report['status'] = 'job_not_run'
        persist(report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--authorized-repeat', action='store_true',
                        help='re-run even though a prior evidence report exists')
    args = parser.parse_args()
    if REPORT.exists() and not args.authorized_repeat:
        print(f'Existing one-attempt evidence report prevents another typed-route job: '
              f'{REPORT}', file=sys.stderr)
        return 2
    report = run()
    summary = report.get('status', 'unknown')
    if report.get('comparison') is not None:
        summary += f"; comparison.equal={report['comparison']['equal']}"
    print(f"{summary}: {report.get('diagnostic', 'see report')}")
    return 0 if report.get('repeat_successful') else 1


if __name__ == '__main__':
    raise SystemExit(main())
