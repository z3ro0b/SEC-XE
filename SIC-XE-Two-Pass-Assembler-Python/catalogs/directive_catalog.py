class DirectiveCatalog:
    DIRECTIVES = {"START", "END", "BYTE", "WORD", "RESB", "RESW", "EQU", "BASE", "NOBASE", "LTORG", "USE", "CSECT", "EXTDEF", "EXTREF"}
    def contains(self, name: str) -> bool:
        return name.upper() in self.DIRECTIVES
