"""Tests for the pyright_to_gitlab module."""

from __future__ import annotations

import io
import json
import re
import sys
from importlib.metadata import version
from pathlib import Path

import pytest

from pyright_to_gitlab import cli

PYRIGHT = {
    "version": "1.1.385",
    "time": "1748865254393",
    "generalDiagnostics": [
        {
            "file": "test1.py",
            "severity": "error",
            "message": 'Message "foo"',
            "range": {
                "start": {"line": 101, "character": 27},
                "end": {"line": 101, "character": 35},
            },
            "rule": "reportGeneralTypeIssues",
        },
        {
            "file": "test2.py",
            "severity": "error",
            "message": "Message bar",
            "range": {
                "start": {"line": 130, "character": 18},
                "end": {"line": 130, "character": 24},
            },
            "rule": "reportInvalidTypeForm",
        },
    ],
    "summary": {
        "filesAnalyzed": 3,
        "errorCount": 2,
        "warningCount": 0,
        "informationCount": 0,
        "timeInSec": 0.200,
    },
}
GITLAB = [
    {
        "check_name": "pyright: reportGeneralTypeIssues",
        "description": 'Message "foo"',
        "fingerprint": "023610260f7cb68cf03b7f5a1232b566",
        "location": {
            "path": "test1.py",
            "positions": {
                "begin": {"column": 28, "line": 102},
                "end": {"column": 36, "line": 102},
            },
        },
        "severity": "major",
    },
    {
        "check_name": "pyright: reportInvalidTypeForm",
        "description": "Message bar",
        "fingerprint": "2113f1d00f089646663709d55a111100",
        "location": {
            "path": "test2.py",
            "positions": {
                "begin": {"column": 19, "line": 131},
                "end": {"column": 25, "line": 131},
            },
        },
        "severity": "major",
    },
]


@pytest.mark.parametrize(
    ("pyright", "gitlab"),
    [
        ({}, []),  # Empty input should yield empty output
        (PYRIGHT, GITLAB),
    ],
)
def test(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture,
    pyright: dict,
    gitlab: list[dict],
) -> None:
    """Test that the pyright.json is converted to GitLab Code Quality report format."""
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(pyright)))
    monkeypatch.setattr("sys.argv", ["pyright_to_gitlab.py"])
    cli()
    captured = capsys.readouterr()
    assert json.loads(captured.out) == gitlab


@pytest.mark.parametrize(
    ("pyright", "gitlab"),
    [
        ({}, []),  # Empty input should yield empty output
        (PYRIGHT, GITLAB),
    ],
)
def test_input_output_file(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    pyright: dict,
    gitlab: list[dict],
) -> None:
    """Test that the pyright.json is converted to GitLab Code Quality report format."""
    input_file = tmp_path / "pyright.json"
    input_file.write_text(json.dumps(pyright))
    output_file = tmp_path / "gitlab.json"
    monkeypatch.setattr(
        "sys.argv",
        [
            "pyright_to_gitlab.py",
            "-i",
            input_file.as_posix(),
            "-o",
            output_file.as_posix(),
        ],
    )
    cli()
    assert json.loads(output_file.read_text("utf-8")) == gitlab


@pytest.mark.parametrize(
    ("prefix_input", "prefix_expected"),
    [
        ("", ""),
        (".", "./"),
        ("src/", "src/"),
        ("src", "src/"),
        ("..", "../"),
    ],
)
@pytest.mark.parametrize(
    ("pyright", "gitlab"),
    [
        ({}, []),  # Empty input should yield empty output
        (PYRIGHT, GITLAB),
    ],
)
def test_prefix(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture,
    prefix_input: str,
    prefix_expected: str,
    pyright: dict,
    gitlab: list[dict],
) -> None:
    """Test that the prefix is added to the file paths in the output."""
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(pyright)))
    monkeypatch.setattr("sys.argv", ["pyright_to_gitlab.py", "--prefix", prefix_input])
    cli()
    captured = capsys.readouterr()
    gitlab_with_prefix = [
        {
            **issue,
            "location": {
                **issue["location"],
                "path": f"{prefix_expected}{issue['location']['path']}",
            },
        }
        for issue in gitlab
    ]
    assert json.loads(captured.out) == gitlab_with_prefix


