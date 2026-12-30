from domain.entities import *

class AssemblyListingWriter:
    def generate_listing(self, result: AssemblyOutcome) -> list[str]:
        output = []
        for section in result.sections:
            output.append(self._header(section))
            show_blocks = len(section.blocks.all()) > 1
            for line in section.lines:
                output.append(self._line(line, show_blocks))
                for diagnostic in result.diagnostics.items:
                    if diagnostic.line_number == line.source.line_number:
                        output.append(f"    {diagnostic}")
            output.append("")
        return output

    def generate_symbol_report(self, result: AssemblyOutcome) -> list[str]:
        output = []
        for section in result.sections:
            output.extend([f"Section: {section.name}", "", "SYMBOL TABLE", "Name        Address  Type"])
            for symbol in sorted(section.symbols.all(), key=lambda item: item.name.upper()):
                symbol_type = "R" if symbol.kind is SymbolRelocation.RELATIVE else "A"
                output.append(f"{symbol.name:<12}{symbol.value:04X}    {symbol_type}")
            output.extend(["", "LITERAL TABLE", "Literal          Address  Object Code"])
            for literal in sorted(section.literals.all(), key=lambda item: (item.address is None, item.address or 0)):
                address = f"{literal.address:04X}" if literal.address is not None else "----"
                output.append(f"{literal.text:<17}{address:<9}{literal.value.hex().upper()}")
            output.extend(["", "PROGRAM BLOCKS", "Number  Name       Start   Length"])
            for block in sorted(section.blocks.all(), key=lambda item: item.number):
                output.append(f"{block.number:<8}{block.name:<11}{block.start_address:04X}    {block.length:04X}")
            output.append("")
        return output

    @staticmethod
    def _header(section):
        header = "LOC"
        if len(section.blocks.all()) > 1:
            header += "  Block"
        return f"Section: {section.name}\n{header}  Label  Operation  Operand  Object code"

    @staticmethod
    def _line(line, show_blocks):
        source = line.source
        if source.is_comment_or_blank and not line.is_literal:
            return f"      {source.raw_text}"
        location = line.block_offset if show_blocks else line.address
        label = "*" if line.is_literal else (source.label or "")
        operation = source.operation or ""
        if source.is_extended:
            operation = "+" + operation
        operand = source.operand or ""
        object_code = (line.object_code or b"").hex().upper()
        if show_blocks:
            return f"{location:04X}  {line.block_number:<5}{label:<10}{operation:<12}{operand:<15}{object_code}"
        return f"{location:04X}  {label:<10}{operation:<12}{operand:<15}{object_code}"
