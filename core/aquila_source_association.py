"""One source-only receipt for the pinned Aquila SIMULATION role associations."""

from dataclasses import dataclass
import json
from pathlib import Path
import subprocess

from core.verilator_port_evidence import _hash_regular_source


_CONFIG_SHA256 = '5cfef5d34d1811590973eb966f33e1f5f099b7c6578d31c13fa822cc2dae959e'
_CHECKOUT_HEAD = '2e3cdbb2f2e9b794d8eebe3278250f52ecc2acb6'
_PATCH_SHA256 = 'd41ea7e87650f9af56ac917e0fe3956acdcda1543126b018d721cf5c57063af9'
_PATCH = 'overlay/_repos/Aquila/patches/Aquila.patch'
_INCLUDES = ('hw/ip_repo/aquila/hdl', 'hw/ip_repo/aquila/hdl/core_rtl')
# Order is exactly the byte-pinned Aquila.json `files` order.
_SOURCE_SHA256 = (
    '7f1fe9c6e4a6b5a5e760056bca7835c72b39f501ab1f089fc35ea9fcaf94e964',
    '10b48d765b2f82b9c7233857b91e4d91715df9f601af6cb5ece5ab6e5fa4e02e',
    '15e2521c869e487287b5547736b5f206e81733688d895d6304d3cc6957028948',
    'daeb2413c47e25722dc7bf987c08d420cc43c6d1a581f78950c9e521fdb8e15d',
    '12beedb663da24af0bbc88a7d8cd5fa028632f0c510fd6e3c245044640ac563d',
    '22373791d720bf2767a0cda405cf5b49ef6319f083dee9ba56bcff0c28ecc860',
    'b16e32aa3528c0f8d26e27ad3b1680ebb4809ad4dc5ddec3de076c4544589fbc',
    '39437a843023eb847887c837d0ad2477161647bca48e680f8567d209466bfe74',
    '16fa40808e6266336c4ed71152a8ca54f836eb5ae42103d6e3e970cbc2d9c370',
    '7d80a9afca91b959a2174315942945812c01d1079368382894dcbb18c35cd32d',
    '52f3abe297977c5029e2e28abeb8b32ac94bbde1c05d3da93d809e3a551b9a20',
    'eae5c54873d5fc4ec8acbd974a0955d73d3442d612b933965aeaf2c3744471c4',
    '46ff11f704bb6dd0730254651c6b0a2a260eb1d57d8e6c118240da8febd7a18e',
    '596d5057749c032efcedd452f504d2d4c205e92fd8927fb1d6dc32a65ddb28fa',
    '347d27bf4b001f691dc7dbd6118dbea170e93c3088c2c1bb5d4edaa131a4843d',
    '99588f24dbfda6255efdafa72b4a44987486cf87addb46182be10467a386e6a6',
    '46e1193c7dd5f94df9f43cb3c2dd8f13f56a53d2944b14b04b5ca553932e277e',
    'cba266d15162dc4870c95c182304260d8177759278cc1687680eae2fb97d2847',
    '68f2c958fe80f1b450e2d93dbf74daade759343938f25d6b4da3965c3a962659',
    '471e52380a6dbf985d1753a4e6b761d41746e863cd5d2f38a5c498a779a57491',
    '5a264217c075e1c1d3ead4dac1981188469a760698865c986c18892d484ad84f',
    '27702fcc0d4c631daab7ef80e870d5bf0a1ab240f9bec33ab1112f828e2d6aa7',
    'eb86dae47cdacbb2df5ab803172e9bb42ad186d685fdd89f9c9dc2b3c4e3f82c',
    'd22af205d85b16e0f9df31535fea935e4c3d568ed4fbad56afd0eb020610bb58',
    '16275df424a8da1778a8dacebd5d4b1d89576d5ec30dec09e9ecad5105a35a3c',
    'fff7d77d78f744bcdc038f402a3f180c398bd2a983117d23afbe714d2cf35d96',
    'ae75b690619d5bc947a28a9c06b0e993d58b191691eb0301fdef40a9332051e3',
)
_PATCH_LINES = (
    '+assign p_i_code = M_IMEM_data_i[XLEN-1:0];',
    '+assign p_i_ready = M_IMEM_done_i;',
    '+assign M_IMEM_strobe_o = p_i_strobe;',
    '+assign M_IMEM_addr_o   = p_i_addr;',
    '+assign p_d_mem2core = M_DMEM_data_i[XLEN-1:0];',
    '+assign p_d_ready = M_DMEM_done_i;',
    '+assign M_DMEM_strobe_o = p_d_strobe;',
    '+assign M_DMEM_addr_o   = p_d_addr;',
    '+assign M_DMEM_rw_o     = p_d_rw;',
    '+assign sim_data_sel_o  = p_d_byte_enable;',
)
_ASSOCIATIONS = (
    ('instruction_request', 'p_i_strobe', 'M_IMEM_strobe_o'),
    ('instruction_address', 'p_i_addr', 'M_IMEM_addr_o'),
    ('instruction_response', 'M_IMEM_done_i', 'p_i_ready'),
    ('data_request', 'p_d_strobe', 'M_DMEM_strobe_o'),
    ('data_address', 'p_d_addr', 'M_DMEM_addr_o'),
    ('data_direction', 'p_d_rw', 'M_DMEM_rw_o'),
    ('data_byte_enable', 'p_d_byte_enable', 'sim_data_sel_o'),
    ('data_response', 'M_DMEM_done_i', 'p_d_ready'),
)


