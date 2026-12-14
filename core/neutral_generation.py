"""Bounded neutral input admission for deterministic generated SV wrappers."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping

from processor_ci_configuration_contracts import EffectiveJob


# The selected Ibex run derived this ordered closure from the 58 authored
# sources. Keep the reviewed result pinned without making Discover author it.
_IBEX_PREPARED_SOURCE_DIGEST = (
    'c4582deee14c2e0cc5fb1c2edff15cced03136209fee954667c156aa8b88e917'
)


def is_neutral_ibex_base_job(job: EffectiveJob) -> bool:
    raw = job.raw
    return (raw.get('config_key') == 'ibex' and
            raw.get('frontend') == 'verilator' and
            len(raw.get('rtl_files', [])) == 58)


def check_neutral_ibex_prepared_sources(job: EffectiveJob,
                                        files: list[str]) -> None:
    """Bind the derived validation order to the reviewed Ibex build."""
    if not is_neutral_ibex_base_job(job):
        raise ValueError('prepared Ibex sources require the selected base job')
    if (len(files) != 65 or len(set(files)) != 65 or
            not set(job.raw['rtl_files']).issubset(files) or
            hashlib.sha256(json.dumps(files, separators=(',', ':')).encode()).hexdigest()
            != _IBEX_PREPARED_SOURCE_DIGEST):
        raise ValueError('neutral Ibex prepared source closure differs from reviewed job')


def admit_neutral_sv_generation(job: EffectiveJob, projection: dict,
                                flat: dict, processor: str) -> None:
    """Require an exact flat metadata twin before neutral inputs take authority.

    The flat document still supplies bus and port associations. This first
    production slice does not infer those associations from a neutral config.
    """
    raw = job.raw
    if (raw.get('consumer') != 'wrapper' or raw.get('stage') not in {'validation', 'wrapper_validation'}
            or raw.get('frontend') != 'verilator' or raw.get('config_key') != processor):
        raise ValueError('neutral generation requires a matching Wrapper Verilator validation job')
    if any((flat.get('patch'), flat.get('pre_script'), flat.get('sim_files'),
            flat.get('simulation_use_preprocessed'))):
        raise ValueError('neutral generation does not admit prepared or alternate flat sources')
    if (raw['design']['selected_values'] or raw['design']['generator_inputs']
            or raw['design']['verilog_params'] or raw['design']['vhdl_generics']
            or raw.get('integration_bindings') or raw.get('integration_wrapper_vhdl_generics')):
        raise ValueError('neutral generation does not admit unresolved design or binding selections')
    files = flat.get('files')
    if (not isinstance(files, list) or not files or
            not all(isinstance(path, str) for path in files) or
            not all(path.lower().endswith(('.sv', '.v')) for path in files) or
            files != list(raw['rtl_files'])):
        raise ValueError('neutral generation source selection differs from flat metadata')
    if (flat.get('top_module') != projection['top_module'] or
            flat.get('include_dirs', []) != list(projection['include_dirs']) or
            flat.get('extra_flags', []) != list(projection['flags']) or
            flat.get('simulation_extra_flags', []) !=
            [f'-D{name}' for name in projection['defines']]):
        raise ValueError('neutral generation top, include or frontend flags differ from flat metadata')
    if (flat.get('interface') != {'bus_type': 'Wishbone', 'memory_interface': 'Single'} or
            flat.get('two_memory', False) is not False or
            flat.get('generic_map') or flat.get('wrapper_generic_map') or
            not isinstance(flat.get('connections_sv', flat.get('connections')), dict)):
        raise ValueError('neutral generation requires authored Wishbone Single connections')


def admit_neutral_ibex_overlay(job: EffectiveJob, projection: dict,
                               flat: dict, authored: Mapping) -> None:
    """Admit either the reviewed explicit job or its prepared 58-file base."""
    raw = job.raw
    if (raw.get('consumer') != 'wrapper' or raw.get('stage') not in {'validation', 'wrapper_validation'} or
            raw.get('frontend') != 'verilator' or raw.get('config_key') != 'ibex' or
            projection['top_module'] != flat.get('top_module') != 'ibex_top' or
            flat.get('patch') or flat.get('pre_script')):
        raise ValueError('neutral Ibex overlay identity differs from selected job')
    base = authored.get('source_sets', {}).get('files')
    selected = list(raw['rtl_files'])
    base_job = is_neutral_ibex_base_job(job)
    if (not isinstance(base, list) or len(base) != 58 or base != flat.get('files') or
            not isinstance(flat.get('sim_files'), list) or
            not set(flat['sim_files']).issubset(set(selected)) or
            (selected != base if base_job else
             len(selected) != 65 or not set(base).issubset(selected))):
        raise ValueError('neutral Ibex base/final source transition differs')
    includes = list(projection['include_dirs'])
    if base_job:
        include_matches = flat.get('include_dirs', []) == includes
    else:
        include_matches = (flat.get('include_dirs', []) == includes[:-1] and
                           includes[-1:] == ['.'])
    if (flat.get('extra_flags', []) != projection['flags'] or
            flat.get('simulation_extra_flags', []) !=
            [f'-D{name}' for name in projection['defines']] or
            not include_matches):
        raise ValueError('neutral Ibex frontend or include selection differs')


def admit_neutral_neorv32_generation(job: EffectiveJob, projection: dict,
                                     flat: dict) -> None:
    """Match the selected generated NEORV32 record-binding input job."""
    raw = job.raw
    files = flat.get('files')
    if (raw.get('consumer') != 'wrapper' or raw.get('stage') not in {'validation', 'wrapper_validation'} or
            raw.get('frontend') != 'ghdl' or raw.get('config_key') != 'neorv32' or
            projection['top_module'] != flat.get('top_module') != 'neorv32_cpu' or
            flat.get('patch') or flat.get('pre_script') or flat.get('sim_files') or
            not isinstance(files, list) or files != list(raw['rtl_files']) or
            any(not isinstance(path, str) or not path.endswith('.vhd') for path in files)):
        raise ValueError('neutral NEORV32 generated source selection differs')
    if (flat.get('work_library') != 'neorv32' or
            raw['vhdl_libraries'] != {path: 'neorv32' for path in files} or
            raw['execution'].get('vhdl_work_library') != 'neorv32' or
            projection['include_dirs'] != flat.get('include_dirs', []) or
            projection['flags'] != flat.get('extra_flags', []) or
            projection['defines'] or flat.get('simulation_extra_flags') or
            flat.get('language_version') != raw['execution'].get('vhdl_standard')):
        raise ValueError('neutral NEORV32 library or frontend selection differs')
    interface = flat.get('interface')
    if (not isinstance(interface, dict) or
            interface.get('neorv32_record_binding_opt_in') is not True or
            interface.get('bus_type') != 'Custom' or
            interface.get('memory_interface') != 'Dual' or
            not isinstance(flat.get('generic_map'), dict) or
            not isinstance(flat.get('connections'), dict)):
        raise ValueError('neutral NEORV32 typed record binding is not selected')
