import os
import re
import logging
import hashlib
from core import TEMPLATES_DIR
from core.defines import (
    CONTROLLER_SIGNALS_NON_OPEN,
    DATA_MEM_SIGNALS_NON_OPEN,
    TYPE_WORDS,
    OPERATORS,
    OUTPUT_SIGNALS,
)
from core.bus_defines import PROCESSOR_CI_WISHBONE_SIGNALS
from jinja2 import Environment, FileSystemLoader
from jinja2.sandbox import SandboxedEnvironment
from core.bus_defines import (
    ahb_adapter,
    ahb_data_adapter,
    axi4_adapter,
    axi4_data_adapter,
    axi4_lite_adapter,
    axi4_lite_data_adapter,
    ahb_adapter_vhd,
    ahb_data_adapter_vhd,
    axi4_lite_adapter_vhd,
    axi4_lite_data_adapter_vhd,
    axi4_adapter_vhd,
    axi4_data_adapter_vhd,
)

logger = logging.getLogger(__name__)


VHDL_WRAPPER_SIGNAL_WIDTHS = {
    'core_cyc': 1,
    'core_stb': 1,
    'core_we': 1,
    'core_sel': 4,
    'core_addr': 32,
    'core_data_out': 32,
    'core_data_in': 32,
    'core_ack': 1,
    'data_mem_cyc': 1,
    'data_mem_stb': 1,
    'data_mem_we': 1,
    'data_mem_sel': 4,
    'data_mem_addr': 32,
    'data_mem_data_out': 32,
    'data_mem_data_in': 32,
    'data_mem_ack': 1,
}

AXI4LITE_CORE_FEEDBACK_WIDTHS = {
    'AWREADY': 1,
    'WREADY': 1,
    'BRESP': 2,
    'BVALID': 1,
    'ARREADY': 1,
    'RDATA': 32,
    'RRESP': 2,
    'RVALID': 1,
}
AXI4LITE_DATA_FEEDBACK_WIDTHS = {
    'DATA_' + name: width for name, width in AXI4LITE_CORE_FEEDBACK_WIDTHS.items()
}
AXI4_CORE_FEEDBACK_WIDTHS = {
    'AXI_AWREADY': 1, 'AXI_WREADY': 1,
    'AXI_BID': 4, 'AXI_BRESP': 2, 'AXI_BVALID': 1,
    'AXI_ARREADY': 1, 'AXI_RID': 4, 'AXI_RDATA': 32,
    'AXI_RRESP': 2, 'AXI_RVALID': 1,
}
AXI4_DATA_FEEDBACK_WIDTHS = {
    'DATA_' + name: width for name, width in AXI4_CORE_FEEDBACK_WIDTHS.items()
}
AXI4_VHDL_SIMPLE_FORWARD_WIDTHS = {
    'AXI_AWID': 4, 'AXI_AWADDR': 32, 'AXI_AWVALID': 1,
    'AXI_WDATA': 32, 'AXI_WSTRB': 4, 'AXI_WVALID': 1,
    'AXI_BREADY': 1, 'AXI_ARID': 4, 'AXI_ARADDR': 32,
    'AXI_ARVALID': 1, 'AXI_RREADY': 1,
}
AXI4_SV_FORWARD_WIDTHS = AXI4_VHDL_SIMPLE_FORWARD_WIDTHS
AXI4LITE_FORWARD_WIDTHS = {
    'AWADDR': 32, 'AWPROT': 3, 'AWVALID': 1,
    'WDATA': 32, 'WSTRB': 4, 'WVALID': 1, 'BREADY': 1,
    'ARADDR': 32, 'ARPROT': 3, 'ARVALID': 1, 'RREADY': 1,
}
AHB_SINGLE_PORTS = {
    'clk_i': ('input', 1), 'rst_ni': ('input', 1),
    'HADDR': ('output', 32), 'HTRANS': ('output', 2),
    'HWRITE': ('output', 1), 'HSIZE': ('output', 3),
    'HBURST': ('output', 3), 'HPROT': ('output', 4),
    'HMASTLOCK': ('output', 1), 'HWDATA': ('output', 32),
    'HRDATA': ('input', 32), 'HREADY': ('input', 1),
    'HRESP': ('input', 2),
}


def _validate_simple_axi4_named_single_complete(ports, mapping, *, vhdl=False,
                                                 clock_widths=None) -> None:
    """Require the named Single core to expose only its adapter endpoints."""
    channels = {**AXI4_SV_FORWARD_WIDTHS, **AXI4_CORE_FEEDBACK_WIDTHS}
    expected = {'clk_i': ('input', 1), 'rst_ni': ('input', 1)}
    expected.update({name: ('output' if name in AXI4_SV_FORWARD_WIDTHS
                             else 'input', width)
                     for name, width in channels.items()})
    if (len(channels) != 21 or not isinstance(mapping, dict) or
            set(mapping) != set(channels)):
        raise ValueError('simple AXI4 named Single requires exactly 21 mapped adapter ports')
    observed = {}
    for row in ports:
        direction, name, width = row[:3]
        key = name.casefold() if vhdl else name
        if key in observed:
            raise ValueError(f'simple AXI4 named Single has duplicate port {name}')
        observed[key] = (('input' if direction == 'in' else 'output'
                          if direction == 'out' else direction), width, row[3] if vhdl else None)
    canonical = {name.casefold() if vhdl else name: (name, direction, width)
                 for name, (direction, width) in expected.items()}
    if set(observed) != set(canonical):
        raise ValueError('simple AXI4 named Single requires exactly 23 core endpoints')
    for key, (name, direction, width) in canonical.items():
        actual_direction, actual_width, type_str = observed[key]
        if actual_direction != direction or actual_width != width:
            raise ValueError(f'simple AXI4 named Single requires {name} {direction} width {width}')
        if name in ('clk_i', 'rst_ni'):
            if vhdl and re.fullmatch('std_logic', type_str.strip(), re.IGNORECASE) is None:
                raise ValueError(f'simple AXI4 named Single requires {name} input std_logic')
            if not vhdl and clock_widths.get(name) != [1]:
                raise ValueError(f'simple AXI4 named Single requires resolved one-bit {name}')


def _validate_named_dual_complete(ports, mapping, *, vhdl=False,
                                           clock_widths=None, forward_widths=None,
                                           feedback_widths=None, label='AXI-Lite') -> None:
    """Require a named Dual core to expose only its two adapter endpoints."""
    forward = AXI4LITE_FORWARD_WIDTHS if forward_widths is None else forward_widths
    feedback = AXI4LITE_CORE_FEEDBACK_WIDTHS if feedback_widths is None else feedback_widths
    channels = {**forward, **feedback}
    expected = {'clk_i': ('input', 1), 'rst_ni': ('input', 1)}
    for prefix in ('', 'DATA_'):
        expected.update({prefix + name: ('output' if name in forward
                                          else 'input', width)
                         for name, width in channels.items()})
    mapped_count = 2 * len(channels)
    if not isinstance(mapping, dict) or set(mapping) != set(expected) - {'clk_i', 'rst_ni'}:
        raise ValueError(f'{label} named Dual requires exactly {mapped_count} mapped adapter ports')
    observed = {}
    for row in ports:
        direction, name, width = row[:3]
        key = name.casefold() if vhdl else name
        if key in observed:
            raise ValueError(f'{label} named Dual has duplicate port {name}')
        observed[key] = (('input' if direction == 'in' else 'output'
                          if direction == 'out' else direction), width, row[3] if vhdl else None)
    canonical = {name.casefold() if vhdl else name: (name, direction, width)
                 for name, (direction, width) in expected.items()}
    if set(observed) != set(canonical):
        raise ValueError(f'{label} named Dual requires exactly {mapped_count + 2} core endpoints')
    for key, (name, direction, width) in canonical.items():
        actual_direction, actual_width, type_str = observed[key]
        if actual_direction != direction or actual_width != width:
            raise ValueError(f'{label} named Dual requires {name} {direction} width {width}')
        if name in ('clk_i', 'rst_ni'):
            if vhdl and re.fullmatch('std_logic', type_str.strip(), re.IGNORECASE) is None:
                raise ValueError(f'{label} named Dual requires {name} input std_logic')
            if not vhdl and clock_widths.get(name) != [1]:
                raise ValueError(f'{label} named Dual requires resolved one-bit {name}')


def _validate_axi4lite_named_single_complete(ports, mapping, *, vhdl=False,
                                              clock_widths=None) -> None:
    """Check the processed named Single header, including clock and reset."""
    expected = {'clk_i': ('input', 1), 'rst_ni': ('input', 1)}
    expected.update({name: ('output', width)
                     for name, width in AXI4LITE_FORWARD_WIDTHS.items()})
    expected.update({name: ('input', width)
                     for name, width in AXI4LITE_CORE_FEEDBACK_WIDTHS.items()})
    if not isinstance(mapping, dict) or set(mapping) != set(expected) - {'clk_i', 'rst_ni'}:
        raise ValueError('AXI-Lite named Single requires exactly 19 mapped adapter ports')
    observed = {}
    for row in ports:
        direction, name, width = row[:3]
        key = name.casefold() if vhdl else name
        if key in observed:
            raise ValueError(f'AXI-Lite named Single has duplicate port {name}')
        observed[key] = (('input' if direction == 'in' else 'output'
                          if direction == 'out' else direction), width,
                         row[3] if vhdl else None)
    canonical = {name.casefold() if vhdl else name: (name, direction, width)
                 for name, (direction, width) in expected.items()}
    if set(observed) != set(canonical):
        raise ValueError('AXI-Lite named Single requires exactly 21 core endpoints')
    for key, (name, direction, width) in canonical.items():
        actual_direction, actual_width, type_str = observed[key]
        if actual_direction != direction or actual_width != width:
            raise ValueError(f'AXI-Lite named Single requires {name} {direction} width {width}')
        if name in ('clk_i', 'rst_ni'):
            if vhdl and re.fullmatch('std_logic', type_str.strip(), re.IGNORECASE) is None:
                raise ValueError(f'AXI-Lite named Single requires {name} input std_logic')
            if not vhdl and clock_widths.get(name) != [1]:
                raise ValueError(f'AXI-Lite named Single requires resolved one-bit {name}')


