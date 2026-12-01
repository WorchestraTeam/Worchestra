from pathlib import Path


def read_available(log_path: Path, offset: int = 0) -> tuple[bytes, int]:
    with log_path.open("rb") as log:
        log.seek(offset)
        data = log.read(64 * 1024)
        return data, log.tell()
