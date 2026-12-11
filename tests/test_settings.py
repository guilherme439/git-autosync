"""Level 1: the settings files, read by lib/settings.py and changed by lib/config.py."""

import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lib"))
import config  # noqa: E402
import settings  # noqa: E402
from settings import SettingsError  # noqa: E402


class TempDirTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="git-autosync-test-"))
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        patcher = mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(self.dir / "config")})
        patcher.start()
        self.addCleanup(patcher.stop)

    def repo_settings(self, text):
        (self.dir / ".git-autosync.toml").write_text(text)
        return settings.load_repo(self.dir)

    def global_config(self, text):
        path = settings.global_config_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)


class RepoSettingsTest(TempDirTest):
    def test_only_the_mode_is_needed(self):
        loaded = self.repo_settings('mode = "pull"')
        self.assertEqual(("pull", "main", "origin", 300, 300, "", ""),
                         (loaded.mode, loaded.branch, loaded.remote, loaded.pull_interval_seconds,
                          loaded.debounce_seconds, loaded.after_pull_hook, loaded.after_commit_hook))

    def test_every_setting(self):
        loaded = self.repo_settings('mode = "sync"\nbranch = "trunk"\nremote = "up"\n'
                                    'pull-interval = "2h"\ndebounce = "30s"\n'
                                    '[hooks]\nafter-pull = "a"\nafter-commit = "b"\n')
        self.assertEqual(("sync", "trunk", "up", 7200, 30, "a", "b"),
                         (loaded.mode, loaded.branch, loaded.remote, loaded.pull_interval_seconds,
                          loaded.debounce_seconds, loaded.after_pull_hook, loaded.after_commit_hook))

    def test_a_missing_file(self):
        with self.assertRaisesRegex(SettingsError, "does not exist"):
            settings.load_repo(self.dir)

    def test_wrong_settings(self):
        cases = {
            'mode = "both"': "mode must be one of pull, sync",
            '': "mode must be one of",
            'mode = "pull"\ncolour = "red"': "unknown setting",
            'mode = "pull"\ndebounce = "10"': "debounce must be a duration",
            'mode = "pull"\npull-interval = 5': "pull-interval must be a duration",
            'mode = "pull"\nbranch = 3': "branch must be a string",
            'mode = "pull"\nunwatched = 3': "unwatched must be a list of names, or the path of a file",
            'mode = "pull"\nunwatched = ["a", 3]': "unwatched must be a list of names, or the path of a file",
            'mode = "pull"\nhooks = "x"': "hooks must be a table",
            'mode = "pull"\n[hooks]\nbefore-pull = "x"': "unknown setting",
            'mode = "pull"\nunwatched = "missing.txt"': "can't read the unwatched file",
            'mode = ': "not valid TOML",
        }
        for text, error in cases.items():
            with self.subTest(text=text), self.assertRaisesRegex(SettingsError, error):
                self.repo_settings(text)


class WatchExcludeTest(TempDirTest):
    def excluded(self, settings_text, path):
        regex = self.repo_settings(settings_text).watch_exclude
        return re.search(regex, path) is not None

    def test_git_and_editor_files_are_never_watched(self):
        for path in ["/r/.git/index", "/r/notes.txt~", "/r/.notes.txt.swp"]:
            with self.subTest(path=path):
                self.assertTrue(self.excluded('mode = "sync"', path))

    def test_names_match_whole_path_components(self):
        text = 'mode = "sync"\nunwatched = ["node_modules", "*.log", "a.b"]'
        self.assertTrue(self.excluded(text, "/r/web/node_modules/x/y.js"))
        self.assertTrue(self.excluded(text, "/r/logs/today.log"))
        self.assertTrue(self.excluded(text, "/r/a.b"))
        self.assertFalse(self.excluded(text, "/r/node_modules_old/x"))
        self.assertFalse(self.excluded(text, "/r/axb"))
        self.assertFalse(self.excluded(text, "/r/src/main.py"))

    def test_names_from_a_file(self):
        (self.dir / "unwatched.txt").write_text("# big folders\n\nscratch\n  cache  \n")
        text = 'mode = "sync"\nunwatched = "unwatched.txt"'
        for path in ["/r/scratch/a", "/r/cache/b"]:
            with self.subTest(path=path):
                self.assertTrue(self.excluded(text, path))
        self.assertFalse(self.excluded(text, "/r/# big folders/x"))


