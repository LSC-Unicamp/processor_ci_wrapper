import os
import re
import logging
from typing import List, Dict, Set

logger = logging.getLogger(__name__)


def _stable_topo_sort(nodes: List[str], adj: Dict[str, Set[str]]) -> List[str]:
    """Stable topological sort.

    Preserves the input (caller) order for files that are incomparable (no
    dependency path between them). Among the currently-available (zero
    indegree) files, the one earliest in the input is emitted first. Files
    involved in a cycle are appended at the end in input order so every input
    file appears exactly once in the output.
    """
    index = {n: i for i, n in enumerate(nodes)}
    indeg: Dict[str, int] = {n: 0 for n in nodes}
    for n in nodes:
        for m in adj[n]:
            if m in indeg:
                indeg[m] += 1

    available = sorted([n for n in nodes if indeg[n] == 0], key=lambda n: index[n])
    ordered: List[str] = []
    while available:
        n = available.pop(0)
        ordered.append(n)
        for m in adj[n]:
            if m in indeg:
                indeg[m] -= 1
                if indeg[m] == 0:
                    available.append(m)
        available.sort(key=lambda n: index[n])

    if len(ordered) != len(nodes):
        remaining = [n for n in nodes if n not in ordered]
        logger.warning(
            'Topological sort incomplete: %d file(s) have circular dependencies',
            len(remaining),
        )
        ordered.extend(remaining)

    return ordered


def _order_sv_files(
    files: List[str], repo_root: str | None = None
) -> List[str]:
    """
    Order SystemVerilog files based on concrete dependency edges only.

    Reorders the caller-supplied list only when a concrete dependency edge is
    detected:
      * a file imports a package declared in another file, or
      * a file instantiates a module declared in another file.

    Incomparable files keep their caller (input) order via a stable topological
    sort. There is no packages-first or other priority sorting, and when no
    ``repo_root`` is supplied (files cannot be read) the input order is
    preserved unchanged.
    """
    if not repo_root or not files:
        return list(files)

    logger.debug('Ordering %d SV files with repo_root: %s', len(files), repo_root)

    pkg_decl_re = re.compile(
        r'^\s*package\s+(\w+)\s*;', re.MULTILINE | re.IGNORECASE
    )
    import_re = re.compile(
        r'^\s*import\s+([a-zA-Z_]\w*)\s*::\s*\*\s*;',
        re.MULTILINE | re.IGNORECASE,
    )
    import_list_re = re.compile(
        r'^\s*import\s+([^;]+);', re.MULTILINE | re.IGNORECASE
    )
    namespace_ref_re = re.compile(
        r'\b([a-zA-Z_]\w+)::[a-zA-Z_]\w+', re.MULTILINE
    )

    # Regex to detect module declarations
    module_decl_re = re.compile(
        r'^\s*module\s+([a-zA-Z_]\w*)', re.MULTILINE | re.IGNORECASE
    )

    def _read(file_path: str) -> str:
        try:
            if os.path.isabs(file_path):
                path = file_path
            else:
                path = os.path.join(repo_root, file_path)
            with open(path, 'r', encoding='utf-8', errors='ignore') as fh:
                return fh.read()
        except Exception as e:
            logger.debug('Could not read file %s: %s', file_path, e)
            return ''

    pkg_to_file: Dict[str, str] = {}
    module_to_file: Dict[str, str] = {}
    file_to_imports: Dict[str, Set[str]] = {f: set() for f in files}
    file_to_instantiations: Dict[str, Set[str]] = {f: set() for f in files}

    # First pass: detect package and module declarations
    for f in files:
        text = _read(f)
        if not text:
            continue

        for m in pkg_decl_re.finditer(text):
            pkg_to_file[m.group(1)] = f
            break  # one package per file

        for m in module_decl_re.finditer(text):
            module_to_file[m.group(1)] = f
            break  # one module per file

    logger.debug(
        'Detected %d package(s) and %d module(s)',
        len(pkg_to_file),
        len(module_to_file),
    )

    keywords = {
        'module', 'endmodule', 'if', 'else', 'case', 'for', 'while',
        'initial', 'always', 'always_comb', 'always_ff', 'assign',
        'logic', 'reg', 'wire', 'input', 'output', 'inout',
        'parameter', 'localparam', 'function', 'task', 'generate',
        'endgenerate', 'begin', 'end', 'return',
    }

    # Second pass: detect imports and module instantiations
    for f in files:
        text = _read(f)
        if not text:
            continue

        # Package imports
        for m in import_re.finditer(text):
            file_to_imports[f].add(m.group(1))

        for m in import_list_re.finditer(text):
            for seg in m.group(1).split(','):
                seg = seg.strip()
                if '::' in seg:
                    pkg = seg.split('::', 1)[0].strip()
                    if re.match(r'^[a-zA-Z_]\w*$', pkg):
                        file_to_imports[f].add(pkg)

        for m in namespace_ref_re.finditer(text):
            pkg = m.group(1)
            if pkg in pkg_to_file:
                file_to_imports[f].add(pkg)

        # Module instantiations (only against known, foreign modules)
        for module_name in module_to_file:
            if module_to_file[module_name] == f:
                continue
            if module_name in keywords:
                continue
            pattern = rf'^\s*{re.escape(module_name)}\s+(?:#|\w+\s*\()'
            if re.search(pattern, text, re.MULTILINE):
                file_to_instantiations[f].add(module_name)

    # Build dependency graph: provider -> consumer (provider must come first)
    nodes = list(files)
    adj: Dict[str, Set[str]] = {f: set() for f in nodes}

    for f, imports in file_to_imports.items():
        for pkg in imports:
            provider = pkg_to_file.get(pkg)
            if provider and provider != f and f not in adj[provider]:
                adj[provider].add(f)
                logger.debug(
                    'SV dependency: %s must come before %s (package %s)',
                    os.path.basename(provider),
                    os.path.basename(f),
                    pkg,
                )

    for f, instantiated in file_to_instantiations.items():
        for module_name in instantiated:
            provider = module_to_file.get(module_name)
            if provider and provider != f and f not in adj[provider]:
                adj[provider].add(f)
                logger.debug(
                    'SV dependency: %s must come before %s (module %s)',
                    os.path.basename(provider),
                    os.path.basename(f),
                    module_name,
                )

    return _stable_topo_sort(nodes, adj)


