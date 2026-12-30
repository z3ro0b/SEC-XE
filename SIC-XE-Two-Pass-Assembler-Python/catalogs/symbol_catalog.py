from domain.entities import SymbolEntry

class SymbolCatalog:
    def __init__(self):
        self._symbols: dict[str, SymbolEntry] = {}
        self._ordered: list[SymbolEntry] = []

    @staticmethod
    def valid_name(name: str) -> bool:
        return bool(name and name[0].isalpha() and all(c.isalnum() or c == "_" for c in name))

    def add(self, symbol: SymbolEntry) -> bool:
        key = symbol.name.upper()
        if not self.valid_name(symbol.name) or key in self._symbols:
            return False
        self._symbols[key] = symbol
        self._ordered.append(symbol)
        return True

    def get(self, name: str):
        return self._symbols.get(name.upper())

    def all(self):
        return list(self._ordered)
