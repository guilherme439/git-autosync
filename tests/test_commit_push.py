"""Level 2: the committer (lib/commit-push.sh), against real repos in a sandbox."""

import unittest

from sandbox import Sandbox, git, head, process_exists, wait_until


class CommitPushTest(unittest.TestCase):
    def setUp(self):
        self.sandbox = Sandbox()
        self.addCleanup(self.sandbox.remove)
        self.pull_hook, self.pull_record = self.sandbox.hook("after-pull")
        self.commit_hook, self.commit_record = self.sandbox.hook("after-commit")
        self.repo = self.sandbox.clone("sync", self.settings())

    def settings(self, after_commit=None):
        return (f'mode = "sync"\ndebounce = "1s"\n[hooks]\n'
                f"after-pull = '{self.pull_hook}'\n"
                f"after-commit = '{after_commit or self.commit_hook}'\n")

    def edit(self, path, text):
        (self.repo / path).parent.mkdir(parents=True, exist_ok=True)
        (self.repo / path).write_text(text)

    def test_commits_and_pushes(self):
        before = head(self.repo)
        self.edit("notes.txt", "hello\n")
        self.sandbox.commit_and_wait(self.repo)
        after = head(self.repo)
        self.assertNotEqual(before, after)
        self.assertEqual(after, self.sandbox.remote_head())
        self.assertEqual(f"after-commit {before} {after}\n", self.commit_record.read_text())
        self.assertFalse(self.pull_record.exists())
        self.assertIn("-u normal -i emblem-default Git Autosync: sync Pushed 1 file(s)",
                      self.sandbox.notifications())

    def test_edits_within_the_debounce_make_one_commit(self):
        for number in range(3):
            self.edit(f"file{number}.txt", "x\n")
            pid = self.sandbox.start_committer(self.repo)
        wait_until(lambda: not process_exists(pid), what="the last committer run")
        self.assertEqual(2, len(self.sandbox.remote_log()))
        self.assertIn("-u normal -i emblem-default Git Autosync: sync Pushed 3 file(s)",
                      self.sandbox.notifications())

    def test_a_commit_left_unpushed_is_pushed_next_time(self):
        self.edit("notes.txt", "hello\n")
        git("add", "-A", cwd=self.repo, env=self.sandbox.env)
        git("commit", "-qm", "left behind", cwd=self.repo, env=self.sandbox.env)
        self.sandbox.commit_and_wait(self.repo)
        self.assertEqual(head(self.repo), self.sandbox.remote_head())
        self.assertIn("left behind", self.sandbox.remote_log())

    def test_rebases_over_remote_commits_and_runs_both_hooks(self):
        remote_before = head(self.repo)
        remote_after = self.sandbox.commit_elsewhere("theirs.txt", "theirs\n")
        self.edit("mine.txt", "mine\n")
        self.sandbox.commit_and_wait(self.repo)
        mine = head(self.repo)
        self.assertEqual(mine, self.sandbox.remote_head())
        self.assertEqual(remote_after, git("rev-parse", "HEAD~1", cwd=self.repo))
        self.assertEqual(f"after-pull {remote_before} {remote_after}\n", self.pull_record.read_text())
        self.assertEqual(f"after-commit {remote_after} {mine}\n", self.commit_record.read_text())

    def test_a_conflicting_rebase_is_aborted_and_notifies(self):
        self.sandbox.commit_elsewhere("README", "theirs\n")
        self.edit("README", "mine\n")
        self.sandbox.commit_and_wait(self.repo)
        self.assertFalse((self.repo / ".git" / "rebase-merge").exists())
        self.assertEqual(["Could not integrate the remote changes - see git-autosync status"],
                         self.sandbox.problems(self.repo)["integrate-failed"])

    def test_refuses_a_checkout_off_the_branch(self):
        git("checkout", "-q", "-b", "elsewhere", cwd=self.repo)
        self.edit("notes.txt", "hello\n")
        self.sandbox.commit_and_wait(self.repo)
        self.assertEqual(1, len(self.sandbox.remote_log()))
        self.assertIn("repo-state", self.sandbox.problems(self.repo))

    def test_an_unreachable_remote_notifies_each_attempt_once(self):
        git("remote", "set-url", "origin", str(self.sandbox.path / "missing.git"), cwd=self.repo)
        self.edit("notes.txt", "hello\n")
        self.sandbox.commit_and_wait(self.repo)
        first_run = self.sandbox.notifications()
        self.assertEqual(4, len(first_run))
        self.assertIn("Git connection: attempt 1 failed (exit 128)", first_run[0])
        self.assertIn("No connection to the remote after 3 attempts", first_run[3])

        self.sandbox.clear_notifications()
        self.sandbox.commit_and_wait(self.repo)
        self.assertEqual([], self.sandbox.notifications())

        git("remote", "set-url", "origin", str(self.sandbox.remote), cwd=self.repo)
        self.sandbox.commit_and_wait(self.repo)
        self.assertEqual(head(self.repo), self.sandbox.remote_head())
        self.assertEqual({}, self.sandbox.problems(self.repo))

    def test_a_failing_hook_notifies(self):
        self.sandbox.write_settings(self.repo, self.settings(after_commit="exit 4"))
        self.edit("notes.txt", "hello\n")
        self.sandbox.commit_and_wait(self.repo)
        self.assertEqual(["The after-commit hook failed (exit 4) - see git-autosync status"],
                         self.sandbox.problems(self.repo)["hook-after-commit"])

    def test_hooks_come_from_the_settings_after_the_push(self):
        other_hook, other_record = self.sandbox.hook("other")
        self.edit("notes.txt", "hello\n")
        pid = self.sandbox.start_committer(self.repo)
        # While the run waits out its debounce, as a rebase changing them would.
        self.sandbox.write_settings(self.repo, self.settings(after_commit=other_hook))
        wait_until(lambda: not process_exists(pid), what="the committer's run")
        self.assertTrue(other_record.exists())
        self.assertFalse(self.commit_record.exists())

    def test_nothing_to_do(self):
        self.sandbox.commit_and_wait(self.repo)
        self.assertEqual([], self.sandbox.notifications())
        self.assertEqual(1, len(self.sandbox.remote_log()))
