from domain.entities import *
from engine.expression_evaluator import ExpressionError

class SicXeInstructionEncoder:
    """Encode SIC/XE format 1, 2, 3 and 4 instructions."""
    MIN_PC = -2048
    MAX_PC = 2047
    MAX_BASE = 4095
    MAX_FMT3 = 0xFFF
    MAX_FMT4 = 0xFFFFF
    MIN_SIGNED_FMT4 = -0x80000

    def __init__(self, operand_decoder, register_catalog, expression_evaluator):
        self.operands = operand_decoder
        self.registers = register_catalog
        self.expressions = expression_evaluator

    def encode(self, line, section, pc, base, diagnostics):
        if line.instruction is None:
            diagnostics.error(line.source.line_number, f"Missing instruction definition for '{line.source.operation}'.")
            return EncodedBytes()
        methods = {1: self._format1, 2: self._format2, 3: self._format3, 4: self._format4}
        method = methods.get(line.format)
        if method is None:
            diagnostics.error(line.source.line_number, f"Unsupported format {line.format} for instruction '{line.instruction.mnemonic}'.")
            return EncodedBytes()
        return method(line, section, pc, base, diagnostics)

    @staticmethod
    def _format1(line, section, pc, base, diagnostics):
        spec = line.instruction
        if line.source.operand:
            diagnostics.error(line.source.line_number, f"Format 1 instruction '{spec.mnemonic}' does not take an operand.")
            return EncodedBytes()
        return EncodedBytes(bytes((spec.opcode,)))

    def _format2(self, line, section, pc, base, diagnostics):
        source, spec = line.source, line.instruction
        if not source.operand:
            diagnostics.error(source.line_number, f"Format 2 instruction '{spec.mnemonic}' requires an operand.")
            return EncodedBytes()
        parts = self.operands.split_list(source.operand)
        mnemonic = spec.mnemonic
        r1, r2 = 0, 0
        if mnemonic == "SVC":
            if len(parts) != 1 or not parts[0].isdigit() or not 0 <= int(parts[0]) <= 15:
                diagnostics.error(source.line_number, "SVC requires an integer operand in range 0..15.")
                return EncodedBytes()
            r1 = int(parts[0])
        elif mnemonic in ("CLEAR", "TIXR"):
            if len(parts) != 1:
                diagnostics.error(source.line_number, f"{mnemonic} requires exactly one register operand.")
                return EncodedBytes()
            number = self.registers.number(parts[0])
            if number is None:
                diagnostics.error(source.line_number, f"Unknown register '{parts[0]}'.")
                return EncodedBytes()
            r1 = number
        elif mnemonic in ("SHIFTL", "SHIFTR"):
            if len(parts) != 2:
                diagnostics.error(source.line_number, f"{mnemonic} requires a register and a shift count (r, n).")
                return EncodedBytes()
            number = self.registers.number(parts[0])
            if number is None:
                diagnostics.error(source.line_number, f"Unknown register '{parts[0]}'.")
                return EncodedBytes()
            if not parts[1].isdigit() or not 1 <= int(parts[1]) <= 16:
                diagnostics.error(source.line_number, f"{mnemonic} shift count must be an integer in range 1..16.")
                return EncodedBytes()
            r1, r2 = number, int(parts[1]) - 1
        else:
            if len(parts) != 2:
                diagnostics.error(source.line_number, f"{mnemonic} requires two register operands (r1, r2).")
                return EncodedBytes()
            first, second = self.registers.number(parts[0]), self.registers.number(parts[1])
            if first is None:
                diagnostics.error(source.line_number, f"Unknown register '{parts[0]}'.")
                return EncodedBytes()
            if second is None:
                diagnostics.error(source.line_number, f"Unknown register '{parts[1]}'.")
                return EncodedBytes()
            r1, r2 = first, second
        return EncodedBytes(bytes((spec.opcode, ((r1 & 0xF) << 4) | (r2 & 0xF))))

    def _target(self, operand, line, section):
        if operand.is_literal:
            literal = section.literals.get(operand.expression)
            if literal is None or literal.address is None:
                raise ExpressionError(f"Undefined or unplaced literal '{operand.expression}'.")
            return ExpressionValue(literal.address, ExpressionKind.RELATIVE,
                                   [RelocationTerm(section.name, "+")])
        if not operand.expression:
            raise ExpressionError("Missing operand expression.")
        return self.expressions.evaluate(operand.expression, ExpressionEnvironment(
            section, line.address, line.block_number, line.source.line_number, True))

    @staticmethod
    def _ni(mode):
        return {AddressMode.IMMEDIATE: (False, True),
                AddressMode.INDIRECT: (True, False),
                AddressMode.SIMPLE: (True, True)}[mode]

    def _format3(self, line, section, pc, base, diagnostics):
        source, spec = line.source, line.instruction
        if not source.operand:
            if spec.mnemonic == "RSUB":
                return EncodedBytes(self._pack3(spec.opcode, True, True, False, False, False, 0))
            diagnostics.error(source.line_number, f"Instruction '{spec.mnemonic}' requires an operand.")
            return EncodedBytes()
        if spec.mnemonic == "RSUB":
            diagnostics.error(source.line_number, "RSUB does not take an operand.")
            return EncodedBytes()
        operand = self.operands.parse(source.operand)
        n, i = self._ni(operand.mode)
        x = operand.is_indexed and not operand.is_literal
        if x and operand.mode is not AddressMode.SIMPLE:
            diagnostics.error(source.line_number, "Indexed addressing (,X) cannot be combined with '#' or '@' addressing.")
            return EncodedBytes()
        try:
            target = self._target(operand, line, section)
        except ExpressionError as exc:
            diagnostics.error(source.line_number, str(exc))
            return EncodedBytes()
        if target.kind is ExpressionKind.EXTERNAL:
            diagnostics.error(source.line_number, f"External symbol in '{operand.expression}' cannot use format 3; use '+{spec.mnemonic}'.")
            return EncodedBytes()
        if target.kind is ExpressionKind.DEFERRED:
            diagnostics.error(source.line_number, f"Unresolved expression '{operand.expression}'.")
            return EncodedBytes()
        if target.kind is ExpressionKind.ABSOLUTE:
            if not 0 <= target.value <= self.MAX_FMT3:
                diagnostics.error(source.line_number, f"Value {target.value} is out of range for format 3 (0..{self.MAX_FMT3}); use '+{spec.mnemonic}'.")
                return EncodedBytes()
            return EncodedBytes(self._pack3(spec.opcode, n, i, x, False, False, target.value))
        displacement = target.value - pc
        if self.MIN_PC <= displacement <= self.MAX_PC:
            return EncodedBytes(self._pack3(spec.opcode, n, i, x, False, True, displacement))
        if base is not None:
            displacement = target.value - base
            if 0 <= displacement <= self.MAX_BASE:
                return EncodedBytes(self._pack3(spec.opcode, n, i, x, True, False, displacement))
        diagnostics.error(source.line_number, f"Displacement out of range for '{operand.expression}'; use '+{spec.mnemonic}'.")
        return EncodedBytes()

    def _format4(self, line, section, pc, base, diagnostics):
        source, spec = line.source, line.instruction
        if 4 not in spec.formats:
            diagnostics.error(source.line_number, f"Instruction '{spec.mnemonic}' does not support format 4.")
            return EncodedBytes()
        is_rsub = spec.mnemonic == "RSUB"
        if not source.operand:
            if is_rsub:
                return EncodedBytes(self._pack4(spec.opcode, True, True, False, 0))
            diagnostics.error(source.line_number, f"Instruction '+{spec.mnemonic}' requires an operand.")
            return EncodedBytes()
        if is_rsub:
            diagnostics.error(source.line_number, "RSUB does not take an operand.")
            return EncodedBytes()
        operand = self.operands.parse(source.operand)
        n, i = self._ni(operand.mode)
        x = operand.is_indexed and not operand.is_literal
        if x and operand.mode is not AddressMode.SIMPLE:
            diagnostics.error(source.line_number, "Indexed addressing (,X) cannot be combined with '#' or '@' addressing.")
            return EncodedBytes()
        try:
            target = self._target(operand, line, section)
        except ExpressionError as exc:
            diagnostics.error(source.line_number, str(exc))
            return EncodedBytes()
        if target.kind is ExpressionKind.DEFERRED:
            diagnostics.error(source.line_number, f"Unresolved expression '{operand.expression}'.")
            return EncodedBytes()
        in_range = (self.MIN_SIGNED_FMT4 <= target.value <= self.MAX_FMT4
                    if target.kind is ExpressionKind.EXTERNAL else 0 <= target.value <= self.MAX_FMT4)
        if not in_range:
            diagnostics.error(source.line_number, f"Address 0x{target.value:X} is out of range for format 4 (0x00000..0x{self.MAX_FMT4:X5}).")
            return EncodedBytes()
        modifications = []
        if target.kind in (ExpressionKind.RELATIVE, ExpressionKind.EXTERNAL):
            terms = target.terms or [RelocationTerm(section.name, "+")]
            mod_address = line.address - section.start_address + 1
            modifications = [ModificationEntry(mod_address, 5, term.sign, term.symbol) for term in terms]
        return EncodedBytes(self._pack4(spec.opcode, n, i, x, target.value), modifications)

    @staticmethod
    def _pack3(opcode, n, i, x, b, p, displacement):
        first = (opcode & 0xFC) | (0x02 if n else 0) | (0x01 if i else 0)
        flags = (0x08 if x else 0) | (0x04 if b else 0) | (0x02 if p else 0)
        disp = displacement & 0xFFF
        return bytes((first, (flags << 4) | (disp >> 8), disp & 0xFF))

    @staticmethod
    def _pack4(opcode, n, i, x, address):
        first = (opcode & 0xFC) | (0x02 if n else 0) | (0x01 if i else 0)
        flags = (0x08 if x else 0) | 0x01
        value = address & 0xFFFFF
        return bytes((first, (flags << 4) | ((value >> 16) & 0xF), (value >> 8) & 0xFF, value & 0xFF))
