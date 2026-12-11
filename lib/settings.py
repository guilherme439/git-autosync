#!/usr/bin/env python3
"""Reads a repo's .git-autosync.toml and the global config, and prints both as
shell assignments for the bash scripts to eval:

    settings.py <repo>
"""

import os
import re
import shlex
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

REPO_FILE = ".git-autosync.toml"
MODES = ("pull", "sync")
SECONDS_PER_UNIT = {"s": 1, "m": 60, "h": 3600, "d": 86400}

# Never worth a watch: git's own folder and editors' temporary files.
ALWAYS_UNWATCHED = [".git", "*~", "*.swp", "*.swx", "*.tmp"]

# Every global setting, as <table>.<key>, with its default.
GLOBAL_DEFAULTS = {
    "notifications.repeat-error-after": "1d",
    "remote.connection-attempts": 3,
    "remote.connection-retry-delay": "10s",
}


class SettingsError(Exception):
    pass


@dataclass
class RepoSettings:
    mode: str
    branch: str
    remote: str
    pull_interval_seconds: int
    debounce_seconds: int
    watch_exclude: str
    after_pull_hook: str
    after_commit_hook: str


@dataclass
class GlobalSettings:
    repeat_error_seconds: int
    connection_attempts: int
    connection_retry_delay_seconds: int


def global_config_path():
    config_home = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return Path(config_home) / "git-autosync" / "config.toml"


def read_toml(path):
    try:
        with open(path, "rb") as file:
            return tomllib.load(file)
    except tomllib.TOMLDecodeError as error:
        raise SettingsError(f"{path} is not valid TOML: {error}")


def check_keys(table, known, where):
    unknown = sorted(set(table) - set(known))
    if unknown:
        raise SettingsError(f"{where}: unknown setting(s) {', '.join(unknown)}")


def parse_duration(value, where):
    match = re.fullmatch(r"(\d+)([smhd])", value) if isinstance(value, str) else None
    if not match:
        raise SettingsError(f'{where} must be a duration like "30s", "5m", "2h" or "1d", not {value!r}')
    return int(match[1]) * SECONDS_PER_UNIT[match[2]]


def parse_count(value, where):
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise SettingsError(f"{where} must be a whole number of at least 1, not {value!r}")
    return value


def string_setting(table, key, default, where):
    value = table.get(key, default)
    if not isinstance(value, str):
        raise SettingsError(f"{where}: {key} must be a string, not {value!r}")
    return value


def name_pattern(name):
    """One file or folder name, with * for any run of characters, as a POSIX
    extended regex."""
    escaped = re.sub(r"([.\[\](){}+?|^$\\])", r"\\\1", name)
    return escaped.replace("*", "[^/]*")


def watch_exclude(unwatched):
    """The regex inotifywait's --exclude takes: any path with one of these
    names as a component."""
    names = "|".join(name_pattern(name) for name in ALWAYS_UNWATCHED + unwatched)
    return rf"(^|/)({names})(/|$)"


def names_in_file(path):
    """One name per line; blank lines and lines starting with # are skipped."""
    try:
        lines = Path(path).read_text().splitlines()
    except OSError as error:
        raise SettingsError(f"can't read the unwatched file {path}: {error.strerror}")
    return [line.strip() for line in lines if line.strip() and not line.strip().startswith("#")]


def unwatched_names(table, repo, where):
    """The names `unwatched` gives: a list of them, or a file in the repo with one per line."""
    value = table.get("unwatched", [])
    if isinstance(value, str):
        return names_in_file(Path(repo) / value)
    if isinstance(value, list) and all(isinstance(name, str) for name in value):
        return value
    raise SettingsError(f"{where}: unwatched must be a list of names, or the path of a file with one per line")


def load_repo(repo):
    path = Path(repo) / REPO_FILE
    if not path.is_file():
        raise SettingsError(f"{path} does not exist")
    table = read_toml(path)
    known = ["mode", "branch", "remote", "pull-interval", "debounce", "unwatched", "hooks"]
    check_keys(table, known, path)

    mode = table.get("mode")
    if mode not in MODES:
        raise SettingsError(f"{path}: mode must be one of {', '.join(MODES)}, not {mode!r}")

    hooks = table.get("hooks", {})
    if not isinstance(hooks, dict):
        raise SettingsError(f"{path}: hooks must be a table")
    check_keys(hooks, ["after-pull", "after-commit"], f"{path} [hooks]")

    return RepoSettings(
        mode=mode,
        branch=string_setting(table, "branch", "main", path),
        remote=string_setting(table, "remote", "origin", path),
        pull_interval_seconds=parse_duration(table.get("pull-interval", "5m"), f"{path}: pull-interval"),
        debounce_seconds=parse_duration(table.get("debounce", "5m"), f"{path}: debounce"),
        watch_exclude=watch_exclude(unwatched_names(table, repo, path)),
        after_pull_hook=string_setting(hooks, "after-pull", "", f"{path} [hooks]"),
        after_commit_hook=string_setting(hooks, "after-commit", "", f"{path} [hooks]"),
    )


def global_values(path):
    """The global settings the file sets, as <table>.<key>: value."""
    tables = read_toml(path) if path.is_file() else {}
    values = {}
    for table_name, table in tables.items():
        if not isinstance(table, dict):
            raise SettingsError(f"{path}: {table_name} must be a table, like [{table_name}]")
        for key, value in table.items():
            values[f"{table_name}.{key}"] = value
    check_keys(values, GLOBAL_DEFAULTS, path)
    return values


def load_global():
    path = global_config_path()
    values = GLOBAL_DEFAULTS | global_values(path)
    return GlobalSettings(
        repeat_error_seconds=parse_duration(
            values["notifications.repeat-error-after"], f"{path}: notifications.repeat-error-after"),
        connection_attempts=parse_count(
            values["remote.connection-attempts"], f"{path}: remote.connection-attempts"),
        connection_retry_delay_seconds=parse_duration(
            values["remote.connection-retry-delay"], f"{path}: remote.connection-retry-delay"),
    )


def shell_assignments(repo_settings, global_settings):
    values = {
        "MODE": repo_settings.mode,
        "BRANCH": repo_settings.branch,
        "REMOTE": repo_settings.remote,
        "PULL_INTERVAL_SECONDS": repo_settings.pull_interval_seconds,
        "DEBOUNCE_SECONDS": repo_settings.debounce_seconds,
        "WATCH_EXCLUDE": repo_settings.watch_exclude,
        "AFTER_PULL_HOOK": repo_settings.after_pull_hook,
        "AFTER_COMMIT_HOOK": repo_settings.after_commit_hook,
        "REPEAT_ERROR_SECONDS": global_settings.repeat_error_seconds,
        "CONNECTION_ATTEMPTS": global_settings.connection_attempts,
        "CONNECTION_RETRY_DELAY_SECONDS": global_settings.connection_retry_delay_seconds,
    }
    return "\n".join(f"{name}={shlex.quote(str(value))}" for name, value in values.items())


def main():
    if len(sys.argv) != 2:
        sys.exit(f"usage: {sys.argv[0]} <repo>")
    try:
        print(shell_assignments(load_repo(sys.argv[1]), load_global()))
    except SettingsError as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main()