@pytest.mark.parametrize(
    ("prefix_args", "expected_path"),
    [
        ([], "webapp/pyright_diagnostic_probe.py"),
        (["--prefix", "backend"], "backend/webapp/pyright_diagnostic_probe.py"),
    ],
)
def test_absolute_path_in_working_directory(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture,
    tmp_path: Path,
    prefix_args: list[str],
    expected_path: str,
) -> None:
    """Test absolute repo path and zero-based range conversion."""
    monkeypatch.chdir(tmp_path)
    diagnostic_file = tmp_path / "webapp" / "pyright_diagnostic_probe.py"
    pyright = {
        "generalDiagnostics": [
            {
                "file": str(diagnostic_file),
                "severity": "error",
                "message": "Test error",
                "rule": "reportGeneralTypeIssues",
                "range": {
                    "start": {"line": 2, "character": 20},
                    "end": {"line": 2, "character": 27},
                },
            }
        ]
    }
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(pyright)))
    monkeypatch.setattr("sys.argv", ["pyright_to_gitlab.py", *prefix_args])
    cli()
    captured = capsys.readouterr()
    result = json.loads(captured.out)
    assert len(result) == 1
    assert result[0]["location"] == {
        "path": expected_path,
        "positions": {
            "begin": {"line": 3, "column": 21},
            "end": {"line": 3, "column": 28},
        },
    }


def test_absolute_path_outside_working_directory(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture,
    tmp_path: Path,
) -> None:
    """Test absolute path outside the working directory is left unchanged."""
    repo = tmp_path / "repo"
    repo.mkdir()
    monkeypatch.chdir(repo)
    external_file = tmp_path / "external" / "module.py"
    pyright = {
        "generalDiagnostics": [
            {
                "file": str(external_file),
                "severity": "error",
                "message": "Test error",
                "rule": "testRule",
                "range": {
                    "start": {"line": 0, "character": 0},
                    "end": {"line": 0, "character": 5},
                },
            }
        ]
    }
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(pyright)))
    monkeypatch.setattr("sys.argv", ["pyright_to_gitlab.py"])
    cli()
    captured = capsys.readouterr()
    result = json.loads(captured.out)
    assert result[0]["location"]["path"] == str(external_file)


def test_zero_based_positions(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    """Test zero-based line and character 0 convert to GitLab 1."""
    pyright = {
        "generalDiagnostics": [
            {
                "file": "test.py",
                "severity": "error",
                "message": "Test error",
                "rule": "testRule",
                "range": {
                    "start": {"line": 0, "character": 0},
                    "end": {"line": 0, "character": 5},
                },
            }
        ]
    }
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(pyright)))
    monkeypatch.setattr("sys.argv", ["pyright_to_gitlab.py"])
    cli()
    captured = capsys.readouterr()
    result = json.loads(captured.out)
    assert result[0]["location"]["positions"] == {
        "begin": {"line": 1, "column": 1},
        "end": {"line": 1, "column": 6},
    }


def test_malformed_json(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    """Test that malformed JSON input raises ValueError."""
    monkeypatch.setattr("sys.stdin", io.StringIO("{invalid json"))
    monkeypatch.setattr("sys.argv", ["pyright_to_gitlab.py"])

    with pytest.raises(SystemExit, match="2"):
        cli()
    assert "Invalid JSON input" in capsys.readouterr().err


def test_non_dict_json(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    """Test that non-dict JSON input raises TypeError."""
    monkeypatch.setattr("sys.stdin", io.StringIO("[]"))
    monkeypatch.setattr("sys.argv", ["pyright_to_gitlab.py"])

    with pytest.raises(SystemExit, match="2"):
        cli()
    assert "Input must be a JSON object" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("severity_input", "severity_expected"),
    [
        ("error", "major"),
        ("warning", "minor"),
        ("information", "minor"),
        ("", "minor"),
        (None, "minor"),
    ],
)
def test_severity(
    severity_input: str | None,
    severity_expected: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture,
) -> None:
    """Test that warning severity is mapped to 'minor'."""
    pyright = {
        "generalDiagnostics": [
            {
                "file": "test.py",
                "severity": severity_input,
                "message": "Test warning",
                "range": {
                    "start": {"line": 1, "character": 0},
                    "end": {"line": 1, "character": 5},
                },
                "rule": "testRule",
            }
        ]
    }
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(pyright)))
    monkeypatch.setattr("sys.argv", ["pyright_to_gitlab.py"])
    cli()
    captured = capsys.readouterr()
    result = json.loads(captured.out)
    assert len(result) == 1
    assert result[0]["severity"] == severity_expected


