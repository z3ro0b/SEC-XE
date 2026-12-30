from __future__ import annotations
from domain.entities import *
from catalogs.symbol_catalog import SymbolCatalog
from catalogs.literal_catalog import LiteralCatalog
from catalogs.block_catalog import ProgramBlockCatalog
from engine.expression_evaluator import ExpressionError

class FirstPassProcessor:
    """Build control sections, assign locations, and populate symbols/literals/blocks."""
    def __init__(self, opcode_catalog, operand_decoder, constant_decoder, expression_evaluator):
        self.opcodes = opcode_catalog
        self.operands = operand_decoder
        self.constants = constant_decoder
        self.expressions = expression_evaluator
        self.instruction_set = InstructionSet.SIC_XE
        self._deferred: list[tuple[SymbolEntry, SourceStatement, int]] = []

    def run(self, lines, instruction_set: InstructionSet, diagnostics: DiagnosticCollection) -> FirstPassResult:
        self.instruction_set = instruction_set
        self._deferred.clear()
        meaningful = next((line for line in lines if not line.is_comment_or_blank), None)
        start = meaningful if meaningful and meaningful.operation == "START" else None
        start_address = self._start_address(start, diagnostics) if start else 0
        section = self._new_section(start.label or "" if start else "", start_address)
        sections = [section]
        end_statement = None

        for line in lines:
            if end_statement is not None:
                self._add_line(line, section, 0)
                continue
            if line.operation == "CSECT" and instruction_set is InstructionSet.SIC_XE:
                self._finish_section(section, diagnostics)
                if not line.label:
                    diagnostics.error(line.line_number, "CSECT needs a name")
                section = self._new_section(line.label or "", 0)
                sections.append(section)
            if line.operation == "START" and line is not start:
                diagnostics.error(line.line_number, "START must be the first statement")
            self._process_line(line, section, diagnostics)
            if line.operation == "END":
                end_statement = line

        self._finish_section(section, diagnostics)
        self._set_first_executable_address(sections[0], end_statement, diagnostics)
        return FirstPassResult(instruction_set, sections)

    def _new_section(self, name: str, start_address: int) -> ControlSectionInfo:
        section = ControlSectionInfo(name, start_address)
        section.symbols = SymbolCatalog()
        section.literals = LiteralCatalog(self.constants)
        section.blocks = ProgramBlockCatalog()
        return section

    @staticmethod
    def _add_line(line: SourceStatement, section: ControlSectionInfo, size: int,
                  instruction: InstructionSpec | None = None, is_literal: bool = False):
        block = section.blocks.current
        section.lines.append(IntermediateStatement(
            source=line, block_number=block.number, block_offset=block.location_counter,
            size=size, format=size if instruction else 0, instruction=instruction, is_literal=is_literal))

    def _process_line(self, line: SourceStatement, section: ControlSectionInfo, diagnostics: DiagnosticCollection):
        if line.is_comment_or_blank:
            self._add_line(line, section, 0)
            return
        self._define_label(line, section, diagnostics)
        instruction = self.opcodes.get(line.operation or "")
        if instruction is not None:
            size = self._instruction_size(line, instruction, diagnostics)
            self._collect_literal(line, section, diagnostics)
            self._add_line(line, section, size, instruction)
            section.blocks.advance(size)
        else:
            self._process_directive(line, section, diagnostics)

    def _define_label(self, line: SourceStatement, section: ControlSectionInfo, diagnostics: DiagnosticCollection):
        if not line.label or line.operation in ("START", "CSECT", "EQU"):
            return
        block = section.blocks.current
        self._add_symbol(SymbolEntry(line.label, block.location_counter, block.number,
                                     SymbolRelocation.RELATIVE, line.line_number), section, diagnostics)

    @staticmethod
    def _add_symbol(symbol: SymbolEntry, section: ControlSectionInfo, diagnostics: DiagnosticCollection):
        if not section.symbols.add(symbol):
            diagnostics.error(symbol.line_number, f"Duplicate or invalid symbol '{symbol.name}'")

    def _process_directive(self, line: SourceStatement, section: ControlSectionInfo, diagnostics: DiagnosticCollection):
        operation = line.operation
        xe_only = operation in ("CSECT", "EXTDEF", "EXTREF", "BASE", "NOBASE")
        if xe_only and self.instruction_set is InstructionSet.SIC:
            diagnostics.error(line.line_number, f"{operation} needs SIC/XE")
            self._add_line(line, section, 0)
            return
        if operation in ("BYTE", "WORD", "RESB", "RESW"):
            size = self._data_size(line, section, diagnostics)
            self._add_line(line, section, size)
            section.blocks.advance(size)
            return
        if operation == "USE":
            section.blocks.use(line.operand)
        elif operation == "EQU":
            self._process_equ(line, section, diagnostics)
        elif operation in ("EXTDEF", "EXTREF"):
            self._process_external_names(line, section, diagnostics)
        elif operation == "LTORG":
            self._add_line(line, section, 0)
            self._place_literals(section)
            return
        elif operation in ("START", "END", "CSECT", "BASE", "NOBASE"):
            pass
        else:
            diagnostics.error(line.line_number, f"Unknown instruction '{operation}'")
        self._add_line(line, section, 0)

    def _process_equ(self, line: SourceStatement, section: ControlSectionInfo, diagnostics: DiagnosticCollection):
        if not line.label or not line.operand:
            diagnostics.error(line.line_number, "EQU needs a label and an operand")
            return
        block = section.blocks.current
        symbol = SymbolEntry(line.label, 0, block.number, SymbolRelocation.ABSOLUTE, line.line_number)
        if line.operand.strip() == "*":
            symbol.value, symbol.kind = block.location_counter, SymbolRelocation.RELATIVE
        else:
            evaluated = self._evaluate(line, section, block.location_counter, block.number, False, diagnostics)
            if evaluated is None:
                return
            if evaluated.kind is ExpressionKind.DEFERRED:
                symbol.is_resolved = False
                self._deferred.append((symbol, line, block.location_counter))
            else:
                self._set_symbol_value(symbol, evaluated, diagnostics)
        self._add_symbol(symbol, section, diagnostics)

    @staticmethod
    def _set_symbol_value(symbol: SymbolEntry, value: ExpressionValue, diagnostics: DiagnosticCollection):
        if value.kind is ExpressionKind.EXTERNAL:
            diagnostics.error(symbol.line_number, "EQU cannot use external symbols")
        symbol.value = value.value
        symbol.kind = SymbolRelocation.RELATIVE if value.kind is ExpressionKind.RELATIVE else SymbolRelocation.ABSOLUTE
        symbol.is_resolved = True

    def _evaluate(self, line, section, current_address, block_number, final, diagnostics):
        try:
            return self.expressions.evaluate(line.operand or "", ExpressionEnvironment(
                section, current_address, block_number, line.line_number, final))
        except ExpressionError as exc:
            diagnostics.error(line.line_number, str(exc))
            return None

    def _process_external_names(self, line, section, diagnostics):
        if not line.operand:
            diagnostics.error(line.line_number, f"{line.operation} needs names")
            return
        destination = section.external_definitions if line.operation == "EXTDEF" else section.external_references
        for name in self.operands.split_list(line.operand):
            if name.upper() not in {item.upper() for item in destination}:
                destination.append(name)

    @staticmethod
    def _start_address(line, diagnostics):
        try:
            return int(line.operand, 16) if line and line.operand else 0
        except ValueError:
            diagnostics.error(line.line_number, f"Invalid START address '{line.operand}'")
            return 0

    def _instruction_size(self, line, spec: InstructionSpec, diagnostics):
        if line.is_extended:
            if self.instruction_set is InstructionSet.SIC_XE and 4 in spec.formats:
                return 4
            diagnostics.error(line.line_number, f"'{line.operation}' cannot use format 4")
            return 3
        for fmt in (1, 2, 3):
            if fmt in spec.formats:
                return fmt
        diagnostics.error(line.line_number, f"Instruction '{line.operation}' has no supported format")
        return 3

    def _data_size(self, line, section, diagnostics):
        if not line.operand:
            diagnostics.error(line.line_number, f"{line.operation} needs an operand")
            return 0
        if line.operation == "WORD":
            return 3
        if line.operation == "BYTE":
            try:
                return len(self.constants.to_bytes(line.operand))
            except ValueError as exc:
                diagnostics.error(line.line_number, str(exc))
                return 0
        try:
            count = int(line.operand, 10)
        except ValueError:
            block = section.blocks.current
            value = self._evaluate(line, section, block.location_counter, block.number, False, diagnostics)
            count = value.value if value and value.kind is ExpressionKind.ABSOLUTE else -1
        if count < 0:
            diagnostics.error(line.line_number, f"Invalid size '{line.operand}'")
            return 0
        return 3 * count if line.operation == "RESW" else count

    def _collect_literal(self, line, section, diagnostics):
        if not line.operand or not line.operand.startswith("="):
            return
        try:
            section.literals.add(line.operand, line.line_number)
        except ValueError as exc:
            diagnostics.error(line.line_number, str(exc))

    @staticmethod
    def _place_literals(section: ControlSectionInfo):
        for literal in section.literals.pending():
            block = section.blocks.current
            source = SourceStatement(literal.line_number, f"* {literal.text}", "*", literal.text)
            section.lines.append(IntermediateStatement(
                source, block.number, block.location_counter, size=len(literal.value), is_literal=True))
            section.literals.place(literal, block.location_counter, block.number)
            section.blocks.advance(len(literal.value))

    def _finish_section(self, section: ControlSectionInfo, diagnostics):
        self._place_literals(section)
        section.length = section.blocks.assign_start_addresses(section.start_address)
        for symbol in section.symbols.all():
            if symbol.is_resolved and symbol.kind is SymbolRelocation.RELATIVE:
                symbol.value += section.blocks.get(symbol.block_number).start_address
        for literal in section.literals.all():
            if literal.address is not None:
                literal.address += section.blocks.get(literal.block_number).start_address
        for line in section.lines:
            line.address = section.blocks.get(line.block_number).start_address + line.block_offset
        for symbol, source, original_offset in self._deferred:
            block = section.blocks.get(symbol.block_number)
            value = self._evaluate(source, section, block.start_address + original_offset,
                                   block.number, True, diagnostics)
            if value is not None:
                self._set_symbol_value(symbol, value, diagnostics)
        self._deferred.clear()

    @staticmethod
    def _set_first_executable_address(section, end_statement, diagnostics):
        section.first_executable_address = section.start_address
        if not end_statement or not end_statement.operand:
            return
        symbol = section.symbols.get(end_statement.operand)
        if symbol is not None:
            section.first_executable_address = symbol.value
            return
        try:
            section.first_executable_address = int(end_statement.operand, 16)
        except ValueError:
            diagnostics.error(end_statement.line_number, f"Undefined symbol '{end_statement.operand}'")
