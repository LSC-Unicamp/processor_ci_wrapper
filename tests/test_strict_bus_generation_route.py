"""Focused pure-mocked tests for the --strict-bus-type generation route.

These tests never touch the network, a simulator, an Ollama service, or a
real build: the model boundary (core.interface_resolve.send_prompt) and the
heavy generation/preparation boundaries of main.py are patched in every
case. They pin the public route contracts of the opt-in --strict-bus-type
generation flag:

1. Unsupported or malformed authored interface metadata (Avalon, Custom,
   unknown families, non-string bus_type) is rejected with ValueError
   before send_prompt, before staging/source preparation and before
   instance/wrapper generation; authored connections cannot bypass it.
2. Interface metadata obtained from the model is rejected immediately
   after extraction and before the connection prompt.
3. Recognized prompt families reach their selected adapter; strict AHB/AXI
   use the reviewed adapter-port preamble, while Wishbone stays unchanged.
4. Omitting the flag preserves the legacy fallback (end to end).
5. The combined strict flag fails closed on overlay/typed checked routes,
   and --strict-bus-type is rejected as inapplicable with --validate.

This is a prompt-selection preflight only; it does not qualify bus
protocols and does not close P2-B/P4-A.
"""

import contextlib
import inspect
import io
import json
import sys
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest import mock

import main
from core.interface_resolve import _strict_adapter_prompt
from core.prompts import (
    wishbone_prompt_verilog,
    ahb_prompt_verilog,
    axi_prompt_verilog,
    ahb_prompt_vhdl,
)

HEADER = 'module stub_top(input logic clk); endmodule'
MODEL = 'unused-model'
OK_RESPONSE = 'Connections: {"processor_clk": "clk"}'
OK_CONNECTIONS = {'processor_clk': 'clk'}
PROCESSOR = 'stub'


def _expected_prompt(template, memory_interface='Single', *, strict_family=None):
    if strict_family in ('AHB', 'AXI'):
        template = _strict_adapter_prompt(template, strict_family)
    return template.format(processor_interface=HEADER,
                           memory_interface=memory_interface)


def _artifact_generate_wrapper(processor, artifact, bus_type, second_memory,
                              output, assign_list, create_signals,
                              is_vhdl=False):
    """Mocked generate_wrapper that places one candidate artifact in staging."""
    suffix = '.vhd' if is_vhdl else '.sv'
    Path(output, f'{processor}{suffix}').write_text(
        '-- placeholder wrapper\n', encoding='utf-8')


@contextlib.contextmanager
def _mocked_heavy_boundaries(source, *, is_vhdl=False):
    """Patch the HDL/generation/simulation boundaries of the route.

    Yields a dict with the active mocks: pre_script, process, instance,
    wrapper, simulate.
    """
    selected = [str(source / ('core.vhd' if is_vhdl else 'core.sv'))]
    if is_vhdl:
        process_patch = mock.patch.object(
            main, 'process_vhdl', return_value=(HEADER, [], [], selected))
        instance_patch = mock.patch.object(
            main, 'generate_instance_vhdl',
            return_value=('instance', [], [], [], []))
    else:
        process_patch = mock.patch.object(
            main, 'process_verilog', return_value=(HEADER, [], [], selected))
        instance_patch = mock.patch.object(
            main, 'generate_instance', return_value=('instance', [], []))
    with ExitStack() as stack:
        yield {
            'pre_script': stack.enter_context(
                mock.patch.object(main, 'run_config_pre_script')),
            'process': stack.enter_context(process_patch),
            'instance': stack.enter_context(instance_patch),
            'wrapper': stack.enter_context(
                mock.patch.object(main, 'generate_wrapper')),
            'simulate': stack.enter_context(
                mock.patch.object(main, 'simulate_to_check')),
        }


