from domain.entities import *

class ObjectProgramWriter:
    MAX_TEXT_BYTES = 30
    MAX_DEFINE_NAMES = 6
    MAX_REFER_NAMES = 12

    def generate(self, result: AssemblyOutcome) -> list[ObjectProgramData]:
        if result.diagnostics.has_errors:
            return []
        return [self._section(section, index == 0) for index, section in enumerate(result.sections)]

    def _section(self, section, first):
        records: list[RecordBase] = [HeaderEntry(section.name, section.start_address, section.length)]
        definitions = [(name, (section.symbols.get(name).value)) for name in section.external_definitions
                       if section.symbols.get(name) is not None]
        for start in range(0, len(definitions), self.MAX_DEFINE_NAMES):
            records.append(DefineEntry(definitions[start:start + self.MAX_DEFINE_NAMES]))
        for start in range(0, len(section.external_references), self.MAX_REFER_NAMES):
            records.append(ReferEntry(section.external_references[start:start + self.MAX_REFER_NAMES]))
        records.extend(self._text_records(section))
        records.extend(sorted(section.modifications, key=lambda item: item.address))
        records.append(EndEntry((section.first_executable_address or section.start_address) if first else None))
        return ObjectProgramData(section.name, records)

    def _text_records(self, section):
        code_lines = sorted((line for line in section.lines if line.object_code), key=lambda line: line.address)
        records, group = [], []
        start = next_address = size = 0
        def flush():
            nonlocal group, size
            if group:
                records.append(TextEntry(start, list(group)))
            group, size = [], 0
        for line in code_lines:
            address = line.address
            code = line.object_code or b""
            for offset in range(0, len(code), self.MAX_TEXT_BYTES):
                chunk = code[offset:offset + self.MAX_TEXT_BYTES]
                if size and (address != next_address or size + len(chunk) > self.MAX_TEXT_BYTES):
                    flush()
                if not size:
                    start = address
                group.append(chunk)
                size += len(chunk)
                address += len(chunk)
                next_address = address
        flush()
        return records