def _order_vhdl_files(
    files: List[str], repo_root: str | None = None
) -> List[str]:
    """
    Order VHDL files for GHDL compilation compatibility based on concrete
    dependency edges only.

    Reorders the caller-supplied list only when a concrete dependency edge is
    detected:
      * a file uses a package declared in another (work/custom) library, or
      * a file instantiates an entity declared in another file.

    Incomparable files keep their caller (input) order via a stable topological
    sort. There is no packages-first or other priority sorting, and when no
    ``repo_root`` is supplied (files cannot be read) the input order is
    preserved unchanged.
    """
    if not repo_root or not files:
        return list(files)

    logger.info(
        'Ordering %d VHDL files for GHDL compilation compatibility',
        len(files),
    )

    # VHDL patterns (case-insensitive)
    pkg_decl_re = re.compile(
        r'^\s*package\s+(\w+)\s+is\b', re.MULTILINE | re.IGNORECASE
    )
    entity_decl_re = re.compile(
        r'^\s*entity\s+(\w+)\s+is\b', re.MULTILINE | re.IGNORECASE
    )
    # Use clause: use <library>.<package>.<item> or use <library>.<package>.all
    use_clause_re = re.compile(
        r'^\s*use\s+(\w+)\.(\w+)(?:\.(\w+))?', re.MULTILINE | re.IGNORECASE
    )
    # Direct entity instantiation: <instance_name> : entity <library>.<entity_name>
    entity_inst_re = re.compile(
        r'^\s*\w+\s*:\s*entity\s+(\w+)\.(\w+)', re.MULTILINE | re.IGNORECASE
    )
    # Component declaration and instantiation
    component_re = re.compile(
        r'^\s*component\s+(\w+)\b', re.MULTILINE | re.IGNORECASE
    )
    comp_inst_re = re.compile(
        r'^\s*\w+\s*:\s*(\w+)\s+(?:port|generic)\s+map',
        re.MULTILINE | re.IGNORECASE,
    )

    def _read(file_path: str) -> str:
        try:
            if os.path.isabs(file_path):
                path = file_path
            else:
                path = os.path.join(repo_root, file_path)
            with open(path, 'r', encoding='utf-8', errors='ignore') as fh:
                return fh.read()
        except Exception as e:
            logger.debug('Could not read file %s: %s', file_path, e)
            return ''

    pkg_to_file: Dict[str, str] = {}
    entity_to_file: Dict[str, str] = {}
    file_to_packages: Dict[str, Set[str]] = {f: set() for f in files}
    file_to_entities_used: Dict[str, Set[str]] = {f: set() for f in files}

    # First pass: detect package and entity declarations
    for f in files:
        text = _read(f)
        if not text:
            continue

        for m in pkg_decl_re.finditer(text):
            pkg_to_file[m.group(1).lower()] = f
            break

        for m in entity_decl_re.finditer(text):
            entity_to_file[m.group(1).lower()] = f
            break

    logger.debug(
        'Detected %d package(s) and %d entity(ies)',
        len(pkg_to_file),
        len(entity_to_file),
    )

    # Second pass: detect package uses and entity instantiations
    for f in files:
        text = _read(f)
        if not text:
            continue

        for m in use_clause_re.finditer(text):
            library = m.group(1).lower()
            package = m.group(2).lower()
            if library in ['ieee', 'std']:
                continue
            if package in pkg_to_file:
                file_to_packages[f].add(f'{library}.{package}')

        for m in entity_inst_re.finditer(text):
            library = m.group(1).lower()
            entity = m.group(2).lower()
            if library in ['ieee', 'std']:
                continue
            if entity in entity_to_file:
                file_to_entities_used[f].add(entity)

        # Component instantiation against known entities
        components_in_file = set()
        for m in component_re.finditer(text):
            components_in_file.add(m.group(1).lower())

        for m in comp_inst_re.finditer(text):
            comp_name = m.group(1).lower()
            if (
                comp_name in entity_to_file
                and comp_name not in components_in_file
            ):
                file_to_entities_used[f].add(comp_name)

    # Build dependency graph: provider -> consumer
    nodes = list(files)
    adj: Dict[str, Set[str]] = {f: set() for f in nodes}

    for f, packages in file_to_packages.items():
        for lib_pkg in packages:
            _, pkg = lib_pkg.split('.', 1) if '.' in lib_pkg else (None, lib_pkg)
            provider = pkg_to_file.get(pkg)
            if provider and provider != f and f not in adj[provider]:
                adj[provider].add(f)
                logger.debug(
                    'VHDL dependency: %s must come before %s (package %s)',
                    os.path.basename(provider),
                    os.path.basename(f),
                    pkg,
                )

    for f, entities in file_to_entities_used.items():
        for entity in entities:
            provider = entity_to_file.get(entity)
            if provider and provider != f and f not in adj[provider]:
                adj[provider].add(f)
                logger.debug(
                    'VHDL dependency: %s must come before %s (entity %s)',
                    os.path.basename(provider),
                    os.path.basename(f),
                    entity,
                )

    return _stable_topo_sort(nodes, adj)
