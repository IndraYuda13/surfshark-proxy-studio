import subprocess
from pathlib import Path


def test_proxy_studio_help_imports_cleanly():
    repo_root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [str(repo_root / ".venv" / "bin" / "proxy-studio"), "--help"],
        cwd=repo_root,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    assert result.returncode == 0, result.stderr
    assert "Surfshark Proxy Studio" in result.stdout
