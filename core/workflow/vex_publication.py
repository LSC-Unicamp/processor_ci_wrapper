"""Exact clean Discover publication admitted for the generated VexRiscv route."""

from __future__ import annotations

import hashlib
import json
import stat
import subprocess
from pathlib import Path

from core import vexriscv_dual_admission as pin


VARIANTS = {
    pin._CHECKOUT_HEAD: (pin._SOURCE_SHA256,
                         '5c7cc96be1948de099e123b2d32ad869c06675caeb6fbec2d91da4b9d681e18c'),
    'baf7dc82f855eddaf5b0a20a6802c526f127e38a': (
        '23a5b77354176ac1a0e55cb2062304566a8bcf617c07d48f6fb4d209ed5a21b5',
        '5b60b2f4ac92a513a7f91e191f100f73c9f7c65ef22b8115ba5b82efbfca6106'),
}
_VEX_REPOSITORIES = frozenset({
    'https://github.com/SpinalHDL/VexRiscv',
    'https://github.com/spinalhdl/vexriscv.git',
})


def verify_publication(config: Path, root: Path, report: Path) -> bool:
    """Accept only the byte-pinned generated source and its clean publication.

    This receipt proves output identity and preparation provenance. Dual bus
    roles are checked separately against the selected top and source origins.
    """
    if any(path.is_symlink() for path in (config, root, report, root / 'VexRiscv.v')):
        return False
    try:
        if (not stat.S_ISREG(config.stat().st_mode) or
                not stat.S_ISREG(report.stat().st_mode) or
                not stat.S_ISREG((root / 'VexRiscv.v').stat().st_mode) or
                config.stat().st_size > 4 * 1024 * 1024 or
                report.stat().st_size > 4 * 1024 * 1024):
            return False
        digest = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
        publication = json.loads(report.read_bytes())
        revision = publication.get('source_revision')
        variant = VARIANTS.get(revision)
        if variant is None or digest(root / 'VexRiscv.v') != variant[0]:
            return False
        head = subprocess.check_output(
            ('git', '-C', str(root), 'rev-parse', 'HEAD'),
            text=True, stderr=subprocess.DEVNULL, timeout=5).strip()
        if head != revision:
            return False
        lines = (root / 'VexRiscv.v').read_text(encoding='utf-8').splitlines()
        if any(lines[number - 1] != expected for number, expected in pin._SOURCE_LINES.items()):
            return False
        job = json.loads(config.read_bytes())
        sources = job.get('source_sets')
        reported_sources = publication.get('source_sets')
        lineage = publication.get('generated_lineage')
        canonical = publication.get('canonical_config_artifact')
        selected = publication.get('successful_candidate')
        if (not isinstance(sources, dict) or not isinstance(reported_sources, dict)
                or not isinstance(lineage, dict)
                or not isinstance(canonical, dict) or not isinstance(selected, dict)
                or job.get('repository') not in _VEX_REPOSITORIES
                or publication.get('repository_url') not in _VEX_REPOSITORIES
                or sources.get('files') != ['VexRiscv.v']
                or reported_sources.get('files') != ['VexRiscv.v']
                or not isinstance(sources.get('source_files'), list)
                or list(dict.fromkeys(sources['source_files'])) != reported_sources.get('source_files')
                or job.get('elaboration') != {'top': 'VexRiscv'}
                or job.get('preparation') != {'generator': {
                    'command': 'sbt "runMain vexriscv.demo.VexRiscvCachedWishboneForSim"'}}
                or canonical.get('sha256') != digest(config)
                or selected.get('status') != 'compilation_success'
                or selected.get('top_module') != 'VexRiscv'
                or selected.get('files') != ['VexRiscv.v']):
            return False
        return (publication.get('final_status') == 'success' and
                publication.get('source_dirty') is False and
                publication.get('source_pin_reusable') is True and
                lineage.get('lineage_id') == variant[1] and
                lineage.get('errors') == [] and
                lineage.get('generated_files') == [
                    {'path': 'VexRiscv.v', 'sha256': variant[0]}] and
                publication.get('artifact_references') == [{
                    'invocation_id': '825e35f1bb82cf9a0794b2ae310dadd075142846cbbdb039fe4e92a2b342c7d1',
                    'path': 'VexRiscv.v', 'sha256': variant[0],
                    'source_inputs': [
                        'src/main/scala/vexriscv/demo/VexRiscvCachedWishboneForSim.scala',
                        'build.sbt', 'project/build.properties']
                }])
    except (OSError, ValueError, TypeError, IndexError, UnicodeError,
            subprocess.SubprocessError):
        return False
