from domain.entities import LiteralEntry
from engine.constant_parser import ConstantDecoder

class LiteralCatalog:
    def __init__(self, decoder: ConstantDecoder):
        self._items: list[LiteralEntry] = []
        self._decoder = decoder

    def add(self, text: str, line_number: int) -> LiteralEntry:
        existing = self.get(text)
        if existing is not None:
            return existing
        if not text.startswith("="):
            raise ValueError("Invalid literal format.")
        item = LiteralEntry(text, self._decoder.to_bytes(text[1:]), line_number)
        self._items.append(item)
        return item

    def get(self, text: str):
        return next((item for item in self._items if item.text == text), None)

    def pending(self):
        return [item for item in self._items if item.address is None]

    def place(self, item: LiteralEntry, address: int, block_number: int):
        item.address, item.block_number = address, block_number

    def all(self):
        return list(self._items)