def test_missing_rule(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    """Test that missing rule field is handled with default."""
    pyright = {
        "generalDiagnostics": [
            {
                "file": "test.py",
                "severity": "error",
                "message": "Test error",
                "range": {
                    "start": {"line": 1, "character": 0},
                    "end": {"line": 1, "character": 5},
                },
            }
        ]
    }
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(pyright)))
    monkeypatch.setattr("sys.argv", ["pyright_to_gitlab.py"])
    cli()
    captured = capsys.readouterr()
    result = json.loads(captured.out)
    assert len(result) == 1
    assert result[0]["check_name"] == "pyright: unknown"


def test_empty_diagnostics(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    """Test handling of empty generalDiagnostics list."""
    pyright = {"generalDiagnostics": []}
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(pyright)))
    monkeypatch.setattr("sys.argv", ["pyright_to_gitlab.py"])
    cli()
    captured = capsys.readouterr()
    result = json.loads(captured.out)
    assert result == []


def test_missing_general_diagnostics(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    """Test handling when generalDiagnostics key is missing."""
    pyright = {"version": "1.0", "summary": {}}
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(pyright)))
    monkeypatch.setattr("sys.argv", ["pyright_to_gitlab.py"])
    cli()
    captured = capsys.readouterr()
    result = json.loads(captured.out)
    assert result == []


def test_missing_range_field(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    """Test that missing range field defaults to 0 for all positions."""
    pyright = {
        "generalDiagnostics": [
            {
                "file": "test.py",
                "severity": "error",
                "message": "Test error",
                "rule": "testRule",
                # Missing 'range' field entirely
            }
        ]
    }
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(pyright)))
    monkeypatch.setattr("sys.argv", ["pyright_to_gitlab.py"])
    cli()
    captured = capsys.readouterr()
    result = json.loads(captured.out)
    assert len(result) == 1
    assert result[0]["location"]["positions"]["begin"]["line"] == 1
    assert result[0]["location"]["positions"]["begin"]["column"] == 1
    assert result[0]["location"]["positions"]["end"]["line"] == 1
    assert result[0]["location"]["positions"]["end"]["column"] == 1


def test_missing_start_in_range(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    """Test that missing start field in range defaults to 0."""
    pyright = {
        "generalDiagnostics": [
            {
                "file": "test.py",
                "severity": "error",
                "message": "Test error",
                "rule": "testRule",
                "range": {
                    # Missing 'start' field
                    "end": {"line": 10, "character": 20}
                },
            }
        ]
    }
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(pyright)))
    monkeypatch.setattr("sys.argv", ["pyright_to_gitlab.py"])
    cli()
    captured = capsys.readouterr()
    result = json.loads(captured.out)
    assert len(result) == 1
    assert result[0]["location"]["positions"] == {
        "begin": {"line": 1, "column": 1},
        "end": {"line": 11, "column": 21},
    }


def test_missing_end_in_range(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    """Test that missing end field in range defaults to 0."""
    pyright = {
        "generalDiagnostics": [
            {
                "file": "test.py",
                "severity": "error",
                "message": "Test error",
                "rule": "testRule",
                "range": {
                    "start": {"line": 5, "character": 10},
                    # Missing 'end' field
                },
            }
        ]
    }
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(pyright)))
    monkeypatch.setattr("sys.argv", ["pyright_to_gitlab.py"])
    cli()
    captured = capsys.readouterr()
    result = json.loads(captured.out)
    assert len(result) == 1
    assert result[0]["location"]["positions"] == {
        "begin": {"line": 6, "column": 11},
        "end": {"line": 1, "column": 1},
    }


def test_missing_line_in_start(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    """Test that missing line field in start position defaults to 0."""
    pyright = {
        "generalDiagnostics": [
            {
                "file": "test.py",
                "severity": "error",
                "message": "Test error",
                "rule": "testRule",
                "range": {
                    "start": {"character": 10},  # Missing 'line' field
                    "end": {"line": 10, "character": 20},
                },
            }
        ]
    }
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(pyright)))
    monkeypatch.setattr("sys.argv", ["pyright_to_gitlab.py"])
    cli()
    captured = capsys.readouterr()
    result = json.loads(captured.out)
    assert len(result) == 1
    assert result[0]["location"]["positions"] == {
        "begin": {"line": 1, "column": 11},
        "end": {"line": 11, "column": 21},
    }