class _RouteTestCase(unittest.TestCase):
    """Disposable config/source environment for the mocked generation route."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='strict-bus-route-')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.config_dir = self.root / 'config'
        self.config_dir.mkdir()

    def write_config(self, config_data, processor=PROCESSOR):
        path = self.config_dir / f'{processor}.json'
        path.write_text(json.dumps(config_data), encoding='utf-8')
        return str(self.config_dir)

    def make_source(self, is_vhdl=False):
        source = self.root / ('vhdl-src' if is_vhdl else 'sv-src')
        source.mkdir(exist_ok=True)
        name = 'core.vhd' if is_vhdl else 'core.sv'
        (source / name).write_text('// stub source\n', encoding='utf-8')
        return source

    def run_inner(self, config_data, *, strict=None, is_vhdl=False,
                  processor=PROCESSOR, extra_patches=()):
        """Run main._build_wrapper with heavy boundaries mocked.

        Returns (mocks, exception_or_None). ``strict=None`` omits the flag
        (legacy call shape); extra_patches are additional context managers
        entered around the call.
        """
        config = self.write_config(config_data, processor)
        source = self.make_source(is_vhdl)
        with _mocked_heavy_boundaries(source, is_vhdl=is_vhdl) as mocks, \
                ExitStack() as extra:
            for patcher in extra_patches:
                extra.enter_context(patcher)
            kwargs = {'config': config, 'processor': processor, 'context': 10,
                      'model': MODEL, 'processor_path': str(source),
                      'output': str(self.root / 'outputs'),
                      'convert': False, 'format': False}
            if strict is not None:
                kwargs['strict_bus_type'] = strict
            try:
                main._build_wrapper(**kwargs)
            except ValueError as error:
                return mocks, error
        return mocks, None

    def run_public(self, config_data, *, strict=None, is_vhdl=False,
                   processor=PROCESSOR, extra_patches=()):
        """Run main.build_wrapper (staging + atomic promotion) mocked.

        generate_wrapper is replaced by an artifact-writing mock so the
        public route can complete. Returns (mocks, exception_or_None).
        """
        config = self.write_config(config_data, processor)
        source = self.make_source(is_vhdl)
        output = self.root / 'outputs'
        with _mocked_heavy_boundaries(source, is_vhdl=is_vhdl) as mocks, \
                ExitStack() as extra:
            mocks['wrapper'] = extra.enter_context(mock.patch.object(
                main, 'generate_wrapper',
                side_effect=_artifact_generate_wrapper))
            for patcher in extra_patches:
                extra.enter_context(patcher)
            kwargs = {'config': config, 'processor': processor, 'context': 10,
                      'model': MODEL, 'processor_path': str(source),
                      'output': str(output), 'convert': False, 'format': False}
            if strict is not None:
                kwargs['strict_bus_type'] = strict
            try:
                main.build_wrapper(**kwargs)
            except ValueError as error:
                return mocks, output, error
        return mocks, output, None


def _authored(bus_type, memory_interface='Single'):
    return {'bus_type': bus_type, 'memory_interface': memory_interface}


class AuthoredMetadataRejectionTests(_RouteTestCase):
    """Unsupported authored metadata fails before staging/prep/model."""

    def test_avalon_sv_route_rejected_before_staging_and_model(self):
        config = {'files': ['core.sv'], 'interface': _authored('Avalon')}
        with mock.patch('core.interface_resolve.send_prompt') as send, \
                mock.patch('shutil.copytree') as copytree, \
                mock.patch('tempfile.TemporaryDirectory') as staging, \
                mock.patch.object(main, 'check_source_links') as links:
            mocks, output, error = self.run_public(config, strict=True)
        self.assertIsNotNone(error)
        self.assertIn('Avalon', str(error))
        self.assertIn('strict_bus_type', str(error))
        # No model, no source preparation, no staging, no output directory.
        send.assert_not_called()
        copytree.assert_not_called()
        staging.assert_not_called()
        links.assert_not_called()
        mocks['pre_script'].assert_not_called()
        mocks['process'].assert_not_called()
        mocks['instance'].assert_not_called()
        mocks['wrapper'].assert_not_called()
        mocks['simulate'].assert_not_called()
        self.assertFalse((self.root / 'outputs').exists())

    def test_custom_vhdl_route_rejected(self):
        config = {'files': ['core.vhd'], 'interface': _authored('Custom')}
        _, _, error = self.run_public(config, strict=True, is_vhdl=True)
        self.assertIsNotNone(error)
        self.assertIn("'Custom'", str(error))

    def test_unknown_family_rejected(self):
        config = {'files': ['core.sv'], 'interface': _authored('I2C')}
        _, _, error = self.run_public(config, strict=True)
        self.assertIsNotNone(error)
        self.assertIn("'I2C'", str(error))

    def test_non_string_bus_type_rejected(self):
        for value in (42, None, ['AXI'], {'bus': 'AXI'}):
            with self.subTest(bus_type=value):
                config = {'files': ['core.sv'],
                          'interface': _authored(value)}
                _, _, error = self.run_public(config, strict=True)
                self.assertIsNotNone(error)
                self.assertIn('strict_bus_type', str(error))

    def test_partial_authored_bus_type_rejected_before_staging(self):
        config = {'files': ['core.sv'], 'interface': {'bus_type': 'Avalon'}}
        with mock.patch('tempfile.TemporaryDirectory') as staging, \
                mock.patch('core.interface_resolve.send_prompt') as send:
            _, output, error = self.run_public(config, strict=True)
        self.assertIsNotNone(error)
        self.assertIn("unsupported bus_type 'Avalon'", str(error))
        staging.assert_not_called()
        send.assert_not_called()
        self.assertFalse(output.exists())

    def test_partial_recognized_bus_type_requires_memory_role(self):
        config = {'files': ['core.sv'], 'interface': {'bus_type': 'AXI'}}
        with mock.patch('tempfile.TemporaryDirectory') as staging:
            _, output, error = self.run_public(config, strict=True)
        self.assertIsNotNone(error)
        self.assertIn("missing 'memory_interface'", str(error))
        staging.assert_not_called()
        self.assertFalse(output.exists())

    def test_non_dict_authored_interface_rejected_before_staging(self):
        config = {'files': ['core.sv'], 'interface': [('bus_type', 'AXI')]}
        with mock.patch('tempfile.TemporaryDirectory') as staging:
            _, output, error = self.run_public(config, strict=True)
        self.assertIsNotNone(error)
        self.assertIn('interface_info must be a dict', str(error))
        staging.assert_not_called()
        self.assertFalse(output.exists())

    def test_interface_sv_selected_for_sv_route(self):
        # The SV route prefers interface_sv; it must not fall back to the
        # recognized authored 'interface' block to dodge the rejection.
        config = {'files': ['core.sv'],
                  'interface': _authored('Wishbone'),
                  'interface_sv': _authored('Avalon')}
        _, _, error = self.run_public(config, strict=True)
        self.assertIsNotNone(error)
        self.assertIn("'Avalon'", str(error))

    def test_override_forces_interface_sv_selection(self):
        # -sv overrides the VHDL source detection: interface_sv is selected
        # even for .vhd sources, matching the _build_wrapper selection.
        source = self.make_source(is_vhdl=True)
        config = self.write_config({
            'files': ['core.vhd'],
            'interface': _authored('Wishbone'),
            'interface_sv': _authored('Custom'),
        })
        with self.assertRaises(ValueError) as ctx:
            main.build_wrapper(
                config=config, processor=PROCESSOR, context=10,
                model=MODEL, processor_path=str(source),
                output=str(self.root / 'outputs'),
                convert=False, format=False,
                override_hdl_type=True, strict_bus_type=True,
            )
        self.assertIn("'Custom'", str(ctx.exception))

    def test_default_route_rejects_present_null_sv_override(self):
        config = {'files': ['core.sv'],
                  'interface': _authored('Wishbone'),
                  'interface_sv': None}
        with mock.patch.object(main, 'extract_interface_and_memory_ports') as extract:
            mocks, error = self.run_inner(config)
        self.assertIsNotNone(error)
        self.assertIn('interface_sv must be an object', str(error))
        extract.assert_not_called()
        mocks['instance'].assert_not_called()

    def test_default_route_rejects_partial_vhdl_interface(self):
        config = {'files': ['core.vhd'],
                  'interface': {'bus_type': 'Custom'}}
        with mock.patch.object(main, 'extract_interface_and_memory_ports') as extract:
            mocks, error = self.run_inner(config, is_vhdl=True)
        self.assertIsNotNone(error)
        self.assertIn('interface.memory_interface must be a nonempty string', str(error))
        extract.assert_not_called()
        mocks['instance'].assert_not_called()

    def test_default_route_preserves_authored_custom_dual(self):
        config = {'files': ['core.sv'],
                  'interface': _authored('Custom', 'Dual'),
                  'connections': OK_CONNECTIONS}
        with mock.patch.object(main, 'extract_interface_and_memory_ports') as extract:
            mocks, error = self.run_inner(config)
        self.assertIsNone(error)
        extract.assert_not_called()
        self.assertEqual(mocks['wrapper'].call_args.args[2:4], ('Custom', True))


class ModelExtractedMetadataTests(_RouteTestCase):
    """Model-obtained metadata is rejected right after extraction."""

    def _run_with_extraction(self, extraction_info, *, strict=True):
        config = {'files': ['core.sv']}
        extract_patch = mock.patch.object(
            main, 'extract_interface_and_memory_ports',
            return_value=(True, extraction_info),
        )
        connect_mock = mock.MagicMock()
        with mock.patch.object(main, 'connect_interfaces', new=connect_mock):
            mocks, error = self.run_inner(
                config, strict=strict, extra_patches=(extract_patch,))
        mocks['connect'] = connect_mock
        return mocks, error

    def test_model_avalon_rejected_before_connection_prompt(self):
        mocks, error = self._run_with_extraction(_authored('Avalon'))
        self.assertIsNotNone(error)
        self.assertIn("'Avalon'", str(error))
        # Rejected before the connection prompt and before generation.
        mocks['connect'].assert_not_called()
        mocks['instance'].assert_not_called()
        mocks['wrapper'].assert_not_called()
        mocks['simulate'].assert_not_called()

    def test_model_malformed_shapes_rejected(self):
        cases = (
            (_authored(42), 'must be a string'),
            (_authored(''), "unsupported bus_type ''"),
            ({'bus_type': 'AHB'}, "missing 'memory_interface'"),
            ({'memory_interface': 'Single'}, "missing 'bus_type'"),
        )
        for extraction_info, fragment in cases:
            with self.subTest(extraction_info=extraction_info):
                mocks, error = self._run_with_extraction(extraction_info)
                self.assertIsNotNone(error)
                self.assertIn('strict_bus_type', str(error))
                self.assertIn(fragment, str(error))
                mocks['connect'].assert_not_called()

    def test_model_axi_reaches_connection_prompt_with_strict_flag(self):
        mocks, error = self._run_with_extraction(_authored('AXI'))
        self.assertIsNone(error)
        mocks['connect'].assert_called_once()
        args, kwargs = mocks['connect'].call_args
        self.assertEqual(args, (_authored('AXI'), HEADER, MODEL))
        self.assertEqual(kwargs, {'is_vhdl': False, 'strict_bus_type': True})
        mocks['instance'].assert_called_once()


class AuthoredConnectionsBypassTests(_RouteTestCase):
    """Authored connections cannot bypass the unsupported bus_type guard."""

    def test_route_level_authored_connections_cannot_bypass(self):
        config = {'files': ['core.sv'], 'interface': _authored('Avalon'),
                  'connections': {'processor_clk': 'clk'}}
        with mock.patch.object(main, 'connect_interfaces') as connect:
            mocks, error = self.run_inner(config, strict=True)
        self.assertIsNotNone(error)
        self.assertIn("'Avalon'", str(error))
        connect.assert_not_called()
        mocks['instance'].assert_not_called()
        mocks['wrapper'].assert_not_called()
        mocks['simulate'].assert_not_called()

    def test_public_route_authored_connections_cannot_bypass(self):
        config = {'files': ['core.sv'], 'interface': _authored('Custom'),
                  'connections': {'processor_clk': 'clk'}}
        _, _, error = self.run_public(config, strict=True)
        self.assertIsNotNone(error)
        self.assertIn("'Custom'", str(error))
        self.assertFalse((self.root / 'outputs').exists())

    def test_recognized_family_with_authored_connections_generates(self):
        config = {'files': ['core.sv'], 'interface': _authored('AXI'),
                  'connections': {'processor_clk': 'clk'}}
        with mock.patch.object(main, 'connect_interfaces') as connect:
            mocks, error = self.run_inner(config, strict=True)
        self.assertIsNone(error)
        connect.assert_not_called()
        mocks['instance'].assert_called_once()
        args, _ = mocks['instance'].call_args
        self.assertEqual(args[1], {'processor_clk': 'clk'})
        mocks['wrapper'].assert_called_once()
        mocks['simulate'].assert_called_once()


class RecognizedFamilyPromptRoutingTests(_RouteTestCase):
    """Exact families keep their original prompt choice under strict=True."""

    def _run_with_real_connect(self, bus_type, *, strict, is_vhdl=False):
        config = {'files': [
            'core.vhd' if is_vhdl else 'core.sv',
        ], 'interface': _authored(bus_type)}
        send_mock = mock.MagicMock(return_value=(1, OK_RESPONSE))
        with mock.patch('core.interface_resolve.send_prompt', send_mock):
            mocks, error = self.run_inner(config, strict=strict,
                                          is_vhdl=is_vhdl)
        return mocks, error, send_mock

    def test_wishbone_ahb_axi_verilog_prompts(self):
        templates = {
            'Wishbone': wishbone_prompt_verilog,
            'AHB': ahb_prompt_verilog,
            'AXI': axi_prompt_verilog,
        }
        for family, template in templates.items():
            with self.subTest(family=family):
                mocks, error, send = self._run_with_real_connect(
                    family, strict=True)
                self.assertIsNone(error)
                send.assert_called_once_with(
                    _expected_prompt(template, strict_family=family), model=MODEL)
                mocks['instance'].assert_called_once()
                _, kwargs = mocks['instance'].call_args
                self.assertFalse(kwargs['second_memory'])

    def test_ahb_vhdl_prompt_under_strict(self):
        mocks, error, send = self._run_with_real_connect(
            'AHB', strict=True, is_vhdl=True)
        self.assertIsNone(error)
        send.assert_called_once_with(
            _expected_prompt(ahb_prompt_vhdl, strict_family='AHB'), model=MODEL)
        mocks['instance'].assert_called_once()

    def test_omitted_flag_preserves_legacy_wishbone_fallback(self):
        # Authored Avalon without the flag must keep the historical silent
        # Wishbone fallback at the route level.
        mocks, error, send = self._run_with_real_connect(
            'Avalon', strict=None)
        self.assertIsNone(error)
        send.assert_called_once_with(
            _expected_prompt(wishbone_prompt_verilog), model=MODEL)
        mocks['instance'].assert_called_once()
        args, kwargs = mocks['instance'].call_args
        # Legacy adapter selection for Avalon stays unchanged.
        self.assertTrue(kwargs['use_adapter'] is False)


class FullRouteStrictTests(_RouteTestCase):
    """End-to-end mocked public route: promotion happens only on success."""

    def test_omitted_flag_full_route_keeps_legacy_fallback(self):
        config = {'files': ['core.sv'], 'interface': _authored('Avalon')}
        send_mock = mock.MagicMock(return_value=(1, OK_RESPONSE))
        with mock.patch('core.interface_resolve.send_prompt', send_mock):
            mocks, output, error = self.run_public(config, strict=None)
        self.assertIsNone(error)
        send_mock.assert_called_once_with(
            _expected_prompt(wishbone_prompt_verilog), model=MODEL)
        artifact = output / f'{PROCESSOR}.sv'
        self.assertTrue(artifact.is_file())
        self.assertEqual(artifact.read_text(), '-- placeholder wrapper\n')

    def test_strict_full_route_axi_reaches_axi_prompt(self):
        config = {'files': ['core.sv'], 'interface': _authored('AXI')}
        send_mock = mock.MagicMock(return_value=(1, OK_RESPONSE))
        with mock.patch('core.interface_resolve.send_prompt', send_mock):
            mocks, output, error = self.run_public(config, strict=True)
        self.assertIsNone(error)
        send_mock.assert_called_once_with(
            _expected_prompt(axi_prompt_verilog, strict_family='AXI'), model=MODEL)
        artifact = output / f'{PROCESSOR}.sv'
        self.assertTrue(artifact.is_file())

    def test_strict_full_route_avalon_fails_without_promotion(self):
        config = {'files': ['core.sv'], 'interface': _authored('Avalon')}
        with mock.patch('core.interface_resolve.send_prompt') as send:
            with self.assertRaises(ValueError):
                main.build_wrapper(
                    config=self.write_config(config), processor=PROCESSOR,
                    context=10, model=MODEL,
                    processor_path=str(self.make_source()),
                    output=str(self.root / 'outputs'),
                    convert=False, format=False, strict_bus_type=True,
                )
        send.assert_not_called()
        self.assertFalse((self.root / 'outputs').exists())


class StrictRouteCombinationRejectionTests(_RouteTestCase):
    """Overlay/typed checked routes fail closed on the combined flag."""

    STRICT_MESSAGE_FRAGMENT = 'not prompt-selected'

    def _run_with(self, **flags):
        # A nonexistent config path proves the rejection happens before any
        # config read, staging or preparation.
        return main.build_wrapper(
            config=str(self.root / 'missing-config'),
            processor=PROCESSOR, context=10, model=MODEL,
            processor_path=str(self.root / 'missing-source'),
            output=str(self.root / 'outputs'),
            convert=False, format=False, strict_bus_type=True, **flags,
        )

    def test_vhdl_overlay_combination_fails_closed(self):
        with self.assertRaises(ValueError) as ctx:
            self._run_with(vhdl_overlay=str(self.root / 'overlay.vhd'))
        self.assertIn(self.STRICT_MESSAGE_FRAGMENT, str(ctx.exception))

    def test_sv_overlay_combination_fails_closed(self):
        with self.assertRaises(ValueError) as ctx:
            self._run_with(sv_overlay=str(self.root / 'overlay.sv'))
        self.assertIn(self.STRICT_MESSAGE_FRAGMENT, str(ctx.exception))

    def test_f03x_checked_binding_combination_fails_closed(self):
        with self.assertRaises(ValueError) as ctx:
            self._run_with(f03x_checked_binding=True)
        self.assertIn(self.STRICT_MESSAGE_FRAGMENT, str(ctx.exception))

    def test_typed_binding_combination_fails_closed(self):
        with self.assertRaises(ValueError) as ctx:
            self._run_with(typed_vhdl_binding='manifest.json',
                           neutral_core_config='neutral.json',
                           vhdl_overlay=str(self.root / 'overlay.vhd'))
        self.assertIn(self.STRICT_MESSAGE_FRAGMENT, str(ctx.exception))

    def test_strict_omitted_does_not_reject_combination(self):
        # The combination rejection is opt-in: without the flag the call
        # proceeds past it and fails only on the missing config file.
        with self.assertRaises(FileNotFoundError):
            main.build_wrapper(
                config=str(self.root / 'missing-config'),
                processor=PROCESSOR, context=10, model=MODEL,
                processor_path=str(self.root / 'missing-source'),
                output=str(self.root / 'outputs'),
                convert=False, format=False,
                vhdl_overlay=str(self.root / 'overlay.vhd'),
            )


class ValidateBoundaryAndCliWiringTests(_RouteTestCase):
    """--validate stays model-free; the CLI wires the flag explicitly."""

    def test_validate_rejects_strict_bus_type_as_inapplicable(self):
        stderr = io.StringIO()
        with mock.patch.object(main, '_run_validate_route') as validate, \
                mock.patch.object(
                    sys, 'argv', ['main.py', '-p', PROCESSOR,
                                  '--validate', '--strict-bus-type']), \
                contextlib.redirect_stderr(stderr):
            with self.assertRaises(SystemExit) as ctx:
                main.main()
        self.assertEqual(ctx.exception.code, 2)
        self.assertIn('--strict-bus-type is a generation-route guard',
                      stderr.getvalue())
        validate.assert_not_called()

    def _run_generation_cli(self, argv):
        with mock.patch.object(main, 'build_wrapper') as build, \
                mock.patch.object(sys, 'argv', argv):
            main.main()
        return build

    def test_generation_cli_forwards_strict_flag(self):
        build = self._run_generation_cli([
            'main.py', '-p', PROCESSOR,
            '-P', str(self.make_source()), '--strict-bus-type',
        ])
        build.assert_called_once()
        kwargs = build.call_args.kwargs
        self.assertTrue(kwargs['strict_bus_type'])
        self.assertEqual(kwargs['processor'], PROCESSOR)

    def test_generation_cli_omits_flag_by_default(self):
        build = self._run_generation_cli([
            'main.py', '-p', PROCESSOR, '-P', str(self.make_source()),
        ])
        build.assert_called_once()
        self.assertFalse(build.call_args.kwargs['strict_bus_type'])

    def test_build_wrapper_signatures_default_strict_off(self):
        for function in (main.build_wrapper, main._build_wrapper):
            with self.subTest(function=function.__name__):
                parameter = inspect.signature(function).parameters[
                    'strict_bus_type']
                self.assertIs(parameter.default, False)
