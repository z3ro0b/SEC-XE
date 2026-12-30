from domain.entities import ProgramBlockInfo

class ProgramBlockCatalog:
    def __init__(self):
        self._items = [ProgramBlockInfo("", 0)]
        self._current = 0

    @property
    def current(self):
        return self._items[self._current]

    def use(self, name: str | None):
        key = (name or "").strip()
        block = next((b for b in self._items if b.name.upper() == key.upper()), None)
        if block is None:
            block = ProgramBlockInfo(key, len(self._items))
            self._items.append(block)
        self._current = block.number

    def advance(self, count: int):
        if count < 0:
            raise ValueError("A program block cannot advance by a negative size.")
        self.current.location_counter += count

    def get(self, number: int):
        return self._items[number]

    def assign_start_addresses(self, section_start: int) -> int:
        address = section_start
        for block in self._items:
            block.start_address = address
            block.length = block.location_counter
            address += block.length
        return address - section_start

    def all(self):
        return list(self._items)