def _validate_ahb_single_mapping(ports: list[tuple[str, str, int]],
                                 mapping: dict) -> None:
    """Admit the exact selected 32-bit AHB Single core endpoint contract."""
    if not isinstance(mapping, dict):
        raise ValueError('AHB selected binding requires an explicit mapping')
    observed = {}
    for direction, name, width in ports:
        if name in observed:
            raise ValueError(f'AHB selected binding has duplicate port {name}')
        observed[name] = (direction, width)
    if set(observed) != set(AHB_SINGLE_PORTS):
        raise ValueError('AHB selected binding requires the exact 13 core ports')
    for name, expected in AHB_SINGLE_PORTS.items():
        if observed[name] != expected:
            raise ValueError(f'AHB selected binding requires {name} {expected[0]} width {expected[1]}')
        if name in ('clk_i', 'rst_ni'):
            if name in mapping:
                raise ValueError(f'AHB selected binding reserves {name} for clock/reset')
            continue
        if mapping.get(name) != name:
            raise ValueError(f'AHB selected binding requires {name} mapped to itself')
        if sum(value == name for value in mapping.values()) != 1:
            raise ValueError(f'AHB selected binding has ambiguous mapping for {name}')
    if set(mapping) != set(AHB_SINGLE_PORTS) - {'clk_i', 'rst_ni'}:
        raise ValueError('AHB selected binding rejects unmodeled mapping keys')


def _validate_ahb_single_sv(ports_block: str, mapping: dict) -> None:
    """Resolve only simple ANSI SV declarations, including grouped names."""
    cleaned = re.sub(r'/\*.*?\*/|//[^\n]*', '', ports_block, flags=re.S)
    ports = []
    direction = None
    width = 1
    for chunk in _split_top_level_commas(cleaned):
        declaration = re.fullmatch(
            r'\s*(?:(input|output)\s+)?(?:(?:logic|wire|reg)\s+)?'
            r'(?:\[\s*(\d+)\s*:\s*(\d+)\s*\]\s*)?([A-Za-z_]\w*)\s*',
            chunk, re.IGNORECASE)
        if declaration is None:
            raise ValueError('AHB selected binding requires resolved flat SV ports')
        selected_direction, msb, lsb, name = declaration.groups()
        if selected_direction is not None:
            direction = selected_direction.lower()
            width = 1
        if msb is not None:
            width = abs(int(msb) - int(lsb)) + 1
        if direction is None:
            raise ValueError('AHB selected binding requires explicit SV port direction')
        ports.append((direction, name, width))
    _validate_ahb_single_mapping(ports, mapping)


def _validate_ahb_single_vhdl(ports: list[tuple[str, str, int, str]],
                              mapping: dict) -> None:
    resolved = []
    for direction, name, _width, type_str in ports:
        scalar = re.fullmatch(r'std_logic', type_str.strip(), re.IGNORECASE)
        vector = re.fullmatch(
            r'std_logic_vector\s*\(\s*(\d+)\s+downto\s*0\s*\)',
            type_str.strip(), re.IGNORECASE)
        if scalar:
            width = 1
        elif vector:
            width = int(vector[1]) + 1
        else:
            raise ValueError(f'AHB selected binding requires resolved std_logic port {name}')
        resolved.append(({'in': 'input', 'out': 'output'}.get(direction, direction),
                         name, width))
    _validate_ahb_single_mapping(resolved, mapping)


def _vhdl_literal(expression) -> str:
    """Translate simple Verilog/JSON constants into legal VHDL."""
    value = str(expression).strip()
    if value in {'0', '1'}:
        return f"'{value}'"
    binary = re.fullmatch(r"(\d+)'[bB]([01xXzZ_]+)", value)
    if binary:
        bits = binary.group(2).replace('_', '').upper()
        return f'"{bits}"' if len(bits) > 1 else f"'{bits}'"
    return value


def _vhdl_assignment(target: str, expression) -> str:
    """Render a legal VHDL assignment, including LLM-style case mappings."""
    value = str(expression).strip()
    case_match = re.fullmatch(r'case\s+([A-Za-z_]\w*)\s+(.+)', value, re.DOTALL)
    if case_match:
        selector = case_match.group(1)
        branches = re.findall(
            r'when\s+(.+?)\s*=>\s*(.+?)(?:;|$)',
            case_match.group(2),
            flags=re.DOTALL | re.IGNORECASE,
        )
        if branches:
            choices = [
                f'  {_vhdl_literal(result.strip())} when {choice.strip()}'
                for choice, result in branches
            ]
            return f'with {selector} select\n{target} <=\n' + ',\n'.join(choices) + ';'
    if value in {'0', '1'} and VHDL_WRAPPER_SIGNAL_WIDTHS.get(target, 1) > 1:
        return f"{target} <= (others => '{value}');"
    return f'{target} <= {_vhdl_literal(value)};'


def _vhdl_record_input_connection(port: str, fields: dict) -> str:
    """Render explicitly named input record members as a VHDL aggregate."""
    if not fields:
        raise ValueError(f'Empty VHDL record connection for {port}')
    members = []
    for name, expression in fields.items():
        if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*', name):
            raise ValueError(f'Invalid VHDL record member for {port}: {name!r}')
        if not isinstance(expression, str) or not expression.strip() or '\n' in expression or ';' in expression:
            raise ValueError(f'Invalid VHDL record expression for {port}.{name}')
        members.append(f'{name} => {expression.strip()}')
    return '(' + ', '.join(members) + ')'


def is_identifier(tok):
    return bool(re.match(r'^[A-Za-z_]\w*$', tok))


def clean_token(tok):
    # remove leading/trailing whitespace
    tok = tok.strip()
    tok = tok.replace('(', '')
    tok = tok.replace(')', '')
    tok = tok.replace('[', '')
    tok = tok.replace(']', '')
    tok = tok.replace('{', '')
    tok = tok.replace('}', '')
    tok = tok.replace(';', '')
    return tok


def get_signals_to_create(expression: str):
    # split using operators as delimiters defineds in OPERATORS
    pattern = r'(' + '|'.join(re.escape(op) for op in OPERATORS) + r')'
    tokens = re.split(pattern, expression)

    tokens = [clean_token(tok) for tok in tokens]

    # remove whitespace and filter out empty tokens
    tokens = [tok.strip() for tok in tokens if is_identifier(tok)]
    return tokens


def create_signals_to_declare(signal_list, ports) -> str:
    """Gera declarações 'logic' para sinais com base em lista de sinais e portas (direction, name, width)."""
    # Mapeia nome da porta para largura
    port_widths = {p[1]: p[2] for p in ports}

    lines = []
    for signal in signal_list:
        width = port_widths.get(signal, 0)
        if width <= 1:
            lines.append(f'logic {signal};')
        else:
            lines.append(f'logic [{width-1}:0] {signal};')

    return '\n'.join(lines) + '\n'


def parse_parameters(params_block: str):
    """Extrai parâmetros de um bloco #( ... ) tolerando expressões complexas."""
    params = []
    if not params_block:
        return params

    # divide o bloco em "declarações de parâmetro" no nível superior
    param_entries = re.findall(
        r'parameter\s+[^,()]+(?:,[^,()]+)*', params_block, re.DOTALL
    )
    if not param_entries:  # fallback simples
        param_entries = params_block.split(',')

    for entry in param_entries:
        m = re.match(
            r'\s*parameter\s+([A-Za-z_]\w*)\s*=\s*(.+)', entry.strip()
        )
        if not m:
            continue
        name = m.group(1).strip()
        value = m.group(2).strip().rstrip(',')  # remove vírgulas de separação

        # balanceamento básico de {}
        if value.count('{') != value.count('}'):
            value = '0'
        elif '{' in value and '}' in value:
            # ainda pode ter concatenação complexa, protege
            if re.search(r'\{.*\{.*\}.*\}', value):  # nested braces
                value = '0'

        params.append((name, value))
    return params


def _split_top_level_separators(s: str, separator: str = ','):
    """Divide por separadores de nível superior (ignora conteúdo aninhado e strings)."""
    parts, cur = [], []
    depth_paren = depth_brack = 0
    in_squote = in_dquote = esc = False
    for ch in s:
        if esc:
            cur.append(ch)
            esc = False
            continue
        if ch == '\\':
            cur.append(ch)
            esc = True
            continue
        if ch == "'" and not in_dquote:
            in_squote = not in_squote
            cur.append(ch)
            continue
        if ch == '"' and not in_squote:
            in_dquote = not in_dquote
            cur.append(ch)
            continue
        if in_squote or in_dquote:
            cur.append(ch)
            continue
        if ch == '[':
            depth_brack += 1
            cur.append(ch)
            continue
        if ch == ']':
            depth_brack = max(0, depth_brack - 1)
            cur.append(ch)
            continue
        if ch == '(':
            depth_paren += 1
            cur.append(ch)
            continue
        if ch == ')':
            depth_paren = max(0, depth_paren - 1)
            cur.append(ch)
            continue
        if ch == separator and depth_brack == 0 and depth_paren == 0:
            part = ''.join(cur).strip()
            if part:
                parts.append(part)
            cur = []
            continue
        cur.append(ch)
    last = ''.join(cur).strip()
    if last:
        parts.append(last)
    return parts


def _split_top_level_commas(s: str):
    return _split_top_level_separators(s, ',')


def _split_top_level_semicolons(s: str):
    return _split_top_level_separators(s, ';')


def _extract_balanced_parentheses(text: str, open_index: int):
    """Return the text inside a balanced parenthesized block and its end."""
    if open_index >= len(text) or text[open_index] != '(':
        return None, None

    depth = 0
    in_string = False
    escaped = False
    for index in range(open_index, len(text)):
        char = text[index]
        if escaped:
            escaped = False
            continue
        if char == '\\' and in_string:
            escaped = True
            continue
        if char == '"':
            in_string = not in_string
            continue
        if in_string:
            continue
        if char == '(':
            depth += 1
        elif char == ')':
            depth -= 1
            if depth == 0:
                return text[open_index + 1:index], index + 1
    return None, None


def _extract_verilog_module_header(code: str):
    """Extract a module name plus balanced parameter and port blocks."""
    module_match = re.search(r'\bmodule\s+([A-Za-z_]\w*)', code)
    if not module_match:
        return None

    module_name = module_match.group(1)
    cursor = module_match.end()

    # SystemVerilog permits package imports between the module name and #(...).
    while True:
        cursor_match = re.match(r'\s*', code[cursor:])
        cursor += cursor_match.end()
        if not re.match(r'import\b', code[cursor:]):
            break
        semicolon = code.find(';', cursor)
        if semicolon == -1:
            return None
        cursor = semicolon + 1

    cursor_match = re.match(r'\s*', code[cursor:])
    cursor += cursor_match.end()
    params_block = ''
    if cursor < len(code) and code[cursor] == '#':
        cursor += 1
        cursor_match = re.match(r'\s*', code[cursor:])
        cursor += cursor_match.end()
        params_block, cursor = _extract_balanced_parentheses(code, cursor)
        if params_block is None:
            return None

    cursor_match = re.match(r'\s*', code[cursor:])
    cursor += cursor_match.end()
    ports_block, cursor = _extract_balanced_parentheses(code, cursor)
    if ports_block is None:
        return None

    return module_name, params_block, ports_block


