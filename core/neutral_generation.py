"""Bounded neutral input admission for deterministic generated SV wrappers."""

from __future__ import annotations

from processor_ci_configuration_contracts import EffectiveJob


def admit_neutral_sv_generation(job: EffectiveJob, projection: dict,
                                flat: dict, processor: str) -> None:
    """Require an exact flat metadata twin before neutral inputs take authority.

    The flat document still supplies bus and port associations. This first
    production slice does not infer those associations from a neutral config.
    """
    raw = job.raw
    if (raw.get('consumer') != 'wrapper' or raw.get('stage') != 'validation'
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
