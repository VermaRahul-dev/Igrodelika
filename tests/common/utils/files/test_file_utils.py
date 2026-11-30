"""
Tests for FileUtils.build_skeleton / build_skeleton_from_file.
"""
import textwrap
from pathlib import Path


from common.utils.files.file_utils import FileUtils

# =========================================================================== #
#  Helpers
# =========================================================================== #

def _write(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(content).lstrip(), encoding="utf-8")
    return path


# =========================================================================== #
#  build_skeleton — basic
# =========================================================================== #

def test_build_simple(tmp_path):
    target = tmp_path / "out"
    spec = {
        "src": {
            "main.py": "print('hello')\n",
            "__init__.py": "",
        },
        "README.md": "# Project\n",
    }
    result = FileUtils.build_skeleton(spec, target)

    assert (target / "src").is_dir()
    assert (target / "src" / "main.py").read_text() == "print('hello')\n"
    assert (target / "src" / "__init__.py").read_text() == ""
    assert (target / "README.md").read_text() == "# Project\n"

    assert len(result["errors"]) == 0
    assert len(result["skipped"]) == 0
    assert len(result["created"]) == 4   # src/, src/main.py, src/__init__.py, README.md


def test_build_nested(tmp_path):
    target = tmp_path / "out"
    spec = {
        "a": {
            "b": {
                "c": {
                    "file.txt": "deep",
                },
            },
        },
    }
    result = FileUtils.build_skeleton(spec, target)
    assert (target / "a" / "b" / "c" / "file.txt").read_text() == "deep"
    assert len(result["errors"]) == 0


def test_build_empty_file(tmp_path):
    target = tmp_path / "out"
    spec = {"empty.txt": ""}
    FileUtils.build_skeleton(spec, target)
    assert (target / "empty.txt").is_file()
    assert (target / "empty.txt").read_text() == ""


def test_build_creates_target_dir(tmp_path):
    target = tmp_path / "deep" / "nested" / "target"
    spec = {"file.txt": "x"}
    FileUtils.build_skeleton(spec, target)
    assert target.is_dir()
    assert (target / "file.txt").read_text() == "x"


# =========================================================================== #
#  overwrite / skip
# =========================================================================== #

def test_build_skips_existing_file(tmp_path):
    target = tmp_path / "out"
    target.mkdir()
    (target / "file.txt").write_text("old")

    spec = {"file.txt": "new"}
    result = FileUtils.build_skeleton(spec, target, overwrite=False)

    assert (target / "file.txt").read_text() == "old"
    assert (target / "file.txt") in result["skipped"]
    assert len(result["created"]) == 0


def test_build_overwrites_existing_file(tmp_path):
    target = tmp_path / "out"
    target.mkdir()
    (target / "file.txt").write_text("old")

    spec = {"file.txt": "new"}
    result = FileUtils.build_skeleton(spec, target, overwrite=True)

    assert (target / "file.txt").read_text() == "new"
    assert (target / "file.txt") in result["created"]


def test_build_reuses_existing_dir(tmp_path):
    target = tmp_path / "out"
    (target / "existing").mkdir(parents=True)

    spec = {"existing": {"file.txt": "x"}}
    result = FileUtils.build_skeleton(spec, target)

    assert (target / "existing" / "file.txt").is_file()
    assert (target / "existing") in result["skipped"]
    assert (target / "existing" / "file.txt") in result["created"]


# =========================================================================== #
#  Conflicts (file vs dir)
# =========================================================================== #

def test_build_file_dir_conflict_file_expected(tmp_path):
    target = tmp_path / "out"
    target.mkdir()
    (target / "x").mkdir()   # path is dir, spec says file

    spec = {"x": "text"}
    result = FileUtils.build_skeleton(spec, target)

    assert len(result["errors"]) == 1
    assert "expected file" in result["errors"][0][1]


def test_build_file_dir_conflict_dir_expected(tmp_path):
    target = tmp_path / "out"
    target.mkdir()
    (target / "x").write_text("text")   # path is file, spec says dir

    spec = {"x": {"y": "z"}}
    result = FileUtils.build_skeleton(spec, target)

    assert len(result["errors"]) == 1
    assert "expected directory" in result["errors"][0][1]


# =========================================================================== #
#  dry_run
# =========================================================================== #

def test_build_dry_run_no_io(tmp_path):
    target = tmp_path / "out"
    spec = {
        "src": {"main.py": "x"},
        "README.md": "y",
    }
    result = FileUtils.build_skeleton(spec, target, dry_run=True)

    # nothing created on disk
    assert not target.exists()
    # but created list reports everything
    assert len(result["created"]) == 3   # src/, src/main.py, README.md
    assert len(result["errors"]) == 0


def test_build_dry_run_skips_existing(tmp_path):
    target = tmp_path / "out"
    target.mkdir()
    (target / "README.md").write_text("existing")

    spec = {"README.md": "new"}
    result = FileUtils.build_skeleton(spec, target, dry_run=True)

    assert (target / "README.md").read_text() == "existing"   # untouched
    assert (target / "README.md") in result["skipped"]