def _extract_vhdl_entity_ports_block(code: str, entity_name: str | None = None):
    """Localiza `entity ... is` e extrai o bloco do `port(...)` correspondente."""
    normalized = re.sub(r'--.*$', '', code, flags=re.MULTILINE)

    if entity_name:
        entity_pattern = re.compile(
            rf'\bentity\s+{re.escape(entity_name)}\s+is\b', re.IGNORECASE
        )
    else:
        entity_pattern = re.compile(
            r'\bentity\s+([A-Za-z_]\w*)\s+is\b', re.IGNORECASE
        )

    entity_match = entity_pattern.search(normalized)
    if not entity_match:
        return None, None

    if entity_name is None:
        entity_name = entity_match.group(1)

    port_match = re.search(r'\bport\s*\(', normalized[entity_match.end() :], re.IGNORECASE)
    if not port_match:
        return entity_name, None

    port_start = entity_match.end() + port_match.end()
    depth = 1

    for index in range(port_start, len(normalized)):
        char = normalized[index]
        if char == '(':
            depth += 1
        elif char == ')':
            depth -= 1
            if depth == 0:
                return entity_name, normalized[port_start:index]

    return entity_name, None


def generate_instance(
    code: str,
    mapping: dict,
    second_memory: bool = False,
    instance_name: str = 'u_instancia',
    use_adapter: bool = False,
    strict_mapping: bool = False,
    axi4lite_core_feedback: bool = False,
    axi4_core_feedback: bool = False,
    ahb_single_selected: bool = False,
    axi4lite_single_complete: bool = False,
    axi4lite_dual_complete: bool = False,
    simple_axi4_single_complete: bool = False,
    simple_axi4_dual_complete: bool = False,
):
    """
    Gera uma instância Verilog/SystemVerilog a partir de um `module` (com suporte a parâmetros).
    - mapping pode conter:
        * mapping[local_name] = module_port_name  (ex.: 'sys_clk':'clk')
        * mapping[module_port_name] = "<expr>"    (ex.: 'core_sel': "4'b1111")
      Valores None são ignorados.
    - Entradas sem match -> 1'b0
    - Entradas terminadas em _en ou _valid -> 1'b1
    - Debug/trace inputs -> 1'b0
    - Saídas/inout sem match -> ()
    - strict_mapping=True: binding a required controller output to a bare
      identifier that is not a port of the module raises ValueError instead
      of silently mutating the mapping and falling back to the default assign.
    """
    header = _extract_verilog_module_header(code)
    if not header:
        raise ValueError(
            'Unable to locate module header (module ... #( ... )? ( ... );).'
        )

    module_name, params_block, ports_block = header
    if ahb_single_selected:
        if not use_adapter or second_memory:
            raise ValueError('AHB selected binding requires adapter Single')
        _validate_ahb_single_sv(ports_block, mapping)

    # -----------------------
    # parse parâmetros (parameter ...)
    # -----------------------
    params = parse_parameters(params_block)
    # params = []
    # if params_block:
    #     for pname, pval in re.findall(
    #         r'parameter\s+([A-Za-z_]\w*)\s*=\s*([^,)+]+)', params_block
    #     ):
    #         params.append((pname.strip(), pval.strip()))

    # -----------------------
    # parse portas
    # -----------------------
    # A direction immediately after a source comment starts a new declaration.
    # Otherwise the comment masks ``input`` and the previous port's direction
    # is inherited (for example PicoRV32's Wishbone reset input after outputs).
    ports_block = re.sub(r'/\*.*?\*/|//[^\n]*', '', ports_block, flags=re.S)
    chunks = _split_top_level_commas(ports_block)
    ports = []
    current_dir = None
    selected_declaration_widths = {}

    for chunk in chunks:
        s = chunk.strip()
        if not s:
            continue

        # Detecta direção
        dm = re.match(r'^(input|output|inout)\b(.*)$', s, re.IGNORECASE)
        if dm:
            current_dir = dm.group(1).lower()
            rest = dm.group(2).strip()
        else:
            if current_dir is None:
                continue
            rest = s

        # Packed dimensions can contain identifiers such as l2_slices_p. They
        # describe the port type and must not be emitted as additional ports.
        ranges = re.findall(r'\[[^\]]+\]', rest)
        declaration_without_ranges = re.sub(r'\[[^\]]+\]', ' ', rest)
        identifiers = [
            token
            for token in re.findall(r'[A-Za-z_]\w*', declaration_without_ranges)
            if token.lower() not in TYPE_WORDS
        ]
        if not identifiers:
            continue
        name = identifiers[-1]
        width = 1
        resolved_width = True
        for range_str in ranges:
            width_match = re.fullmatch(r'\[\s*(\d+)\s*:\s*(\d+)\s*\]', range_str)
            if width_match:
                msb = int(width_match.group(1))
                lsb = int(width_match.group(2))
                width *= abs(msb - lsb) + 1
            else:
                resolved_width = False
        if (name in AXI4LITE_CORE_FEEDBACK_WIDTHS or
                name in AXI4LITE_DATA_FEEDBACK_WIDTHS or
                name in AXI4_CORE_FEEDBACK_WIDTHS or
                name in AXI4_DATA_FEEDBACK_WIDTHS or
                (axi4_core_feedback and
                 (name in AXI4_SV_FORWARD_WIDTHS or
                  (second_memory and name.startswith('DATA_') and
                   name[5:] in AXI4_SV_FORWARD_WIDTHS))) or
                ((axi4lite_single_complete or axi4lite_dual_complete or
                  simple_axi4_single_complete or simple_axi4_dual_complete) and
                 name in ('clk_i', 'rst_ni')) or
                (axi4lite_core_feedback and
                 (name in AXI4LITE_FORWARD_WIDTHS or
                  (second_memory and name.startswith('DATA_') and
                   name[5:] in AXI4LITE_FORWARD_WIDTHS)))):
            # An unpacked dimension after the port name is not a flat bus.
            # Unknown packed bounds must not silently become width one.
            name_end = re.search(rf'\b{re.escape(name)}\b', rest).end()
            if '[' in rest[name_end:]:
                resolved_width = False
            selected_declaration_widths.setdefault(name, []).append(
                width if resolved_width else None)
        ports.append((current_dir, name, width))

    if axi4lite_single_complete:
        if not (axi4lite_core_feedback and not second_memory and use_adapter):
            raise ValueError('AXI-Lite named Single requires selected adapter Single')
        _validate_axi4lite_named_single_complete(
            ports, mapping, clock_widths=selected_declaration_widths)
    if axi4lite_dual_complete:
        if not (axi4lite_core_feedback and second_memory and use_adapter):
            raise ValueError('AXI-Lite named Dual requires selected adapter Dual')
        _validate_named_dual_complete(
            ports, mapping, clock_widths=selected_declaration_widths)
    if simple_axi4_single_complete:
        if not (axi4_core_feedback and not second_memory and use_adapter):
            raise ValueError('simple AXI4 named Single requires selected adapter Single')
        _validate_simple_axi4_named_single_complete(
            ports, mapping, clock_widths=selected_declaration_widths)
    if simple_axi4_dual_complete:
        if not (axi4_core_feedback and second_memory and use_adapter):
            raise ValueError('simple AXI4 named Dual requires selected adapter Dual')
        _validate_named_dual_complete(
            ports, mapping, clock_widths=selected_declaration_widths,
            forward_widths=AXI4_SV_FORWARD_WIDTHS,
            feedback_widths=AXI4_CORE_FEEDBACK_WIDTHS, label='simple AXI4')

    # The selected SV AXI-Lite opt-in needs each adapter's outputs
    # connected to Processor inputs. Require the exact authored wire names so
    # this exception cannot turn an arbitrary identifier into a wrapper net.
    feedback_widths = (dict(AXI4_CORE_FEEDBACK_WIDTHS) if axi4_core_feedback
                       else dict(AXI4LITE_CORE_FEEDBACK_WIDTHS))
    if second_memory:
        feedback_widths.update(AXI4_DATA_FEEDBACK_WIDTHS if axi4_core_feedback
                               else AXI4LITE_DATA_FEEDBACK_WIDTHS)
    feedback_ports = tuple(feedback_widths)
    if axi4lite_core_feedback or axi4_core_feedback:
        feedback_label = 'simple AXI4' if axi4_core_feedback else 'AXI-Lite core'
        if not use_adapter:
            raise ValueError('selected AXI feedback requires an adapter')
        if second_memory and axi4lite_core_feedback:
            for reserved in ('core_err', 'data_mem_err'):
                if (any(name == reserved for _, name, _ in ports)
                        or reserved in mapping
                        or any(isinstance(value, str) and
                               re.search(rf'\b{reserved}\b', value)
                               for value in mapping.values())):
                    raise ValueError(f'AXI-Lite dual reserves {reserved} for a one-bit error input')
        for signal in feedback_ports:
            if mapping.get(signal) != signal:
                raise ValueError(f'{feedback_label} feedback requires {signal} mapped to itself')
            matches = [direction for direction, name, _ in ports if name == signal]
            if matches != ['input']:
                raise ValueError(f'{feedback_label} feedback requires one input port {signal}')
            actual_widths = selected_declaration_widths.get(signal)
            expected_width = feedback_widths[signal]
            if actual_widths != [expected_width]:
                raise ValueError(
                    f'{feedback_label} feedback requires {signal} width '
                    f'{expected_width}, got {actual_widths}')
            if sum(value == signal for value in mapping.values()) != 1:
                raise ValueError(f'{feedback_label} feedback has ambiguous mapping for {signal}')
        if axi4_core_feedback or axi4lite_core_feedback:
            forward_label = 'simple AXI4' if axi4_core_feedback else 'AXI-Lite'
            selected_forward_widths = (AXI4_SV_FORWARD_WIDTHS if axi4_core_feedback
                                       else AXI4LITE_FORWARD_WIDTHS)
            forward_widths = dict(selected_forward_widths)
            if second_memory:
                forward_widths.update({
                    'DATA_' + name: width
                    for name, width in selected_forward_widths.items()
                })
            if axi4_core_feedback:
                allowed_ports = set(feedback_ports) | set(forward_widths)
                for _, name, _ in ports:
                    if (name.upper().startswith(('AXI_', 'DATA_AXI_')) and
                            name not in allowed_ports):
                        raise ValueError(
                            f'simple AXI4 source port {name} is unsupported by the adapter')
            for signal, expected_width in forward_widths.items():
                if mapping.get(signal) != signal:
                    raise ValueError(
                        f'{forward_label} forward requires {signal} mapped to itself')
                matches = [direction for direction, name, _ in ports
                           if name == signal]
                if matches != ['output']:
                    raise ValueError(
                        f'{forward_label} forward requires one output port {signal}')
                actual_widths = selected_declaration_widths.get(signal)
                if actual_widths != [expected_width]:
                    raise ValueError(
                        f'{forward_label} forward requires {signal} width '
                        f'{expected_width}, got {actual_widths}')
                if sum(value == signal for value in mapping.values()) != 1:
                    raise ValueError(
                        f'{forward_label} forward has ambiguous mapping for {signal}')

    # -----------------------
    # lógica de sinais não mapeados
    # -----------------------

    controller_signals_non_open = dict(CONTROLLER_SIGNALS_NON_OPEN)

    if second_memory:
        controller_signals_non_open.update(DATA_MEM_SIGNALS_NON_OPEN)

    assign_list = []
    create_list = []
    created_signals = set()

    controller_signals_non_open_keys = list(controller_signals_non_open.keys())
    mapping_keys = list(mapping.keys())

    if not use_adapter:
        parsed_port_names = {name for _, name, _ in ports}
        for key in controller_signals_non_open_keys:
            if key not in mapping_keys:
                assign_list.append(
                    f'assign {key} = {controller_signals_non_open[key]};'
                )
            elif (
                mapping[key] is None
                or mapping[key] == ''
                or mapping[key] == 'null'
                or mapping[key] == 'None'
            ):
                assign_list.append(
                    f'assign {key} = {controller_signals_non_open[key]};'
                )
            # Sinal fruto de alucinação, não existe na lista de portas
            elif (
                isinstance(mapping[key], str)
                and is_identifier(mapping[key])
                and mapping[key] not in parsed_port_names
            ):
                if strict_mapping:
                    raise ValueError(
                        f'Strict mapping check failed: wrapper signal {key!r} '
                        f'is bound to unknown processor port identifier '
                        f'{mapping[key]!r}, which is not a declared port of '
                        f'module {module_name!r}.'
                    )
                mapping[key] = None
                assign_list.append(
                    f'assign {key} = {controller_signals_non_open.get(key, 0)};'
                )

        if (
            'data_mem_cyc' in mapping_keys
            and 'data_mem_stb' in mapping_keys
            and second_memory
        ):
            if (
                mapping['data_mem_cyc'] == mapping['data_mem_stb']
                and mapping['data_mem_cyc'] is not None
                and mapping['data_mem_cyc'] != 'null'
                and isinstance(mapping['data_mem_cyc'], str)
                and is_identifier(mapping['data_mem_cyc'])
            ):
                assign_list.append('assign data_mem_stb = data_mem_cyc;')

        if 'core_cyc' in mapping_keys and 'core_stb' in mapping_keys:
            if (
                mapping['core_cyc'] == mapping['core_stb']
                and mapping['core_cyc'] is not None
                and mapping['core_cyc'] != 'null'
                and isinstance(mapping['core_cyc'], str)
                and is_identifier(mapping['core_cyc'])
            ):
                assign_list.append('assign core_stb = core_cyc;')

        # caso a llm coloque os mesmos sinais para core e data_mem
        if (
            second_memory
            and 'core_cyc' in mapping_keys
            and 'core_stb' in mapping_keys
            and 'data_mem_cyc' in mapping_keys
            and 'data_mem_stb' in mapping_keys
        ):
            if (
                (
                    mapping['core_cyc'] == mapping['data_mem_cyc']
                    or mapping['core_stb'] == mapping['data_mem_stb']
                )
                and mapping['core_cyc'] is not None
                and mapping['core_cyc'] != 'null'
                and isinstance(mapping['core_cyc'], str)
                and is_identifier(mapping['core_cyc'])
                and mapping['core_stb'] is not None
                and mapping['core_stb'] != 'null'
                and isinstance(mapping['core_stb'], str)
                and is_identifier(mapping['core_stb'])
            ):
                assign_list.append('assign core_stb = 1;')

        # caso a llm coloque os mesmos sinais para core_we e data_we
        if 'core_we' in mapping_keys and 'data_mem_we' in mapping_keys:
            if (
                mapping['core_we'] == mapping['data_mem_we']
                and mapping['core_we'] is not None
                and mapping['core_we'] != 'null'
                and isinstance(mapping['core_we'], str)
                and is_identifier(mapping['core_we'])
            ):
                assign_list.append('assign core_we = 0;')

    # -----------------------
    # interpretar mapping
    # -----------------------
    reverse_map = {}
    const_map = {}
    port_names = [p for (_, p, _) in ports]

    for key, val in mapping.items():
        if val is None:
            continue
        if isinstance(val, str) and is_identifier(val):
            reverse_map.setdefault(val, []).append(key)
        else:
            if isinstance(key, str) and is_identifier(key):
                const_map[key] = val
                signals_to_create = get_signals_to_create(val)
                signals_to_create = [
                    s for s in signals_to_create
                    if s not in created_signals
                    and s not in PROCESSOR_CI_WISHBONE_SIGNALS
                ]
                if signals_to_create:
                    decl = create_signals_to_declare(signals_to_create, ports)
                    created_signals.update(signals_to_create)
                    create_list.append(decl)

                if (
                    key in PROCESSOR_CI_WISHBONE_SIGNALS
                    and key not in OUTPUT_SIGNALS
                ):
                    assign_list.append(f'assign {key} = {val};')
                elif key in OUTPUT_SIGNALS:
                    assign_list.append(f'assign {key} = {val};')

    # -----------------------
    # gerar instância (formatação alinhada)
    # -----------------------
    max_port_len = max((len(p) for p in port_names), default=0)
    max_param_len = max((len(p[0]) for p in params), default=0)

    lines = []
    # parâmetros
    if params:
        lines.append(f'{module_name} #(')
        for name, val in params:
            lines.append(f'    .{name:<{max_param_len}} ({val}),')
        lines[-1] = lines[-1].rstrip(',')
        lines.append(f') {instance_name} (')
    else:
        lines.append(f'{module_name} {instance_name} (')

    # portas
    for direction, port, width in ports:
        if port in const_map:
            conn = const_map[port]
        elif direction == 'input' and (
            'clk' in port.lower() or 'clock' in port.lower()
        ):
            conn = 'clk_core'
        elif direction == 'input' and (
            'rst_n' in port.lower()
            or 'reset_n' in port.lower()
            or 'rstn' in port.lower()
            or 'resetn' in port.lower()
            or 'nrst' in port.lower()
            or 'nreset' in port.lower()
            or 'rstb' in port.lower()
            or 'resetb' in port.lower()
            or 'brst' in port.lower()
            or 'breset' in port.lower()
            or 'rst_b' in port.lower()
            or 'reset_b' in port.lower()
            or 'rstz' in port.lower()
            or 'resetz' in port.lower()
            or 'zrst' in port.lower()
            or 'zreset' in port.lower()
            or 'rst_z' in port.lower()
            or 'reset_z' in port.lower()
        ):
            conn = '~rst_core'
        elif direction == 'input' and (
            'rst' in port.lower() or 'reset' in port.lower()
        ):
            conn = 'rst_core'
        elif port in reverse_map:
            mapped_wrapper = reverse_map[port][0]
            if (axi4lite_core_feedback or axi4_core_feedback) and port in feedback_ports:
                conn = port
            elif (
                direction == 'input'
                and is_identifier(mapped_wrapper)
                and mapped_wrapper not in PROCESSOR_CI_WISHBONE_SIGNALS
            ):
                conn = '0'
            elif port in created_signals:
                conn = port
                if direction == 'input':
                    if mapped_wrapper in OUTPUT_SIGNALS:
                        assign_list.append(
                            f'assign {port} = _{mapped_wrapper};'
                        )
                    else:
                        assign_list.append(
                            f'assign {port} = {mapped_wrapper};'
                        )
                else:
                    assign_list.append(f'assign {mapped_wrapper} = {port};')
            else:
                if mapped_wrapper in OUTPUT_SIGNALS:
                    conn = f'_{mapped_wrapper}'
                else:
                    conn = mapped_wrapper
        elif port in created_signals:
            conn = port
        elif direction == 'input':
            pl = port.lower()
            if 'dbg_' in pl or 'trace_' in pl or 'trc_' in pl or 'jtag' in pl:
                conn = '0'
            elif (
                pl.endswith('_en')
                or pl.endswith('_valid')
                or 'poweron' in pl
                or 'start_' in pl
            ):
                conn = '1'
            else:
                conn = '0'
        else:
            conn = ''  # outputs/inout -> vazio

        if conn != '':
            lines.append(f'    .{port:<{max_port_len}} ({conn}),')
        else:
            lines.append(f'    .{port:<{max_port_len}} (),')

    if lines:
        lines[-1] = lines[-1].rstrip(',')
    lines.append(');')

    instance_code = '\n'.join(lines)
    if axi4lite_dual_complete:
        from core.axi4lite_dual_operations import admit_selected_sv_dual_operations
        admit_selected_sv_dual_operations(
            instance_code, AXI4LITE_FORWARD_WIDTHS, AXI4LITE_CORE_FEEDBACK_WIDTHS)
    if axi4_core_feedback and second_memory and simple_axi4_dual_complete:
        from core.simple_axi4_sv_dual_operations import (
            admit_named_simple_axi4_sv_dual_operations,
        )
        admit_named_simple_axi4_sv_dual_operations(
            instance_code, AXI4_SV_FORWARD_WIDTHS, AXI4_CORE_FEEDBACK_WIDTHS)
    if axi4_core_feedback and not second_memory:
        from core.simple_axi4_sv_single_operations import (
            admit_selected_simple_axi4_sv_single_operations,
        )
        admit_selected_simple_axi4_sv_single_operations(
            instance_code, AXI4_SV_FORWARD_WIDTHS, AXI4_CORE_FEEDBACK_WIDTHS)
    if axi4lite_core_feedback and not second_memory:
        from core.axi4lite_sv_core_operations import admit_selected_axi4lite_sv_core_operations
        admit_selected_axi4lite_sv_core_operations(
            instance_code, AXI4LITE_FORWARD_WIDTHS, AXI4LITE_CORE_FEEDBACK_WIDTHS)
    return instance_code, '\n'.join(assign_list), '\n'.join(create_list)


