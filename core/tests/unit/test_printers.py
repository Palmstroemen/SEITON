"""The printers here (core/printers.py): what lpstat lists, and a PDF sent to one with lp. PostFix
and Scope print through it (docs/Designdokument.md, "One Markdown source, many formats")."""

import subprocess

from core import printers


def lpstat_says(text, code=0):
    calls = []

    def run(cmd, **kwargs):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, code, stdout=text, stderr="")
    run.calls = calls
    return run


def test_the_printers_with_their_place_as_label():
    run = lpstat_says(
        "printer Brother_HL is idle.  enabled since Mo 01 Dez 2026\n"
        "\tLocation: Büro\n"
        "Drucker Canon_MG ist im Leerlauf.\n"
        "\tOrt: Wohnzimmer\n"
        "printer Plain is idle.\n")
    assert printers.printers(run=run) == [
        {"name": "Brother_HL", "label": "Büro"},
        {"name": "Canon_MG", "label": "Wohnzimmer"},
        {"name": "Plain", "label": "Plain"},
    ]
    assert run.calls[0][:2] == ["lpstat", "-p"]


def test_without_cups_no_printers():
    def missing(cmd, **kwargs):
        raise FileNotFoundError(cmd[0])
    assert printers.printers(run=missing) == []


def test_a_pdf_goes_to_the_printer_with_lp(tmp_path):
    run = lpstat_says("request id is Brother_HL-12 (1 file(s))\n")
    printers.send(tmp_path / "Umzug.pdf", "Brother_HL", title="Umzug", run=run)
    assert run.calls == [["lp", "-d", "Brother_HL", "-t", "Umzug", str(tmp_path / "Umzug.pdf")]]


def test_what_lp_says_when_it_fails(tmp_path):
    import pytest

    def refusing(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="lp: The printer or class does not exist.")
    with pytest.raises(printers.PrintError, match="does not exist"):
        printers.send(tmp_path / "a.pdf", "Weg", run=refusing)
