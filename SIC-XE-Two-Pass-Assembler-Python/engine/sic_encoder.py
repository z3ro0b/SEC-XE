from domain.entities import *
from engine.expression_evaluator import ExpressionError

class SicInstructionEncoder:
    """Encode the standard SIC 3-byte instruction format."""
    MAX_ADDRESS = 0x7FFF
    def __init__(self, operand_decoder, expression_evaluator):
        self.operands = operand_decoder
        self.expressions = expression_evaluator

    def encode(self, line: IntermediateStatement, section: ControlSectionInfo, pc: int,
               base: int | None, diagnostics: DiagnosticCollection) -> EncodedBytes:
        source, spec = line.source, line.instruction
        if spec is None:
            diagnostics.error(source.line_number, f"Missing instruction definition for '{source.operation}'.")
            return EncodedBytes()
        if source.is_extended or line.format == 4:
            diagnostics.error(source.line_number, f"Format 4 ('+{spec.mnemonic}') is not supported in SIC mode.")
            return EncodedBytes()
        if line.format in (1, 2) or 3 not in spec.formats:
            diagnostics.error(source.line_number, f"Instruction '{spec.mnemonic}' is not supported in SIC mode.")
            return EncodedBytes()
        if not source.operand:
            if spec.mnemonic == "RSUB":
                return EncodedBytes(bytes((spec.opcode, 0, 0)))
            diagnostics.error(source.line_number, f"Instruction '{spec.mnemonic}' requires an operand.")
            return EncodedBytes()
        if spec.mnemonic == "RSUB":
            diagnostics.error(source.line_number, "RSUB does not take an operand.")
            return EncodedBytes()
        operand = self.operands.parse(source.operand)
        if operand.mode is AddressMode.IMMEDIATE:
            diagnostics.error(source.line_number, "Immediate addressing (#) is not supported in SIC mode.")
            return EncodedBytes()
        if operand.mode is AddressMode.INDIRECT:
            diagnostics.error(source.line_number, "Indirect addressing (@) is not supported in SIC mode.")
            return EncodedBytes()
        try:
            if operand.is_literal:
                literal = section.literals.get(operand.expression)
                if literal is None or literal.address is None:
                    raise ExpressionError(f"Undefined or unplaced literal '{operand.expression}'.")
                address = literal.address
            else:
                value = self.expressions.evaluate(operand.expression, ExpressionEnvironment(
                    section, line.address, line.block_number, source.line_number, True))
                if value.kind in (ExpressionKind.EXTERNAL, ExpressionKind.DEFERRED):
                    raise ExpressionError(f"External or unresolved expression '{operand.expression}' is not supported in SIC mode.")
                address = value.value
        except ExpressionError as exc:
            diagnostics.error(source.line_number, str(exc))
            return EncodedBytes()
        if not 0 <= address <= self.MAX_ADDRESS:
            diagnostics.error(source.line_number, f"Address 0x{address:X} is out of range for SIC (0x0000..0x{self.MAX_ADDRESS:04X}).")
            return EncodedBytes()
        field = (0x8000 if operand.is_indexed and not operand.is_literal else 0) | address
        return EncodedBytes(bytes((spec.opcode, (field >> 8) & 0xFF, field & 0xFF)))