def generate_instance_vhdl(
    code: str,
    mapping: dict,
    second_memory: bool = False,
    instance_name: str = 'u_processor',
    use_adapter: bool = False,
    generic_overrides: dict | None = None,
    source_library: str | None = None,
    axi4lite_core_feedback: bool = False,
    t02x_readonly_instruction_opt_in: bool = False,
    neorv32_record_binding_opt_in: bool = False,
    axi4_core_feedback: bool = False,
    ahb_single_selected: bool = False,
    axi4lite_single_complete: bool = False,
    axi4lite_dual_complete: bool = False,
    simple_axi4_single_complete: bool = False,
    simple_axi4_dual_complete: bool = False,
):
    """
    Generates a VHDL core instantiation from an entity declaration.
    
    Args:
        code: VHDL entity code (entity ... port (...) ...)
        mapping: Port mapping dictionary
        second_memory: Whether dual memory is enabled
        instance_name: Instance name for the component
        use_adapter: Whether bus adapters are used
        source_library: Explicit source library for direct entity binding
    
    Returns:
        tuple: (instance_code, signal_assignments, signal_declarations, component_declarations, use_clauses)
    """
    # Extract 'library' and 'use' clauses from entity code
    clauses = re.findall(r'^[ \t]*((?:library|use)[ \t]+[^;\n]+;)', code, re.MULTILINE | re.IGNORECASE)
    named_library = None
    if source_library and source_library.lower() != 'work':
        if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*', source_library):
            raise ValueError(f'Invalid VHDL source library: {source_library!r}')
        named_library = source_library
        declared_libraries = {
            name.strip().lower()
            for clause in clauses if clause.lower().startswith('library ')
            for name in clause[8:-1].split(',')
        }
        if source_library.lower() not in declared_libraries:
            clauses.insert(0, f'library {source_library};')
    use_clauses_str = '\n'.join(clauses)
    
    # Locate entity ... port ( ... ) using a permissive parser that tolerates
    # comments and VHDL formatting variations.
    entity_name, ports_block = _extract_vhdl_entity_ports_block(code)
    if not entity_name or ports_block is None:
        raise ValueError(
            'Unable to locate VHDL entity declaration (entity ... port (...) ...)'
        )

    if type(t02x_readonly_instruction_opt_in) is not bool:
        raise ValueError('T02x read-only instruction opt-in must be Boolean')
    t02x_bridge_ports = {}
    if t02x_readonly_instruction_opt_in:
        if (entity_name != 'klessydra_t0_2th_core' or not second_memory or
                use_adapter or hashlib.sha256(code.encode()).hexdigest() !=
                'df976a89dbe81d1ef3aed9efd1e64430e59bc047c52bf80b084bca50b0a0ef92'):
            raise ValueError('T02x read-only instruction opt-in requires pinned VHDL entity shape')
        if not isinstance(mapping, dict) or any(
                name not in mapping or mapping[name] is not None
                for name in ('core_we', 'core_sel', 'core_data_out')):
            raise ValueError('T02x read-only instruction opt-in requires present-null outputs')
        if mapping.get('clock_en_i') != "1'b1":
            raise ValueError('T02x read-only instruction opt-in requires authored clock_en_i')
        if mapping.get('fetch_enable_i') != "1'b1":
            raise ValueError('T02x read-only instruction opt-in requires authored fetch_enable_i')

    ports_block = ports_block or ''
    
    # Parse VHDL generics (if present) and ports
    generics = []
    clean_code = re.sub(r'--.*', '', code)
    gen_match = re.search(r'\bgeneric\s*\(', clean_code, re.IGNORECASE)
    if gen_match:
        open_paren_idx = gen_match.end() - 1
        gen_inner, end_idx = _extract_balanced_parentheses(clean_code, open_paren_idx)
        if gen_inner is not None and re.match(r'\s*;', clean_code[end_idx:]):
            gen_chunks = _split_top_level_semicolons(gen_inner)
            for g in gen_chunks:
                gm = re.match(r'\s*([A-Za-z_]\w*)\s*:\s*(.+)', g.strip())
                if gm:
                    gname = gm.group(1)
                    gtypeval = gm.group(2).strip().rstrip(';')
                    generics.append((gname, gtypeval))

    generic_overrides = generic_overrides or {}
    if type(neorv32_record_binding_opt_in) is not bool:
        raise ValueError('neorv32_record_binding_opt_in must be Boolean')
    if neorv32_record_binding_opt_in:
        from core.neorv32_record_binding import validate_renderer_selection
        validate_renderer_selection(
            code, mapping, generic_overrides, second_memory, use_adapter,
            source_library,
        )
    missing_generics = [
        name for name, declaration in generics
        if ':=' not in declaration and generic_overrides.get(name) is None
    ]
    if missing_generics:
        raise ValueError(
            f'Missing required VHDL generic values for {entity_name}: '
            f'{", ".join(missing_generics)}; provide explicit generic_map values'
        )

    # Parse VHDL ports — store full type string, not just width
    ports = []
    chunks = _split_top_level_semicolons(ports_block)
    current_dir = None
    
    for chunk in chunks:
        s = chunk.strip()
        if not s:
            continue
        
        # Match VHDL port syntax: name : direction type
        # Example: clk : in std_logic;
        # Example: data : out std_logic_vector(31 downto 0);
        port_match = re.match(
            r'^\s*([A-Za-z_]\w*(?:\s*,\s*[A-Za-z_]\w*)*)\s*:\s*'
            r'(in|out|inout)\b\s+(.+)$',
            s,
            re.IGNORECASE,
        )
        if port_match:
            direction = port_match.group(2).lower()
            type_str = port_match.group(3).strip().rstrip(';')
            
            # Extract bit width from type string for heuristic defaults later
            # std_logic => width 1
            # std_logic_vector(31 downto 0) => width 32
            width = 1
            if 'vector' in type_str.lower():
                vec_match = re.search(
                    r'\((\d+)\s+downto\s+(\d+)\)',
                    type_str,
                    re.IGNORECASE,
                )
                if vec_match:
                    msb = int(vec_match.group(1))
                    lsb = int(vec_match.group(2))
                    width = abs(msb - lsb) + 1
            
            # A declaration may contain multiple names: clk, reset : in ...
            for name in (part.strip() for part in port_match.group(1).split(',')):
                ports.append((direction, name, width, type_str))

    if ahb_single_selected:
        if not use_adapter or second_memory:
            raise ValueError('AHB selected binding requires adapter Single')
        _validate_ahb_single_vhdl(ports, mapping)

    if axi4lite_single_complete:
        if not (axi4lite_core_feedback and not second_memory and use_adapter):
            raise ValueError('AXI-Lite named Single requires selected adapter Single')
        _validate_axi4lite_named_single_complete(ports, mapping, vhdl=True)
    if axi4lite_dual_complete:
        if not (axi4lite_core_feedback and second_memory and use_adapter):
            raise ValueError('AXI-Lite named Dual requires selected adapter Dual')
        _validate_named_dual_complete(ports, mapping, vhdl=True)
    if simple_axi4_single_complete:
        if not (axi4_core_feedback and not second_memory and use_adapter):
            raise ValueError('simple AXI4 named Single requires selected adapter Single')
        _validate_simple_axi4_named_single_complete(ports, mapping, vhdl=True)
    if simple_axi4_dual_complete:
        if not (axi4_core_feedback and second_memory and use_adapter):
            raise ValueError('simple AXI4 named Dual requires selected adapter Dual')
        _validate_named_dual_complete(
            ports, mapping, vhdl=True,
            forward_widths=AXI4_VHDL_SIMPLE_FORWARD_WIDTHS,
            feedback_widths=AXI4_CORE_FEEDBACK_WIDTHS, label='simple AXI4')

    if axi4lite_core_feedback and axi4_core_feedback:
        raise ValueError('Select only one AXI feedback profile')
    if axi4lite_core_feedback or axi4_core_feedback:
        feedback_label = ('VHDL simple AXI4' if axi4_core_feedback
                          else 'VHDL AXI-Lite core')
        if not use_adapter or not isinstance(mapping, dict):
            raise ValueError(f'{feedback_label} feedback requires an adapter and a mapping')
        feedback_widths = (dict(AXI4_CORE_FEEDBACK_WIDTHS) if axi4_core_feedback
                           else dict(AXI4LITE_CORE_FEEDBACK_WIDTHS))
        if second_memory and axi4_core_feedback:
            feedback_widths.update(AXI4_DATA_FEEDBACK_WIDTHS)
        if second_memory and axi4lite_core_feedback:
            feedback_widths.update(AXI4LITE_DATA_FEEDBACK_WIDTHS)
        for signal, expected_width in feedback_widths.items():
            if mapping.get(signal) != signal:
                raise ValueError(f'{feedback_label} feedback requires {signal} mapped to itself')
            if sum(isinstance(value, str) and value.casefold() == signal.casefold()
                   for value in mapping.values()) != 1:
                raise ValueError(f'{feedback_label} feedback has ambiguous mapping for {signal}')
            matches = [(direction, name, type_str) for direction, name, _, type_str in ports
                       if name.casefold() == signal.casefold()]
            if (len(matches) != 1 or matches[0][0] != 'in' or
                    matches[0][1].casefold() != signal.casefold()):
                raise ValueError(f'{feedback_label} feedback requires one input port {signal}')
            type_str = matches[0][2].strip()
            if expected_width == 1:
                width_ok = re.fullmatch(r'std_logic', type_str, re.IGNORECASE) is not None
            else:
                bounds = re.fullmatch(
                    r'std_logic_vector\s*\(\s*(\d+)\s+downto\s*(\d+)\s*\)',
                    type_str, re.IGNORECASE,
                )
                width_ok = bool(bounds and int(bounds.group(1)) == expected_width - 1
                                and int(bounds.group(2)) == 0)
            if not width_ok:
                raise ValueError(
                    f'{feedback_label} feedback requires {signal} width {expected_width} '
                    'with a resolved std_logic type'
                )
        if axi4lite_core_feedback:
            if second_memory:
                # The selected dual profile owns both AXI-Lite request roles
                # and the adapter clock/reset wires.
                for reserved in ('DATA_ACLK', 'DATA_ARESETN'):
                    if any(name.casefold() == reserved.casefold() for _, name, _, _ in ports):
                        raise ValueError(f'VHDL AXI-Lite dual reserves {reserved} for the adapter')
                for signal in ('clk_i', 'rst_ni'):
                    matches = [(direction, type_str) for direction, name, _, type_str in ports
                               if name.casefold() == signal.casefold()]
                    if matches != [('in', 'std_logic')]:
                        raise ValueError(f'VHDL AXI-Lite dual requires one {signal} input std_logic')
            profile_label = 'VHDL AXI-Lite dual' if second_memory else 'VHDL AXI-Lite core'
            for prefix in (('', 'DATA_') if second_memory else ('',)):
                for name, expected_width in AXI4LITE_FORWARD_WIDTHS.items():
                    signal = prefix + name
                    if mapping.get(signal) != signal:
                        raise ValueError(f'{profile_label} requires {signal} mapped to itself')
                    if sum(isinstance(value, str) and value.casefold() == signal.casefold()
                           for value in mapping.values()) != 1:
                        raise ValueError(f'{profile_label} has ambiguous mapping for {signal}')
                    matches = [(direction, type_str) for direction, port, _, type_str in ports
                               if port.casefold() == signal.casefold()]
                    if len(matches) != 1 or matches[0][0] != 'out':
                        raise ValueError(f'{profile_label} requires one output port {signal}')
                    type_str = matches[0][1].strip()
                    if expected_width == 1:
                        width_ok = re.fullmatch(r'std_logic', type_str, re.IGNORECASE) is not None
                    else:
                        bounds = re.fullmatch(
                            r'std_logic_vector\s*\(\s*(\d+)\s+downto\s*(\d+)\s*\)',
                            type_str, re.IGNORECASE,
                        )
                        width_ok = bool(bounds and int(bounds.group(1)) == expected_width - 1
                                        and int(bounds.group(2)) == 0)
                    if not width_ok:
                        raise ValueError(
                            f'{profile_label} requires {signal} width {expected_width} '
                            'with a resolved std_logic type'
                        )
        if axi4_core_feedback:
            role_prefixes = ('', 'DATA_') if second_memory else ('',)
            allowed_axi_ports = {name.casefold() for name in feedback_widths}
            allowed_axi_ports.update(
                (prefix + name).casefold()
                for prefix in role_prefixes
                for name in AXI4_VHDL_SIMPLE_FORWARD_WIDTHS
            )
            for _direction, port, _width, _type_str in ports:
                folded = port.casefold()
                if (folded.startswith(('axi_', 'data_axi_')) and
                        folded not in allowed_axi_ports):
                    raise ValueError(
                        f'VHDL simple AXI4 selected profile has unsupported port {port}')
            for signal in ('clk_i', 'rst_ni'):
                matches = [(direction, type_str.strip()) for direction, name, _, type_str
                           in ports if name.casefold() == signal]
                if len(matches) != 1 or matches[0][0] != 'in' or (
                        re.fullmatch('std_logic', matches[0][1], re.IGNORECASE) is None):
                    raise ValueError(f'VHDL simple AXI4 selected profile requires one {signal} input std_logic')
            for prefix in role_prefixes:
                for name, expected_width in AXI4_VHDL_SIMPLE_FORWARD_WIDTHS.items():
                    signal = prefix + name
                    if mapping.get(signal) != signal:
                        raise ValueError(f'VHDL simple AXI4 selected profile requires {signal} mapped to itself')
                    if sum(isinstance(value, str) and value.casefold() == signal.casefold()
                           for value in mapping.values()) != 1:
                        raise ValueError(f'VHDL simple AXI4 selected profile has ambiguous mapping for {signal}')
                    matches = [(direction, type_str.strip()) for direction, port, _, type_str
                               in ports if port.casefold() == signal.casefold()]
                    if len(matches) != 1 or matches[0][0] != 'out':
                        raise ValueError(f'VHDL simple AXI4 selected profile requires one output port {signal}')
                    type_str = matches[0][1]
                    if expected_width == 1:
                        width_ok = re.fullmatch('std_logic', type_str, re.IGNORECASE) is not None
                    else:
                        bounds = re.fullmatch(
                            r'std_logic_vector\s*\(\s*(\d+)\s+downto\s*(\d+)\s*\)',
                            type_str, re.IGNORECASE,
                        )
                        width_ok = bool(bounds and int(bounds.group(1)) == expected_width - 1
                                        and int(bounds.group(2)) == 0)
                    if not width_ok:
                        raise ValueError(
                            f'VHDL simple AXI4 selected profile requires {signal} width {expected_width} '
                            'with a resolved std_logic type')
    
    feedback_port_names = ({name.casefold(): name for name in feedback_widths}
                           if axi4lite_core_feedback or axi4_core_feedback else {})
    selected_forward_port_names = (
        {(prefix + name).casefold(): prefix + name
         for prefix in (('', 'DATA_') if second_memory else ('',))
         for name in AXI4_VHDL_SIMPLE_FORWARD_WIDTHS}
        if axi4_core_feedback else {})

    # Apply same signal mapping logic as Verilog
    controller_signals_non_open = dict(CONTROLLER_SIGNALS_NON_OPEN)
    if second_memory:
        controller_signals_non_open.update(DATA_MEM_SIGNALS_NON_OPEN)
    
    assign_list = []
    create_list = []
    created_signals = set()
    
    # Generate component declaration and port map
    port_names = [p[1] for p in ports]
    max_port_len = max((len(p) for p in port_names), default=0)

    # Connection prompts use wrapper_signal -> processor_port. Preserve the
    # older processor_port -> expression form as a fallback, but build the
    # reverse lookup required for component port maps.
    processor_to_wrapper = {}
    expression_port_bridges = {}
    port_details = {name: (direction, width, type_str) for direction, name, width, type_str in ports}
    for wrapper_signal, processor_signal in mapping.items():
        if (
            wrapper_signal in PROCESSOR_CI_WISHBONE_SIGNALS
            and isinstance(processor_signal, str)
            and is_identifier(processor_signal)
            and processor_signal in port_names
        ):
            processor_to_wrapper.setdefault(processor_signal, []).append(
                wrapper_signal
            )
        elif (
            wrapper_signal in PROCESSOR_CI_WISHBONE_SIGNALS
            and processor_signal not in (None, '', 'null', 'None')
        ):
            expression = str(processor_signal)
            for port_name, (direction, _width, type_str) in port_details.items():
                if direction != 'out' or not re.search(rf'\b{re.escape(port_name)}\b', expression):
                    continue
                bridge = f'{port_name}_processorci_bridge'
                expression_port_bridges[port_name] = bridge
                if bridge not in created_signals:
                    create_list.append(f'  signal {bridge} : {type_str};')
                    created_signals.add(bridge)
                expression = re.sub(
                    rf'\b{re.escape(port_name)}\b', bridge, expression
                )
            assign_list.append(_vhdl_assignment(wrapper_signal, expression))

    def wrapper_connection(signal_name: str) -> str:
        return {
            'core_data_in': 'core_data_in_mux',
            'core_ack': 'core_ack_mux',
            'data_mem_data_in': 'data_mem_data_in_mux',
            'data_mem_ack': 'data_mem_ack_mux',
        }.get(signal_name, signal_name)

    for wrapper_signals in processor_to_wrapper.values():
        primary = wrapper_signals[0]
        for alias in wrapper_signals[1:]:
            assign_list.append(f'{alias} <= {primary};')

    if t02x_readonly_instruction_opt_in:
        # Deliberate public output policy for the reviewed instruction-read
        # path. The latter two values are opt-in tie-offs, not source-derived
        # requirements of the selected verification memory.
        from core.t02x_held_bridge import T02X_PORTS, render_t02x_held_bridge
        t02x_bridge_ports = T02X_PORTS
        bridge_declarations, bridge_logic = render_t02x_held_bridge()
        create_list.append(bridge_declarations)
        assign_list.append(bridge_logic)
        assign_list.extend((
            "core_we <= '0';",
            "core_sel <= (others => '1');",
            "core_data_out <= (others => '0');",
        ))
    if neorv32_record_binding_opt_in:
        from core.neorv32_record_binding import render_record_bridge
        declarations, bridge = render_record_bridge()
        create_list.append(declarations)
        assign_list.append(bridge)
    
    # Build component declaration using exact type strings from entity
    comp_lines = []
    comp_lines.append(f'component {entity_name} is')
    if generics:
        comp_lines.append('  generic (')
        for i, (gname, gtypeval) in enumerate(generics):
            comma = ';' if i != len(generics) - 1 else ''
            comp_lines.append(f'    {gname} : {gtypeval}{comma}')
        comp_lines.append('  );')
    comp_lines.append('  port (')
    for i, (direction, port, width, type_str) in enumerate(ports):
        comma = ';' if i != len(ports) - 1 else ''
        # Use exact type string from entity
        comp_lines.append(f'    {port} : {direction} {type_str}{comma}')
    comp_lines.append('  );')
    comp_lines.append(f'end component;')

    # Build instantiation using component
    lines = []
    if named_library:
        lines.append(f'{instance_name} : entity {named_library}.{entity_name}')
    else:
        lines.append(f'{instance_name} : {entity_name}')
    selected_generics = [
        (name, generic_overrides[name])
        for name, _declaration in generics
        if name in generic_overrides
    ]
    if selected_generics:
        lines.append('  generic map (')
        for index, (name, value) in enumerate(selected_generics):
            comma = ',' if index != len(selected_generics) - 1 else ''
            lines.append(f'    {name} => {str(value).lower()}{comma}')
        lines.append('  )')
    lines.append('  port map (')
    
    for i, (direction, port, width, type_str) in enumerate(ports):
        conn = ''
        is_last = i == len(ports) - 1

        def zero_literal(port_width: int, port_type: str) -> str:
            if port_width > 1 or 'vector' in port_type.lower():
                return f"(others => '0')"
            return "'0'"
        
        # Clock detection
        if t02x_readonly_instruction_opt_in and port in ('clock_en_i', 'fetch_enable_i'):
            conn = "'1'"
        elif port in t02x_bridge_ports:
            conn = t02x_bridge_ports[port]
        elif direction == 'in' and ('clk' in port.lower() or 'clock' in port.lower()):
            conn = 'clk_core'
        # Reset detection
        elif direction == 'in' and (
            'rst_n' in port.lower()
            or 'reset_n' in port.lower()
            or 'rstn' in port.lower()
            or 'resetn' in port.lower()
            or 'nrst' in port.lower()
            or 'nreset' in port.lower()
            or 'rstb' in port.lower()
            or 'resetb' in port.lower()
            or 'brst' in port.lower()
            or 'breset' in port.lower()
            or 'rst_b' in port.lower()
            or 'reset_b' in port.lower()
            or 'rstz' in port.lower()
            or 'resetz' in port.lower()
            or 'zrst' in port.lower()
            or 'zreset' in port.lower()
            or 'rst_z' in port.lower()
            or 'reset_z' in port.lower()
        ):
            conn = 'not rst_core'
        elif direction == 'in' and (
            'rst' in port.lower() or 'reset' in port.lower()
        ):
            conn = 'rst_core'
        elif port.casefold() in feedback_port_names:
            conn = feedback_port_names[port.casefold()]
        elif port.casefold() in selected_forward_port_names:
            conn = selected_forward_port_names[port.casefold()]
        elif port in expression_port_bridges:
            conn = expression_port_bridges[port]
        elif port in processor_to_wrapper:
            mapped_wrapper = processor_to_wrapper[port][0]
            wrapper_width = VHDL_WRAPPER_SIGNAL_WIDTHS.get(mapped_wrapper)
            if wrapper_width and width > 1 and width != wrapper_width:
                bridge = f'{port}_processorci_bridge'
                conn = bridge
                if bridge not in created_signals:
                    create_list.append(f'  signal {bridge} : {type_str};')
                    created_signals.add(bridge)
                if direction == 'out':
                    assign_list.append(
                        f'{mapped_wrapper} <= std_logic_vector('
                        f'resize(unsigned({bridge}), {wrapper_width}));'
                    )
                elif direction == 'in':
                    source = wrapper_connection(mapped_wrapper)
                    assign_list.append(
                        f'{bridge} <= std_logic_vector('
                        f'resize(unsigned({source}), {width}));'
                    )
            else:
                conn = wrapper_connection(mapped_wrapper)
        elif port in mapping:
            if isinstance(mapping[port], dict):
                if direction != 'in':
                    raise ValueError(f'VHDL record connection requires an input port: {port}')
                conn = _vhdl_record_input_connection(port, mapping[port])
            elif mapping[port] is None or mapping[port] == '' or mapping[port] == 'null':
                conn = ''
            else:
                conn = str(mapping[port])
        elif direction == 'in':
            pl = port.lower()
            # The existing fallback can form a bit/vector literal. Records,
            # integers and other types need an explicit connection expression.
            if not re.fullmatch(
                r'(?:std_(?:u)?logic|bit)(?:_vector(?:\s*\(.*\))?)?',
                type_str.strip(), re.IGNORECASE | re.DOTALL,
            ):
                raise ValueError(
                    f'Unsupported unmapped VHDL input {port} : {type_str}; '
                    'provide an explicit connections mapping'
                )
            # Wishbone input signal mapping (for simulation)
            wb_input_mapping = {
                'wb_dat_in': 'core_data_in',
                'wb_ack_in': 'core_ack',
            }
            if port in wb_input_mapping:
                conn = wb_input_mapping[port]
            elif 'dbg_' in pl or 'trace_' in pl or 'trc_' in pl or 'jtag' in pl:
                conn = 'open'
            elif (
                pl.endswith('_en')
                or pl.endswith('_valid')
                or 'poweron' in pl
                or 'start_' in pl
            ):
                conn = "'1'" if width <= 1 else f"(others => '1')"
            else:
                conn = zero_literal(width, type_str)
        else:
            # For outputs in simulation mode, map Wishbone/-like signals to wrapper ports
            wb_mapping = {
                'wb_adr_out': 'core_addr',
                'wb_sel_out': 'core_sel',
                'wb_cyc_out': 'core_cyc',
                'wb_stb_out': 'core_stb',
                'wb_we_out': 'core_we',
                'wb_dat_out': 'core_data_out',
                'wb_dat_in': 'core_data_in',
                'wb_ack_in': 'core_ack',
            }
            if port in wb_mapping:
                conn = wb_mapping[port]
            else:
                conn = ''
        
        if conn:
            comma = ',' if not is_last else ' '
            lines.append(f'    {port:<{max_port_len}} => {conn}{comma}')
        else:
            comma = ',' if not is_last else ' '
            lines.append(f'    {port:<{max_port_len}} => open{comma}')
    
    lines.append('  );')

    component_declarations = '' if named_library else '\n'.join(comp_lines)
    instance_code = '\n'.join(lines)
    if axi4lite_dual_complete:
        from core.axi4lite_dual_operations import admit_selected_vhdl_dual_operations
        admit_selected_vhdl_dual_operations(
            instance_code, AXI4LITE_FORWARD_WIDTHS, AXI4LITE_CORE_FEEDBACK_WIDTHS)
    if t02x_readonly_instruction_opt_in:
        from core.t02x_typed_operations import admit_selected_t02x_pure_operations
        admit_selected_t02x_pure_operations(instance_code, '\n'.join(assign_list))
    if neorv32_record_binding_opt_in:
        from core.neorv32_scalar_operations import admit_rendered_scalar_operations
        admit_rendered_scalar_operations(instance_code)
    if axi4_core_feedback and not second_memory:
        from core.simple_axi4_vhdl_single_operations import (
            admit_selected_simple_axi4_vhdl_single_operations,
        )
        admit_selected_simple_axi4_vhdl_single_operations(
            instance_code, AXI4_VHDL_SIMPLE_FORWARD_WIDTHS, AXI4_CORE_FEEDBACK_WIDTHS)
    if simple_axi4_dual_complete:
        from core.simple_axi4_vhdl_dual_operations import (
            admit_selected_simple_axi4_vhdl_dual_operations,
        )
        admit_selected_simple_axi4_vhdl_dual_operations(
            instance_code, AXI4_VHDL_SIMPLE_FORWARD_WIDTHS, AXI4_CORE_FEEDBACK_WIDTHS)
    if axi4lite_core_feedback and not second_memory:
        from core.axi4lite_vhdl_core_operations import admit_selected_axi4lite_vhdl_core_operations
        admit_selected_axi4lite_vhdl_core_operations(
            instance_code, AXI4LITE_FORWARD_WIDTHS, AXI4LITE_CORE_FEEDBACK_WIDTHS)

    return (
        instance_code,
        '\n'.join(assign_list),
        '\n'.join(create_list),
        component_declarations,
        use_clauses_str,
    )


