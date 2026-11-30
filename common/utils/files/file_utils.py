import re
from pathlib import Path
from typing import Callable, Optional, Set



class FileUtils:

    _BUNDLE_HEADER_RE = re.compile(r"^<<<FILE:\s*(.+?)\s*>>>$", re.MULTILINE)
    _BUNDLE_META_RE =   re.compile(r"^#\s*(\w+):\s*(.+)$", re.MULTILINE)

    @classmethod
    def traverse(cls, src_dir: Path, extensions: Optional[Set[str]], 
                 callback: Optional[Callable[[Path], None]],
                 recursive=True) -> None:
        if not callback:
            print("FileUtils.traverse() Предупреждение: Метод traverse вызван без функции-колбэка.")
            return

        if not src_dir.exists() or not src_dir.is_dir():
            print(f"FileUtils.traverse() Директория {src_dir} не существует или не является папкой.")
            return

        iterator = src_dir.rglob("*") if recursive else src_dir.glob("*")
        for file_path in iterator:
            if file_path.is_file():
                if not extensions or file_path.suffix in extensions:
                    try:
                        callback(file_path)
                    except Exception as e:
                        print(f"Ошибка при обработке файла {file_path} внутри колбэка: {e}")


    # ------------------------------------------------------------------ #
    #  Skeleton builder
    # ------------------------------------------------------------------ #

    @classmethod
    def build_skeleton(
        cls,
        spec: dict,
        target_dir: Path,
        overwrite: bool = False,
        dry_run: bool = False,
        context: Optional[dict] = None,
        strict_templates: bool = False,
    ) -> dict:
        """
        Create files/directories from a nested spec dict.

        Rules:
            dict   -> directory (recurse)
            str    -> file (write text; "" = empty file)
            other  -> skipped (recorded in errors)

        Args:
            spec:              nested dict describing structure
            target_dir:        root directory to create structure in
            overwrite:         if False, existing files are skipped
                               (existing directories are always reused)
            dry_run:           if True, only report (no IO on disk)
            context:           optional dict for template substitution
                               in file contents: "{{ var }}" -> context["var"]
            strict_templates:  if True, missing {{ var }} in context raises
                               (recorded in errors); if False, left as-is

        Returns:
            {
                "created": [Path, ...],
                "skipped": [Path, ...],
                "errors":  [(Path, str), ...],
            }
        """
        result = {
            "created": [],
            "skipped": [],
            "errors": [],
        }
        context = context or {}

        def _render(text: str) -> str:
            if not context:
                if strict_templates and "{{" in text:
                    raise KeyError("context is empty but template has {{ ... }}")
                return text

            def repl(m):
                key = m.group(1).strip()
                if key not in context:
                    if strict_templates:
                        raise KeyError(f"Missing template variable: {key!r}")
                    return m.group(0)   # leave as-is
                return str(context[key])

            return re.sub(r"\{\{\s*(\w+)\s*\}\}", repl, text)

        def _walk(current_spec: dict, current_dir: Path) -> None:
            for name, value in current_spec.items():
                path = current_dir / name

                # --- directory ---
                if isinstance(value, dict):
                    if path.exists() and path.is_file():
                        result["errors"].append(
                            (path, "path exists as file (expected directory)")
                        )
                        continue
                    if not path.exists():
                        if dry_run:
                            result["created"].append(path)
                        else:
                            try:
                                path.mkdir(parents=True, exist_ok=True)
                                result["created"].append(path)
                            except Exception as exc:
                                result["errors"].append((path, str(exc)))
                                continue
                    else:
                        result["skipped"].append(path)

                    _walk(value, path)

                # --- file ---
                elif isinstance(value, str):
                    if path.exists() and path.is_dir():
                        result["errors"].append(
                            (path, "path exists as directory (expected file)")
                        )
                        continue
                    if path.exists() and not overwrite:
                        result["skipped"].append(path)
                        continue
                    if dry_run:
                        result["created"].append(path)
                        continue
                    try:
                        rendered = _render(value)
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_text(rendered, encoding="utf-8")
                        result["created"].append(path)
                    except KeyError as exc:
                        result["errors"].append((path, str(exc)))
                    except Exception as exc:
                        result["errors"].append((path, str(exc)))

                # --- unsupported ---
                else:
                    result["errors"].append(
                        (path, f"unsupported value type: {type(value).__name__}")
                    )

        target_dir = Path(target_dir)
        if not dry_run:
            target_dir.mkdir(parents=True, exist_ok=True)

        _walk(spec, target_dir)
        return result

    # ------------------------------------------------------------------ #

    @classmethod
    def build_skeleton_from_file(
        cls,
        spec_file: Path,
        target_dir: Path,
        overwrite: bool = False,
        dry_run: bool = False,
        context: Optional[dict] = None,
        strict_templates: bool = False,
    ) -> dict:
        """
        Load spec from a text file (our format) and build the skeleton.
        See build_skeleton for rules and return value.
        """
        from common.utils.serialization import TextDicLoader
        spec = TextDicLoader.load(spec_file)
        return cls.build_skeleton(
            spec,
            target_dir,
            overwrite=overwrite,
            dry_run=dry_run,
            context=context,
            strict_templates=strict_templates,
        )


    #---------------------------------------------------------------------
    # Bundle
    #---------------------------------------------------------------------
    @classmethod
    def bundle(
        cls,
        src_dir,
        dst_file,
        extensions: Optional[Set[str]] = None,
        separator: str = "\n\n",
        encoding: str = "utf-8",
        header: bool = True,
        recursive: bool = True
    ) -> dict:
        """
        Concatenate all matching files under `src_dir` into a single `dst_file`.

        Output format (optional header + file blocks; order = traversal order):

            # === BUNDLE METADATA ===
            # src:        tools/ui_editor
            # extensions: .kv .py
            # separator:  '\\n\\n'
            # encoding:   utf-8
            # files:      5
            # =======================

            <<<FILE: a.py>>>
            <file content>
            <separator>
            <<<FILE: sub/c.py>>>
            <file content>
            <separator>
            ...

        The header is a set of comment lines (`# ...`) before the first
        `<<<FILE: ...>>>` marker. It is ignored by `unbundle` and serves
        as human/LLM-readable metadata: where the files came from, how
        they are separated, etc.

        Args:
            src_dir:     root directory to scan (recursively). str | Path.
            dst_file:    output bundle file (created/overwritten). str | Path.
            extensions:  set of file suffixes to include, e.g. {".py", ".kv"}.
                         None/empty -> include all files.
            separator:   text inserted between file blocks. Default "\\n\\n".
            encoding:    file encoding (default "utf-8").
            header:      if True, write metadata header at the top.

        Returns:
            {
                "files":   [Path, ...],        # files included (traversal order)
                "skipped": [Path, ...],        # unreadable files
                "errors":  [(Path, str), ...], # (path, error message)
            }

        Demo:
            >>> FileUtils.bundle(
            ...     "tools/ui_editor",
            ...     "ui_editor.bundle",
            ...     extensions={".py", ".kv"},
            ... )
        """
        src_dir = Path(src_dir)
        dst_file = Path(dst_file)
        result = {"files": [], "skipped": [], "errors": []}

        if not src_dir.exists() or not src_dir.is_dir():
            result["errors"].append((src_dir, "not a directory"))
            return result

        # collect via traverse (extensions = suffixes); order = traversal order
        paths = []
        cls.traverse(src_dir, extensions, lambda p: paths.append(p),recursive)

        chunks = []
        for p in paths:
            rel = p.relative_to(src_dir).as_posix()
            try:
                content = p.read_text(encoding=encoding)
            except Exception as exc:
                result["skipped"].append(p)
                result["errors"].append((p, str(exc)))
                continue
            chunks.append(f"<<<FILE: {rel}>>>\n{content}")
            result["files"].append(p)

        dst_file.parent.mkdir(parents=True, exist_ok=True)

        header_text = ""
        if header:
            ext_str = " ".join(sorted(extensions or ())) or "(all)"
            header_lines = [
                "# === BUNDLE METADATA ===",
                f"# src:        {src_dir.as_posix()}",
                f"# extensions: {ext_str}",
                f"# separator:  {separator!r}",
                f"# encoding:   {encoding}",
                f"# files:      {len(chunks)}",
                "# =======================",
                "",
            ]
            header_text = "\n".join(header_lines) + "\n"

        payload = header_text + separator.join(chunks)
        if chunks:
            payload += separator
        dst_file.write_text(payload, encoding=encoding)
        return result

    @classmethod
    def _read_bundle_meta(cls, text: str) -> dict:
        """Parse '# key: value' lines from the header (before first <<<FILE:)."""
        m = cls._BUNDLE_HEADER_RE.search(text)
        head = text[:m.start()] if m else text
        meta = {}
        for mm in cls._BUNDLE_META_RE.finditer(head):
            key, value = mm.group(1).strip().lower(), mm.group(2).strip()
            meta[key] = value
        return meta

    @classmethod
    def unbundle(
        cls,
        bundle_file,
        dst_dir=None,
        overwrite: bool = False,
        separator: str = "\n\n",
        encoding: str = "utf-8",
    ) -> dict:
        """
        Split a bundle file (created by `bundle`) back into separate files.

        Expected format:

            # === BUNDLE METADATA ===
            # src:        tools/ui_editor/widgets/inspector_panel
            # extensions: .py
            # separator:  '\\n\\n'
            # encoding:   utf-8
            # files:      4
            # =======================

            <<<FILE: relative/path>>>
            <file content>
            <separator>
            <<<FILE: relative/path>>>
            <file content>
            <separator>
            ...

        `dst_dir` defaults to `None`, in which case the destination is taken
        from the bundle header (`# src: ...`). If there is no header / no `src`,
        it falls back to "restored".

        Args:
            bundle_file:  file produced by `bundle`. str | Path.
            dst_dir:      root directory to restore files into. str | Path | None.
                          None -> header `src` -> "restored".
            overwrite:    if False, existing files are skipped.
            separator:    separator used in `bundle`. Default "\\n\\n".
            encoding:     file encoding (default "utf-8").

        Returns:
            {
                "created": [Path, ...],
                "skipped": [Path, ...],
                "errors":  [(Path, str), ...]
            }

        Safety:
            - Paths from the bundle are resolved against `dst_dir`.
            - Paths escaping `dst_dir` (e.g. "../x" or absolute) are rejected.

        Demo:
            >>> FileUtils.unbundle("fix.bundle")            # -> header src
            >>> FileUtils.unbundle("fix.bundle", "restored") # -> explicit
        """
        bundle_file = Path(bundle_file)
        result = {"created": [], "skipped": [], "errors": []}

        if not bundle_file.is_file():
            result["errors"].append((bundle_file, "bundle file not found"))
            return result

        text = bundle_file.read_text(encoding=encoding)
        meta = cls._read_bundle_meta(text)

        # resolve dst_dir: explicit > header src > "restored"
        if dst_dir is None:
            header_src = meta.get("src")
            if header_src:
                dst_dir = header_src
                print(f"[unbundle] dst_dir from header: {dst_dir}")
            else:
                dst_dir = "restored"
                print(f"[unbundle] dst_dir fallback: {dst_dir}")
        dst_dir = Path(dst_dir)

        parts = cls._BUNDLE_HEADER_RE.split(text)
        if len(parts) < 3:
            result["errors"].append((bundle_file, "no <<<FILE: ...>>> headers found"))
            return result

        dst_root = dst_dir.resolve()

        for i in range(1, len(parts) - 1, 2):
            rel = parts[i].strip()
            content = parts[i + 1]

            # strip header-line newline
            if content.startswith("\n"):
                content = content[1:]
            # strip separator between this block and the next header
            if content.endswith(separator):
                content = content[: -len(separator)]

            target = dst_dir / rel
            try:
                resolved = target.resolve()
            except Exception as exc:
                result["errors"].append((target, f"resolve failed: {exc}"))
                continue
            if not resolved.is_relative_to(dst_root):
                result["errors"].append((target, "path escapes dst_dir (rejected)"))
                continue

            if target.exists() and not overwrite:
                result["skipped"].append(target)
                continue
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content, encoding=encoding)
                result["created"].append(target)
            except Exception as exc:
                result["errors"].append((target, str(exc)))

        return result