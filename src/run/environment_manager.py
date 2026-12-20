import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

from packaging.requirements import Requirement

from src.common.generated.models import EnvironmentCreateRequest


def interpreter(directory: Path) -> Path:
    return directory / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def select_python(version: str) -> str:
    if not re.fullmatch(r"[0-9]+\.[0-9]+(?:\.[0-9]+)?", version):
        raise ValueError("Укажите версию Python в формате X.Y или X.Y.Z")
    if version in (platform.python_version(), f"{sys.version_info.major}.{sys.version_info.minor}"):
        return sys.executable
    major, minor = version.split(".")[:2]
    executable = shutil.which(f"python{major}.{minor}")
    if not executable:
        raise ValueError(f"Python {version} недоступен")
    return executable


def run(*args: str) -> str:
    result = subprocess.run(
        args, check=True, capture_output=True, text=True, timeout=180,
        cwd=Path(__file__).resolve().parents[2],
    )
    return result.stdout.strip()


def build_environment(directory: Path, request: EnvironmentCreateRequest) -> str:
    base = select_python(request.python_version)
    packages = []
    for spec in request.requirements:
        requirement = Requirement(spec)
        if requirement.url or requirement.marker:
            raise ValueError("Укажите имя пакета и ограничения версии без URL и маркеров")
        packages.append(str(requirement))

    # An empty environment only needs the standard library and the project SDK.
    options = [] if packages else ["--without-pip"]
    run(base, "-I", "-m", "venv", *options, str(directory))
    python = str(interpreter(directory))
    version = run(python, "-I", "-c", "import platform; print(platform.python_version())")
    if request.python_version not in (version, version.rsplit(".", 1)[0]):
        raise ValueError(f"Python {request.python_version} недоступен")
    if packages:
        pip = [python, "-I", "-m", "pip", "--disable-pip-version-check", "--no-input"]
        try:
            run(*pip, "install", "--only-binary=:all:", *packages)
            run(*pip, "check")
        except subprocess.CalledProcessError as error:
            raise ValueError("Не удалось установить или проверить зависимости") from error
    run(python, "-E", "-c", "from src.sdk import sdk")
    return version
