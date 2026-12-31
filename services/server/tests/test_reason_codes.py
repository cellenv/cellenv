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


# A code reaches a client two ways: in a `detail` dict, or as the `code` a service error carries. Reading
# only the first missed every `StudyError(422, str(e), "ANALYSIS_UNAVAILABLE")` in the lab -- five codes,
# which is how a Korean screen came to show the server's English sentence about too few runs.
CARRIED = (r'"code":\s*"([A-Z][A-Z_]{2,})"',
           r'Error\((?:[^()]|\([^()]*\))*?,\s*"([A-Z][A-Z_]{2,})"\s*\)')


def _answered() -> set[str]:
    """Codes the server puts in `detail.code`: the ones a route names itself, and the ones by status."""
    out = set(BY_STATUS.values())
    for path in SRC.rglob("*.py"):
        text = path.read_text()
        for pattern in CARRIED:
            out |= set(re.findall(pattern, text, re.S))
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


def _entries(language: str) -> dict[str, str]:
    text = (I18N / f"{language}.ts").read_text()
    block = text.split("export const REASON", 1)[1].split("\n}", 1)[0]
    return {m[0]: m[1] for m in re.findall(r"^  ([A-Z][A-Z_]+): \{ (.*) \},$", block, re.M)}


def _nav_labels(language: str) -> set[str]:
    """What the console calls its own pages, as the navigation spells them."""
    text = (ROOT / "web/console/src/components/plan/names.ts").read_text()
    pairs = re.findall(r"t\('([^']+)', '([^']+)'\)", text)
    return {ko if language == "ko" else en for ko, en in pairs}


@pytest.mark.parametrize("language", ["ko", "en"])
def test_a_code_that_stands_for_a_whole_status_keeps_the_servers_own_sentence(language):
    """`CONFLICT` says only that the state is wrong; the server's sentence says the name is taken. Marking
    those codes `wide` is what puts that sentence on screen next to the words."""
    answered, entries = _answered(), _entries(language)
    for code in sorted(set(BY_STATUS.values()) & answered):
        assert "wide: true" in entries[code], f"{code} stands for a whole status and needs the sentence"
    # VALIDATION_REQUIRED is not one of those. A loop that cannot keep up has a code of its own now, the
    # device is the one on screen, and the two cases left -- no record that stands, and a record that did
    # not measure the round trip -- are said in the operator's own language, so the server's English
    # sentence beside them was only noise on a Korean screen.
    assert "wide: true" not in entries["VALIDATION_REQUIRED"]
    assert ("왕복" if language == "ko" else "round trip") in entries["VALIDATION_REQUIRED"]


@pytest.mark.parametrize("language", ["ko", "en"])
def test_a_fix_that_sends_an_operator_somewhere_names_a_page_that_exists(language):
    """The first words for this one sent operators to a device-checks screen the console does not have."""
    fix = _entries(language)["VALIDATION_REQUIRED"]
    assert any(label in fix for label in _nav_labels(language)), fix