@dataclass(frozen=True)
class AquilaSourceReceipt:
    status: str
    reason: str
    source_hashes: tuple[tuple[str, str], ...] = ()
    associations: tuple[tuple[str, str, str], ...] = ()
    unsupported: tuple[str, ...] = ('device', 'cache-line')
    physical_storage: str = 'unknown'


def observe_pinned_aquila_source(
    config_path: Path, checkout: Path, patch_path: Path,
) -> AquilaSourceReceipt:
    """Check only the exact authored source and conditional patch associations."""
    def reject(reason: str) -> AquilaSourceReceipt:
        return AquilaSourceReceipt('unsupported', reason)

    try:
        config_path, checkout, patch_path = Path(config_path), Path(checkout), Path(patch_path)
        if _hash_regular_source(config_path) != _CONFIG_SHA256:
            return reject('Aquila config bytes changed.')
        config = json.loads(config_path.read_text(encoding='utf-8'))
        files = config.get('files')
        if (config.get('folder') != 'Aquila' or config.get('top_module') != 'aquila_top'
                or config.get('patch') != _PATCH or config.get('two_memory') is not True
                or files is None or not isinstance(files, list)
                or len(files) != len(_SOURCE_SHA256)
                or tuple(config.get('include_dirs', ())) != _INCLUDES):
            return reject('Aquila selected config shape changed.')
        head = subprocess.run(
            ('git', '-C', str(checkout), 'rev-parse', 'HEAD'),
            capture_output=True, text=True, check=True, timeout=10,
        ).stdout.strip()
        if head != _CHECKOUT_HEAD:
            return reject('Aquila checkout HEAD changed.')
        root = checkout.resolve(strict=True)
        hashes = []
        for name, expected in zip(files, _SOURCE_SHA256):
            if not isinstance(name, str) or Path(name).is_absolute() or '..' in Path(name).parts:
                return reject('Aquila ordered source name is unsafe.')
            source = checkout / name
            if not source.resolve(strict=True).is_relative_to(root):
                return reject('Aquila selected source escaped its checkout.')
            if _hash_regular_source(source) != expected:
                return reject(f'Aquila selected source changed: {name}.')
            hashes.append((name, expected))
        for name in _INCLUDES:
            directory = checkout / name
            if not directory.is_dir() or not directory.resolve(strict=True).is_relative_to(root):
                return reject(f'Aquila include root changed: {name}.')
        if _hash_regular_source(patch_path) != _PATCH_SHA256:
            return reject('Aquila patch bytes changed.')
        patch = patch_path.read_text(encoding='utf-8')
        if any(patch.count(line) != 1 for line in _PATCH_LINES):
            return reject('Aquila conditional source associations changed.')
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError,
            subprocess.SubprocessError) as error:
        return reject(f'Aquila source selection unavailable: {error}')
    return AquilaSourceReceipt(
        'source_associated', 'Pinned SIMULATION instruction/data associations only.',
        tuple(hashes), _ASSOCIATIONS,
    )
