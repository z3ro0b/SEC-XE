from domain.entities import AddressMode, ParsedOperand

class OperandDecoder:
    def parse(self, operand_text: str) -> ParsedOperand:
        text = operand_text.strip()
        literal = text.startswith("=")
        indexed = text.upper().endswith(",X")
        if text.startswith("#"):
            mode = AddressMode.IMMEDIATE
        elif text.startswith("@"):
            mode = AddressMode.INDIRECT
        else:
            mode = AddressMode.SIMPLE
        expression = text if literal else text
        if not literal:
            if mode in (AddressMode.IMMEDIATE, AddressMode.INDIRECT):
                expression = expression[1:]
            if indexed:
                expression = expression[:-2].rstrip()
        return ParsedOperand(mode, indexed, literal, expression.strip())

    @staticmethod
    def split_list(text: str) -> list[str]:
        return [part.strip() for part in text.split(",") if part.strip()]
