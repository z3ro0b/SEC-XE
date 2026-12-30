from pathlib import Path

class LocalFileAccess:
    def read_source(self, path: str) -> list[str]:
        file_path = Path(path)
        data = file_path.read_bytes()
        try:
            return data.decode("utf-8-sig").splitlines()
        except UnicodeDecodeError:
            return data.decode("latin-1").splitlines()

    def write_lines(self, path: str, lines):
        destination = Path(path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text("\n".join(lines) + "\n", encoding="utf-8")

    @staticmethod
    def delete_if_exists(path: str):
        Path(path).unlink(missing_ok=True)
