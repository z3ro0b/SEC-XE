class RegisterCatalog:
    _registers = {"A": 0, "X": 1, "L": 2, "B": 3, "S": 4, "T": 5, "F": 6, "PC": 8, "SW": 9}
    def number(self, name: str):
        return self._registers.get(name.upper())
