#!/usr/bin/env python3
"""git-autosync's global settings, read and changed the way
`git config --global` does it for git's:

    config.py --list               every setting, and which are defaults
    config.py <key>                one setting's value
    config.py <key> <value>        sets it
    config.py --unset <key>        back to its default
    config.py --edit               opens the file in $VISUAL or $EDITOR
"""

import json
import os
import re
import subprocess
import sys

from settings import GLOBAL_DEFAULTS, SettingsError, global_config_path, global_values, load_global

USAGE = __doc__.split("\n\n", 1)[1].rstrip().replace("config.py", "git-autosync config")


def template():
    """The file --edit starts from: every setting at its default, commented out."""
    lines = ["# git-autosync's global settings. Every one is optional, and shown here at",
             "# its default: uncomment a line to change it. See docs/settings.md."]
    current_table = None
    for key, default in GLOBAL_DEFAULTS.items():
        table, name = key.split(".", 1)
        if table != current_table:
            lines += ["", f"[{table}]"]
            current_table = table
        lines.append(f"# {name} = {json.dumps(default)}")
    return "\n".join(lines) + "\n"


def check_known(key):
    if key not in GLOBAL_DEFAULTS:
        raise SettingsError(f"unknown setting {key!r}: git-autosync config --list shows them all")


def toml_literal(key, text):
    """The value typed on the command line, written the way the setting's type needs."""
    if isinstance(GLOBAL_DEFAULTS[key], int):
        if not text.isdigit():
            raise SettingsError(f"{key} must be a whole number, not {text!r}")
        return text
    return json.dumps(text)


def key_of(line):
    match = re.match(r"\s*([A-Za-z0-9_-]+)\s*=", line)
    return match[1] if match else None


def table_bounds(lines, table):
    """Where the table's header is, and where its lines end; None when absent."""
    header = f"[{table}]"
    for start, line in enumerate(lines):
        if line.strip() == header:
            end = next((index for index in range(start + 1, len(lines))
                        if lines[index].strip().startswith("[")), len(lines))
            return start, end
    return None


def with_value(lines, key, literal):
    table, name = key.split(".", 1)
    setting = f"{name} = {literal}"
    bounds = table_bounds(lines, table)
    if bounds is None:
        return lines + ["", f"[{table}]", setting]
    start, end = bounds
    for index in range(start + 1, end):
        if key_of(lines[index]) == name:
            return lines[:index] + [setting] + lines[index + 1:]
    return lines[:start + 1] + [setting] + lines[start + 1:]


def without_value(lines, key):
    table, name = key.split(".", 1)
    bounds = table_bounds(lines, table)
    if bounds is None:
        return lines
    start, end = bounds
    return [line for index, line in enumerate(lines) if not (start < index < end and key_of(line) == name)]


def write_checked(text):
    """Writes the file, and puts the old one back if the new one isn't valid."""
    path = global_config_path()
    old_text = path.read_text() if path.is_file() else None
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    try:
        load_global()
    except SettingsError:
        if old_text is None:
            path.unlink()
        else:
            path.write_text(old_text)
        raise


def current_lines():
    path = global_config_path()
    return (path.read_text() if path.is_file() else template()).splitlines()


def print_list():
    values = global_values(global_config_path())
    for key, default in GLOBAL_DEFAULTS.items():
        if key in values:
            print(f"{key}={values[key]}")
        else:
            print(f"{key}={default} (default)")


def print_value(key):
    check_known(key)
    print(global_values(global_config_path()).get(key, GLOBAL_DEFAULTS[key]))


def set_value(key, text):
    check_known(key)
    write_checked("\n".join(with_value(current_lines(), key, toml_literal(key, text))) + "\n")


def unset_value(key):
    check_known(key)
    write_checked("\n".join(without_value(current_lines(), key)) + "\n")


def edit():
    path = global_config_path()
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(template())
    editor = os.environ.get("VISUAL") or os.environ.get("EDITOR") or "vi"
    subprocess.run([*editor.split(), str(path)], check=False)
    load_global()


def run(arguments):
    match arguments:
        case ["--list"]:
            print_list()
        case ["--edit"]:
            edit()
        case ["--unset", key]:
            unset_value(key)
        case [key] if not key.startswith("-"):
            print_value(key)
        case [key, value] if not key.startswith("-"):
            set_value(key, value)
        case _:
            print(f"usage:\n{USAGE}", file=sys.stderr)
            sys.exit(1)


def main():
    try:
        run(sys.argv[1:])
    except SettingsError as error:
        sys.exit(f"git-autosync: {error}")


if __name__ == "__main__":
    main()