class GlobalSettingsTest(TempDirTest):
    def test_defaults(self):
        loaded = settings.load_global()
        self.assertEqual((86400, 3, 10), (loaded.repeat_error_seconds, loaded.connection_attempts,
                                          loaded.connection_retry_delay_seconds))

    def test_every_setting(self):
        self.global_config('[notifications]\nrepeat-error-after = "1h"\n'
                           '[remote]\nconnection-attempts = 5\nconnection-retry-delay = "1m"\n')
        loaded = settings.load_global()
        self.assertEqual((3600, 5, 60), (loaded.repeat_error_seconds, loaded.connection_attempts,
                                         loaded.connection_retry_delay_seconds))

    def test_wrong_settings(self):
        cases = {
            '[remote]\nconnection-attempts = 0': "at least 1",
            '[remote]\nconnection-attempts = true': "at least 1",
            '[remote]\nretries = 2': "unknown setting",
            'remote = 2': "must be a table",
            '[notifications]\nrepeat-error-after = "1w"': "must be a duration",
        }
        for text, error in cases.items():
            with self.subTest(text=text), self.assertRaisesRegex(SettingsError, error):
                self.global_config(text)
                settings.load_global()


class ConfigCommandTest(TempDirTest):
    def file_text(self):
        return settings.global_config_path().read_text()

    def test_set_starts_the_file_from_the_template(self):
        config.set_value("remote.connection-attempts", "5")
        self.assertIn("connection-attempts = 5\n", self.file_text())
        self.assertIn('# connection-retry-delay = "10s"', self.file_text())
        self.assertEqual(5, settings.load_global().connection_attempts)

    def test_set_replaces_a_value_and_keeps_the_other_lines(self):
        self.global_config('# mine\n[remote]\nconnection-attempts = 5  # tuned\n')
        config.set_value("remote.connection-attempts", "7")
        self.assertEqual("# mine\n[remote]\nconnection-attempts = 7\n", self.file_text())

    def test_set_adds_a_missing_table(self):
        self.global_config('[remote]\nconnection-attempts = 5\n')
        config.set_value("notifications.repeat-error-after", "2h")
        self.assertEqual(7200, settings.load_global().repeat_error_seconds)
        self.assertEqual(5, settings.load_global().connection_attempts)

    def test_unset(self):
        self.global_config('[remote]\nconnection-attempts = 5\nconnection-retry-delay = "1m"\n')
        config.unset_value("remote.connection-attempts")
        self.assertEqual('[remote]\nconnection-retry-delay = "1m"\n', self.file_text())

    def test_a_wrong_value_leaves_the_file_as_it_was(self):
        self.global_config('[remote]\nconnection-attempts = 5\n')
        for key, value in [("remote.connection-retry-delay", "10"), ("remote.connection-attempts", "x")]:
            with self.subTest(key=key), self.assertRaises(SettingsError):
                config.set_value(key, value)
        self.assertEqual('[remote]\nconnection-attempts = 5\n', self.file_text())

    def test_a_wrong_value_without_a_file_leaves_none(self):
        with self.assertRaises(SettingsError):
            config.set_value("notifications.repeat-error-after", "soon")
        self.assertFalse(settings.global_config_path().exists())

    def test_unknown_keys(self):
        with self.assertRaisesRegex(SettingsError, "unknown setting"):
            config.set_value("remote.retries", "2")

    def test_list_marks_defaults(self):
        self.global_config('[remote]\nconnection-attempts = 5\n')
        with mock.patch("builtins.print") as printed:
            config.print_list()
        lines = [call.args[0] for call in printed.call_args_list]
        self.assertEqual(["notifications.repeat-error-after=1d (default)",
                          "remote.connection-attempts=5",
                          "remote.connection-retry-delay=10s (default)"], lines)