def test_missing_character_in_end(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    """Test that missing character field in end position defaults to 0."""
    pyright = {
        "generalDiagnostics": [
            {
                "file": "test.py",
                "severity": "error",
                "message": "Test error",
                "rule": "testRule",
                "range": {
                    "start": {"line": 5, "character": 10},
                    "end": {
                        "line": 10,
                        # Missing 'character' field
                    },
                },
            }
        ]
    }
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(pyright)))
    monkeypatch.setattr("sys.argv", ["pyright_to_gitlab.py"])
    cli()
    captured = capsys.readouterr()
    result = json.loads(captured.out)
    assert len(result) == 1
    assert result[0]["location"]["positions"]["end"] == {"line": 11, "column": 1}


def test_missing_file_field(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    """Test that missing file field defaults to '<anonymous>'."""
    pyright = {
        "generalDiagnostics": [
            {
                # Missing 'file' field
                "severity": "error",
                "message": "Test error",
                "rule": "testRule",
                "range": {
                    "start": {"line": 5, "character": 10},
                    "end": {"line": 10, "character": 20},
                },
            }
        ]
    }
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(pyright)))
    monkeypatch.setattr("sys.argv", ["pyright_to_gitlab.py"])
    cli()
    captured = capsys.readouterr()
    result = json.loads(captured.out)
    assert len(result) == 1
    assert result[0]["location"]["path"] == "<anonymous>"


def test_missing_message_field(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    """Test that missing message field defaults to empty string."""
    pyright = {
        "generalDiagnostics": [
            {
                "file": "test.py",
                "severity": "error",
                # Missing 'message' field
                "rule": "testRule",
                "range": {
                    "start": {"line": 5, "character": 10},
                    "end": {"line": 10, "character": 20},
                },
            }
        ]
    }
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(pyright)))
    monkeypatch.setattr("sys.argv", ["pyright_to_gitlab.py"])
    cli()
    captured = capsys.readouterr()
    result = json.loads(captured.out)
    assert len(result) == 1
    assert result[0]["description"] == ""


def test_completely_empty_issue(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    """Test that a completely empty issue is handled with all defaults."""
    pyright = {
        "generalDiagnostics": [
            {}  # Completely empty issue
        ]
    }
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(pyright)))
    monkeypatch.setattr("sys.argv", ["pyright_to_gitlab.py"])
    cli()
    captured = capsys.readouterr()
    result = json.loads(captured.out)
    assert result == [
        {
            "check_name": "pyright: unknown",
            "description": "",
            "fingerprint": "dffaea5ca76e2b8d5ce64c938ce05945",
            "severity": "minor",
            "location": {
                "path": "<anonymous>",
                "positions": {
                    "begin": {"line": 1, "column": 1},
                    "end": {"line": 1, "column": 1},
                },
            },
        }
    ]


def test_version_flag(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    """Test that the --version flag outputs the correct version."""
    monkeypatch.setattr("sys.argv", ["pyright_to_gitlab.py", "--version"])
    with pytest.raises(SystemExit):
        cli()
    result = capsys.readouterr().out
    assert result.endswith(f"pyright_to_gitlab.py {version('pyright-to-gitlab')}\n")


# Only test README.md against CLI --help for Python 3.13+
@pytest.mark.skipif(
    sys.version_info < (3, 13),
    reason="argparse changed output format in 3.13",
)
def test_readme_usage_help_matches_cli(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    """Ensure README usage help block stays in sync with CLI --help output."""
    readme_path = Path(__file__).resolve().parents[1] / "README.md"
    readme_text = readme_path.read_text(encoding="utf-8")

    match = re.search(
        r"```text\n(usage: pyright-to-gitlab.*?)\n```", readme_text, flags=re.DOTALL
    )
    assert match, "Could not find Usage text block in README.md"

    expected_block = match.group(1).replace("\r\n", "\n").strip()
    expected_lines = expected_block.splitlines()
    assert expected_lines, "Usage block in README.md is empty"

    monkeypatch.setenv("COLUMNS", "120")
    monkeypatch.setattr("sys.argv", ["pyright-to-gitlab", "--help"])
    with pytest.raises(SystemExit, match="0"):
        cli()

    actual_help = capsys.readouterr().out.replace("\r\n", "\n").strip()
    expected_help = "\n".join(expected_lines).strip()

    actual_first, *actual_rest = actual_help.splitlines()
    expected_first, *expected_rest = expected_help.splitlines()
    assert actual_rest == expected_rest

    # argparse may render different executable prefixes in "usage:" across platforms.
    usage_pattern = re.compile(r"^usage:\s+.+?(\s+\[-h].*)$")
    actual_usage = usage_pattern.match(actual_first)
    expected_usage = usage_pattern.match(expected_first)
    assert actual_usage
    assert expected_usage
    assert actual_usage.group(1) == expected_usage.group(1)