def test_build_dry_run_nested(tmp_path):
    target = tmp_path / "out"
    spec = {
        "a": {
            "b": {
                "file.txt": "x",
            },
        },
    }
    result = FileUtils.build_skeleton(spec, target, dry_run=True)
    assert not target.exists()
    assert len(result["created"]) == 3   # a/, a/b/, a/b/file.txt


# =========================================================================== #
#  Templates (context substitution)
# =========================================================================== #

def test_build_context_substitution(tmp_path):
    target = tmp_path / "out"
    spec = {
        "README.md": "# {{ project_name }}\n",
        "src": {
            "main.py": "print('{{ project_name }}')\n",
        },
    }
    context = {"project_name": "MyApp"}
    FileUtils.build_skeleton(spec, target, context=context)

    assert (target / "README.md").read_text() == "# MyApp\n"
    assert (target / "src" / "main.py").read_text() == "print('MyApp')\n"


def test_build_context_missing_var_lenient(tmp_path):
    """If variable missing and strict_templates=False, placeholder stays."""
    target = tmp_path / "out"
    spec = {"file.txt": "Hello, {{ name }}!"}
    FileUtils.build_skeleton(spec, target, context={"other": "x"})

    assert (target / "file.txt").read_text() == "Hello, {{ name }}!"


def test_build_context_missing_var_strict(tmp_path):
    """If variable missing and strict_templates=True, error recorded."""
    target = tmp_path / "out"
    spec = {"file.txt": "Hello, {{ name }}!"}
    result = FileUtils.build_skeleton(
        spec, target, context={"other": "x"}, strict_templates=True
    )

    assert not (target / "file.txt").exists()
    assert len(result["errors"]) == 1
    assert "Missing template variable" in result["errors"][0][1]


def test_build_context_no_placeholders(tmp_path):
    """If no placeholders, context is irrelevant."""
    target = tmp_path / "out"
    spec = {"file.txt": "plain text"}
    FileUtils.build_skeleton(spec, target, context={"x": "y"})
    assert (target / "file.txt").read_text() == "plain text"


def test_build_context_multiple_vars(tmp_path):
    target = tmp_path / "out"
    spec = {"file.txt": "{{ a }}-{{ b }}-{{ a }}"}
    FileUtils.build_skeleton(spec, target, context={"a": "1", "b": "2"})
    assert (target / "file.txt").read_text() == "1-2-1"


def test_build_context_in_key_not_substituted(tmp_path):
    """Template substitution only in file contents, not in file names."""
    target = tmp_path / "out"
    spec = {"{{ name }}.txt": "content"}
    FileUtils.build_skeleton(spec, target, context={"name": "hello"})
    # file name is literal '{{ name }}.txt'
    assert (target / "{{ name }}.txt").is_file()
    assert (target / "{{ name }}.txt").read_text() == "content"


# =========================================================================== #
#  build_skeleton_from_file
# =========================================================================== #

def test_build_from_file(tmp_path):
    spec_file = _write(tmp_path / "spec.txt", """
    src:
        main.py: "print('hello')"
        __init__.py: ""
    README.md: "# My Project"
    """)
    target = tmp_path / "out"

    result = FileUtils.build_skeleton_from_file(spec_file, target)

    assert (target / "src" / "main.py").read_text() == "print('hello')"
    assert (target / "src" / "__init__.py").read_text() == ""
    assert (target / "README.md").read_text() == "# My Project"
    assert len(result["errors"]) == 0


def test_build_from_file_with_context(tmp_path):
    spec_file = _write(tmp_path / "spec.txt", """
    README.md: "# {{ project_name }} v{{ version }}"
    src:
        main.py: "APP_NAME = '{{ project_name }}'"
    """)
    target = tmp_path / "out"
    FileUtils.build_skeleton_from_file(
        spec_file, target,
        context={"project_name": "MyApp", "version": "1.0"},
    )

    assert (target / "README.md").read_text() == "# MyApp v1.0"
    assert (target / "src" / "main.py").read_text() == "APP_NAME = 'MyApp'"


def test_build_from_file_multiline(tmp_path):
    spec_file = _write(tmp_path / "spec.txt", """
    main.py: '''
    def main():
        print("hello")

    if __name__ == "__main__":
        main()
    '''
    """)
    target = tmp_path / "out"
    FileUtils.build_skeleton_from_file(spec_file, target)

    content = (target / "main.py").read_text()
    assert "def main():" in content
    assert 'print("hello")' in content
    assert "__main__" in content


def test_build_from_file_dry_run(tmp_path):
    spec_file = _write(tmp_path / "spec.txt", """
    src:
        main.py: "x"
    README.md: "y"
    """)
    target = tmp_path / "out"
    result = FileUtils.build_skeleton_from_file(spec_file, target, dry_run=True)

    assert not target.exists()
    assert len(result["created"]) == 3   # src/, src/main.py, README.md


# =========================================================================== #
#  Unsupported value types
# =========================================================================== #

def test_build_unsupported_value(tmp_path):
    target = tmp_path / "out"
    spec = {"num.txt": 42, "list.txt": [1, 2, 3]}
    result = FileUtils.build_skeleton(spec, target)

    assert len(result["errors"]) == 2
    assert all("unsupported" in err[1] for err in result["errors"])
    # nothing created for these entries
    assert not (target / "num.txt").exists()
    assert not (target / "list.txt").exists()