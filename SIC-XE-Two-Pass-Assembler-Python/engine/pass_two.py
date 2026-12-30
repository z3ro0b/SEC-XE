from domain.entities import *
from engine.expression_evaluator import ExpressionError

class SecondPassProcessor:
    MIN_WORD = -0x800000
    MAX_WORD = 0xFFFFFF
    def __init__(self, instruction_encoder, expression_evaluator, constant_decoder):
        self.encoder = instruction_encoder
        self.expressions = expression_evaluator
        self.constants = constant_decoder
        self._base_address = None
        self._instruction_set = InstructionSet.SIC_XE

    def run(self, first_pass: FirstPassResult, diagnostics: DiagnosticCollection) -> AssemblyOutcome:
        self._instruction_set = first_pass.instruction_set
        for section in first_pass.sections:
            self._process_section(section, diagnostics)
        return AssemblyOutcome(first_pass.instruction_set, first_pass.sections, diagnostics)

    def _process_section(self, section, diagnostics):
        self._base_address = None
        self._check_external_definitions(section, diagnostics)
        for line in section.lines:
            if line.is_literal:
                literal = section.literals.get(line.source.operation or "")
                if literal is not None:
                    line.object_code = bytes(literal.value)
                continue
            if line.source.is_comment_or_blank:
                continue
            if line.instruction is not None:
                encoded = self.encoder.encode(line, section, line.address + line.size,
                                              self._base_address, diagnostics)
                line.object_code = encoded.data or None
                if self._instruction_set is InstructionSet.SIC_XE:
                    section.modifications.extend(encoded.modifications)
                continue
            operation = line.source.operation
            if operation == "BYTE":
                self._encode_byte(line, diagnostics)
            elif operation == "WORD":
                self._encode_word(line, section, diagnostics)
            elif operation == "BASE" and self._instruction_set is InstructionSet.SIC_XE:
                self._set_base(line, section, diagnostics)
            elif operation == "NOBASE":
                self._base_address = None

    def _encode_byte(self, line, diagnostics):
        if not line.source.operand:
            return
        try:
            line.object_code = self.constants.to_bytes(line.source.operand)
        except ValueError as exc:
            if not any(d.line_number == line.source.line_number and d.message == str(exc) for d in diagnostics.items):
                diagnostics.error(line.source.line_number, str(exc))

    def _context(self, line, section):
        return ExpressionEnvironment(section, line.address, line.block_number,
                                     line.source.line_number, True)

    def _encode_word(self, line, section, diagnostics):
        if not line.source.operand:
            return
        try:
            result = self.expressions.evaluate(line.source.operand, self._context(line, section))
        except ExpressionError as exc:
            diagnostics.error(line.source.line_number, str(exc))
            return
        if result.kind is ExpressionKind.DEFERRED:
            diagnostics.error(line.source.line_number, f"Unresolved expression '{line.source.operand}'.")
            return
        if not self.MIN_WORD <= result.value <= self.MAX_WORD:
            diagnostics.error(line.source.line_number, f"WORD value {result.value} is out of 24-bit range ({self.MIN_WORD}..{self.MAX_WORD}).")
            return
        value = result.value & self.MAX_WORD
        line.object_code = value.to_bytes(3, "big")
        if self._instruction_set is InstructionSet.SIC_XE:
            address = line.address - section.start_address
            for term in result.terms:
                section.modifications.append(ModificationEntry(address, 6, term.sign, term.symbol))

    def _set_base(self, line, section, diagnostics):
        if not line.source.operand:
            diagnostics.error(line.source.line_number, "BASE requires an operand.")
            return
        try:
            result = self.expressions.evaluate(line.source.operand, self._context(line, section))
        except ExpressionError as exc:
            diagnostics.error(line.source.line_number, str(exc))
            return
        if result.kind in (ExpressionKind.EXTERNAL, ExpressionKind.DEFERRED):
            diagnostics.error(line.source.line_number, f"Invalid BASE operand '{line.source.operand}'.")
            return
        self._base_address = result.value

    @staticmethod
    def _check_external_definitions(section, diagnostics):
        if not section.external_definitions:
            return
        extdef_line = next((line.source.line_number for line in section.lines
                            if line.source.operation == "EXTDEF"), 1)
        for name in section.external_definitions:
            if section.symbols.get(name) is None:
                diagnostics.error(extdef_line, f"EXTDEF symbol '{name}' is not defined in section '{section.name}'.")
