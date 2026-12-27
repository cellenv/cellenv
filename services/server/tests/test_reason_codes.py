"""Every reason code a client can be shown has words in both languages.

The server answers in English, on purpose: its `message` is what goes into the audit log and into a
researcher's own notes. The console does not show that sentence to an operator -- it reads `detail.code`
and says the same thing in their language, with what to do about it. A code with no entry would reach the
screen as the code itself, which is how `REPLAY_DEVICE` and `VALIDATION_REQUIRED` were found missing.
"""
import re
from pathlib import Path

import pytest

from cellenv_server.api.errors import BY_STATUS

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "services/server/src/cellenv_server"
I18N = ROOT / "web/console/src/i18n"


def _answered() -> set[str]:
    """Codes the server puts in `detail.code`: the ones a route names itself, and the ones by status."""
    out = set(BY_STATUS.values())
    for path in SRC.rglob("*.py"):
        out |= set(re.findall(r'"code":\s*"([A-Z][A-Z_]{2,})"', path.read_text()))
    return out


def _known(language: str) -> set[str]:
    text = (I18N / f"{language}.ts").read_text()
    block = text.split("export const REASON", 1)[1].split("\n}", 1)[0]
    return set(re.findall(r"^  ([A-Z][A-Z_]+):", block, re.M))


@pytest.mark.parametrize("language", ["ko", "en"])
def test_every_code_the_server_answers_with_has_words(language):
    missing = sorted(_answered() - _known(language))
    assert not missing, f"no {language} text for: {', '.join(missing)}"


def test_the_two_languages_say_the_same_set_of_things():
    assert _known("ko") == _known("en")
