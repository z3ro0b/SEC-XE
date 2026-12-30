from domain.entities import SourceStatement, DiagnosticCollection

class SourceStatementParser:
    def __init__(self, opcodes, directives):
        self.opcodes = opcodes
        self.directives = directives

    def parse(self, text_lines, diagnostics: DiagnosticCollection):
        return [self._parse_line(text, index + 1, diagnostics) for index, text in enumerate(text_lines)]

    @staticmethod
    def _normalize_quotes(text: str) -> str:
        return text.replace("‘", "'").replace("’", "'").replace("\u0091", "'").replace("\u0092", "'")

    @staticmethod
    def _split_comment(text: str):
        quoted = False
        for index, char in enumerate(text):
            if char == "'":
                quoted = not quoted
            elif char == "." and not quoted:
                return text[:index].rstrip(), text[index:].strip()
        return text.rstrip(), None

    @staticmethod
    def _tokenize(code: str):
        tokens, current, quoted = [], [], False
        for char in code:
            if char == "'":
                quoted = not quoted
                current.append(char)
            elif char.isspace() and not quoted:
                if current:
                    tokens.append("".join(current))
                    current = []
            else:
                current.append(char)
        if current:
            tokens.append("".join(current))
        return tokens

    def _is_operation(self, token: str) -> bool:
        if not token:
            return False
        operation = token[1:] if token.startswith("+") else token
        return self.opcodes.get(operation) is not None or self.directives.contains(operation)

    def _parse_line(self, raw: str, line_number: int, diagnostics: DiagnosticCollection) -> SourceStatement:
        normalized = self._normalize_quotes(raw)
        code, comment = self._split_comment(normalized)
        tokens = self._tokenize(code)
        if not tokens:
            return SourceStatement(line_number, raw, comment=comment)

        indented = bool(raw and raw[0].isspace())
        label = None
        operation_index = 0
        if not indented and len(tokens) >= 2 and self._is_operation(tokens[1]):
            label, operation_index = tokens[0], 1
            operation = tokens[1]
        elif self._is_operation(tokens[0]):
            operation = tokens[0]
        elif indented:
            operation = tokens[0]
            diagnostics.error(line_number, f"Unknown operation '{operation}'.")
        else:
            label = tokens[0]
            if len(tokens) >= 2:
                operation_index = 1
                operation = tokens[1]
                diagnostics.error(line_number, f"Unknown operation '{operation}'.")
            else:
                operation = None
                diagnostics.error(line_number, "Unknown operation ''.")

        extended = bool(operation and operation.startswith("+"))
        if extended:
            operation = operation[1:]
        operation = operation.upper() if operation else None
        operand = "".join(tokens[operation_index + 1:]) or None
        return SourceStatement(line_number, raw, label, operation, extended, operand, comment)