def generate_wrapper(
    cpu_name: str,
    instance_code: str,
    bus_type: str,
    second_memory: bool,
    output_dir='outputs',
    signal_mappings: str = '',
    create_signals: str = '',
    is_vhdl: bool = False,
    decoupled_write_opt_in: bool = False,
    axi4lite_single_alignment_guard: bool = False,
    accepted_handshake_opt_in: bool = False,
    simple_axi4_single_alignment_guard: bool = False,
    ahb_single_opt_in: bool = False,
    ahb_single_only_runtime_guard: bool = False,
    template_dir: str | os.PathLike[str] | None = None,
):
    if type(decoupled_write_opt_in) is not bool:
        raise ValueError('decoupled_write_opt_in must be a Boolean')
    if decoupled_write_opt_in and bus_type != 'AXI-Lite':
        raise ValueError('decoupled_write_opt_in requires AXI-Lite')
    if type(axi4lite_single_alignment_guard) is not bool or (
            axi4lite_single_alignment_guard and
            (not decoupled_write_opt_in or bus_type != 'AXI-Lite' or second_memory)):
        raise ValueError('axi4lite_single_alignment_guard requires selected AXI-Lite Single')
    if type(accepted_handshake_opt_in) is not bool or (
            accepted_handshake_opt_in and
            bus_type != 'AXI'):
        raise ValueError('accepted_handshake_opt_in requires SV or VHDL AXI')
    if type(simple_axi4_single_alignment_guard) is not bool or (
            simple_axi4_single_alignment_guard and
            (not accepted_handshake_opt_in or bus_type != 'AXI' or second_memory)):
        raise ValueError('simple_axi4_single_alignment_guard requires selected AXI Single')
    if type(ahb_single_opt_in) is not bool or (ahb_single_opt_in and
            (bus_type != 'AHB' or second_memory)):
        raise ValueError('ahb_single_opt_in requires AHB Single')
    if type(ahb_single_only_runtime_guard) is not bool or (
            ahb_single_only_runtime_guard and not ahb_single_opt_in):
        raise ValueError('ahb_single_only_runtime_guard requires selected AHB Single')
    loader = FileSystemLoader(TEMPLATES_DIR if template_dir is None else template_dir)
    env = (Environment(loader=loader) if template_dir is None
           else SandboxedEnvironment(loader=loader))
    
    # Choose template based on HDL type
    template_name = 'wrapper_vhdl.j2' if is_vhdl else 'wrapper_sv.j2'
    template = env.get_template(template_name)

    logger.info(f'Bus type: {bus_type}, Second memory: {second_memory}, HDL: {"VHDL" if is_vhdl else "SystemVerilog"}')

    adapter = ''
    adapter_declarations = ''

    if is_vhdl:
        # Select VHDL adapters
        if bus_type == 'AHB':
            adapter = ahb_adapter_vhd
            if second_memory:
                adapter += '\n' + ahb_data_adapter_vhd
            if ahb_single_opt_in:
                old = '    DATA_WIDTH => 32\n  )\n  port map ('
                new = ('    DATA_WIDTH => 32,\n'
                       '    HOLD_SINGLE_REQUEST => true,\n'
                       '    REQUIRE_VALID_HTRANS => true'
                       + (',\n    SINGLE_ONLY_RUNTIME_GUARD => true'
                          if ahb_single_only_runtime_guard else '') + '\n'
                       '  )\n  port map (')
                if adapter.count(old) != 1:
                    raise ValueError('VHDL AHB Single generic boundary changed')
                adapter = adapter.replace(old, new, 1)
                adapter_declarations, boundary, instance = adapter.partition(
                    'ahb2wb_inst :')
                if not boundary or adapter.count(boundary) != 1:
                    raise ValueError('VHDL AHB Single declaration boundary changed')
                adapter = boundary + instance
        elif bus_type == 'AXI':
            adapter = axi4_adapter_vhd
            if second_memory:
                adapter += '\n' + axi4_data_adapter_vhd
            if accepted_handshake_opt_in:
                def selected_axi4_instance(source: str, marker: str,
                                           role: str) -> tuple[str, str]:
                    declarations, boundary, instance = source.partition(marker)
                    if not boundary or source.count(marker) != 1:
                        raise ValueError(f'VHDL simple AXI4 {role} instance boundary changed')
                    old = '    ID_WIDTH   => 4\n  )\n  port map ('
                    new = ('    ID_WIDTH   => 4,\n'
                           '    ACCEPTED_HANDSHAKE_OPT_IN => true'
                           + (',\n    SINGLE_ALIGNED_ADDR_GUARD => true'
                              if simple_axi4_single_alignment_guard else '') + '\n'
                           '  )\n  port map (')
                    if instance.count(old) != 1:
                        raise ValueError(f'VHDL simple AXI4 {role} generic boundary changed')
                    instance = boundary + instance.replace(old, new, 1)
                    wishbone = (
                        {'WB_CYC': 'core_cyc', 'WB_STB': 'core_stb',
                         'WB_WE': 'core_we', 'WB_ADDR': 'core_addr',
                         'WB_WDATA': 'core_data_out', 'WB_SEL': 'core_sel',
                         'WB_RDATA': 'core_data_in', 'WB_ACK': 'core_ack'}
                        if role == 'core' else
                        {'WB_CYC': 'data_mem_cyc', 'WB_STB': 'data_mem_stb',
                         'WB_WE': 'data_mem_we', 'WB_ADDR': 'data_mem_addr',
                         'WB_WDATA': 'data_mem_data_out', 'WB_SEL': 'data_mem_sel',
                         'WB_RDATA': 'data_mem_data_in', 'WB_ACK': 'data_mem_ack'}
                    )
                    for port, signal in wishbone.items():
                        if (len(re.findall(rf'\b{port}\s*=>', instance)) != 1 or
                                len(re.findall(rf'\b{port}\s*=>\s*{signal}\b',
                                               instance)) != 1):
                            raise ValueError(f'VHDL simple AXI4 {role} {port} binding changed')
                    return declarations, instance

                core_declarations, core_instance = selected_axi4_instance(
                    axi4_adapter_vhd, 'u_axi4_to_wishbone_simple :', 'core')
                if second_memory:
                    data_declarations, data_instance = selected_axi4_instance(
                        axi4_data_adapter_vhd, 'u_data_axi4_to_wishbone_simple :',
                        'data')
                    adapter_declarations = core_declarations + '\n' + data_declarations
                    adapter = core_instance + '\n' + data_instance
                else:
                    adapter_declarations = core_declarations
                    adapter = core_instance
        elif bus_type == 'AXI-Lite':
            adapter = axi4_lite_adapter_vhd
            if second_memory:
                if decoupled_write_opt_in:
                    def selected_instance(source: str, marker: str) -> tuple[str, str]:
                        declarations, boundary, instance = source.partition(marker)
                        if not boundary or source.count(marker) != 1:
                            raise ValueError('VHDL AXI-Lite dual adapter instance boundary changed')
                        old = '    DATA_WIDTH => 32\n  )\n  port map ('
                        new = ('    DATA_WIDTH => 32,\n'
                               '    DECOUPLED_WRITE_OPT_IN => true\n'
                               '  )\n  port map (')
                        if instance.count(old) != 1:
                            raise ValueError('VHDL AXI-Lite dual adapter generic boundary changed')
                        return declarations, boundary + instance.replace(old, new, 1)

                    core_decl, core_instance = selected_instance(
                        axi4_lite_adapter_vhd, 'u_AXI4Lite_to_Wishbone :')
                    data_decl, data_instance = selected_instance(
                        axi4_lite_data_adapter_vhd, 'u_data_AXI4Lite_to_Wishbone :')
                    for old, new, instance in (
                        ("wb_err_i => '0'", 'wb_err_i => core_err', core_instance),
                        ("wb_err_i => '0'", 'wb_err_i => data_mem_err', data_instance),
                    ):
                        if instance.count(old) != 1:
                            raise ValueError('VHDL AXI-Lite dual error binding changed')
                    core_instance = core_instance.replace("wb_err_i => '0'", 'wb_err_i => core_err', 1)
                    data_instance = data_instance.replace("wb_err_i => '0'", 'wb_err_i => data_mem_err', 1)
                    adapter_declarations = core_decl + '\n' + data_decl
                    adapter = ('DATA_ACLK <= clk_core;\n'
                               'DATA_ARESETN <= not rst_core;\n'
                               + core_instance + '\n' + data_instance)
                else:
                    adapter += '\n' + axi4_lite_data_adapter_vhd
            else:
                adapter_declarations, instance_marker, instance_body = adapter.partition(
                    'u_AXI4Lite_to_Wishbone :'
                )
                adapter = instance_marker + instance_body
                if decoupled_write_opt_in:
                    old = '    DATA_WIDTH => 32\n  )\n  port map ('
                    new = ('    DATA_WIDTH => 32,\n'
                           '    DECOUPLED_WRITE_OPT_IN => true'
                           + (',\n    SINGLE_ALIGNED_ADDR_GUARD => true'
                              if axi4lite_single_alignment_guard else '')
                           + '\n  )\n  port map (')
                    if adapter.count(old) != 1:
                        raise ValueError('VHDL AXI-Lite core adapter generic boundary changed')
                    adapter = adapter.replace(old, new, 1)
    else:
        # Select Verilog adapters
        if bus_type == 'AHB':
            adapter = ahb_adapter
            if second_memory:
                adapter += '\n' + ahb_data_adapter
            if ahb_single_opt_in:
                if adapter.count('logic        HRESP;') != 1:
                    raise ValueError('SV AHB Single HRESP declaration changed')
                adapter = adapter.replace('logic        HRESP;',
                                          'logic [1:0]  HRESP;', 1)
                old = '    .DATA_WIDTH(32)\n) ahb2wb_inst ('
                new = ('    .DATA_WIDTH(32),\n'
                       "    .HOLD_SINGLE_REQUEST(1'b1),\n"
                       "    .REQUIRE_VALID_HTRANS(1'b1)"
                       + (",\n    .SINGLE_ONLY_RUNTIME_GUARD(1'b1)"
                          if ahb_single_only_runtime_guard else '') + '\n'
                       ') ahb2wb_inst (')
                if adapter.count(old) != 1:
                    raise ValueError('SV AHB Single parameter boundary changed')
                adapter = adapter.replace(old, new, 1)
        elif bus_type == 'AXI':
            adapter = axi4_adapter
            if second_memory:
                adapter += '\n' + axi4_data_adapter
            if accepted_handshake_opt_in:
                def selected_axi4_instance(source: str, instance: str,
                                           ack: str) -> str:
                    old = f'    .ID_WIDTH             (4)\n) {instance} ('
                    new = ('    .ID_WIDTH             (4),\n'
                           '    .ACCEPTED_HANDSHAKE_OPT_IN (1)'
                           + (",\n    .SINGLE_ALIGNED_ADDR_GUARD (1)"
                              if simple_axi4_single_alignment_guard else '') + '\n'
                           f') {instance} (')
                    terminal = f'.WB_ACK               ({ack}),'
                    if source.count(old) != 1 or source.count(terminal) != 1:
                        raise ValueError('simple SV AXI4 selected instance boundary changed')
                    return source.replace(old, new, 1).replace(
                        terminal, f'.WB_ACK               ({ack})', 1)

                adapter = selected_axi4_instance(
                    axi4_adapter, 'u_axi4_to_wishbone_simple', 'core_ack')
                if second_memory:
                    adapter += '\n' + selected_axi4_instance(
                        axi4_data_adapter, 'u_data_axi4_to_wishbone_simple',
                        'data_mem_ack')
        elif bus_type == 'AXI-Lite':
            adapter = axi4_lite_adapter
            if second_memory:
                adapter += '\n' + axi4_lite_data_adapter
            if decoupled_write_opt_in:
                for instance in (('u_AXI4Lite_to_Wishbone', 'u_data_AXI4Lite_to_Wishbone')
                                 if second_memory else ('u_AXI4Lite_to_Wishbone',)):
                    old = f'    .DATA_WIDTH           (32)\n) {instance} ('
                    new = ('    .DATA_WIDTH           (32),\n'
                           '    .DECOUPLED_WRITE_OPT_IN (1)'
                           + (',\n    .SINGLE_ALIGNED_ADDR_GUARD (1)'
                              if axi4lite_single_alignment_guard else '')
                           + '\n'
                           f') {instance} (')
                    if adapter.count(old) != 1:
                        raise ValueError(f'SV AXI-Lite {instance} parameter boundary changed')
                    adapter = adapter.replace(old, new, 1)
                if second_memory:
                    for old, new in (
                        ('.ACLK                 (DATA_ACLK)',
                         '.ACLK                 (clk_core)'),
                        ('.ARESETN              (DATA_ARESETN)',
                         '.ARESETN              (~rst_core)'),
                    ):
                        if adapter.count(old) != 1:
                            raise ValueError('SV AXI-Lite data clock/reset boundary changed')
                        adapter = adapter.replace(old, new, 1)
                    for ack, error in (('core_ack', 'core_err'),
                                       ('data_mem_ack', 'data_mem_err')):
                        boundary = (rf'(\.wb_ack_i[ ]+\({ack}\),[^\n]*\n[ ]*)'
                                    r'\.wb_err_i[ ]+\(0\)')
                        if len(re.findall(boundary, adapter)) != 1:
                            raise ValueError(f'SV AXI-Lite dual {ack} error role boundary changed')
                        adapter = re.sub(
                            boundary,
                            lambda found: found.group(1) + f'.wb_err_i             ({error})',
                            adapter, count=1,
                        )

    # instance_code may be a tuple when VHDL: (instance, assign_list, create_signals, component_declarations, use_clauses)
    component_declarations = ''
    use_clauses = ''
    processor_instance = instance_code
    if is_vhdl and isinstance(instance_code, tuple):
        # Unpack: instance_code, assign_list, create_signals, component_declarations, use_clauses
        processor_instance = instance_code[0]
        if len(instance_code) > 3:
            component_declarations = instance_code[3]
        if len(instance_code) > 4:
            use_clauses = instance_code[4]

    context = {
            'simulation': is_vhdl,
            'processor_instance': processor_instance,
            'bus_type': bus_type,
            'second_memory': second_memory,
            'vhdl_dual_error_ports': is_vhdl and bus_type == 'AXI-Lite'
                and second_memory and decoupled_write_opt_in,
            'sv_dual_error_ports': not is_vhdl and bus_type == 'AXI-Lite'
                and second_memory and decoupled_write_opt_in,
            'bus_adapter': adapter,
            'bus_adapter_declarations': adapter_declarations,
            'signal_mappings': signal_mappings,
            'create_signals': create_signals,
            'component_declarations': component_declarations,
            'use_clauses': use_clauses,
        }
    if template_dir is None:
        output = template.render(context)
    else:
        chunks = []
        size = 0
        for chunk in template.generate(context):
            size += len(chunk.encode('utf-8'))
            if size > 2 * 1024 * 1024:
                raise ValueError('staged template output exceeds byte limit')
            chunks.append(chunk)
        output = ''.join(chunks)

    os.makedirs(output_dir, exist_ok=True)

    # Choose output extension based on HDL type
    output_ext = 'vhd' if is_vhdl else 'sv'
    output_path = f'{output_dir}/{cpu_name}.{output_ext}'

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(output)
