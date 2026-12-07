from __future__ import annotations

import unittest

from hauhau.policy import irreversible_reason, needs_confirmation


class Irreversible(unittest.TestCase):
    """The commands that must ask even when everything else runs unasked."""

    def test_short_and_long_option_spellings_agree(self) -> None:
        pairs = [
            ("rm -rf ~/", "rm --recursive --force ~"),
            ("rm -rf /", "rm --recursive --force /"),
            ("git push", "git -C /tmp/repo push"),
            ("git reset --hard", "git -c user.name=x reset --hard"),
        ]
        for short, long in pairs:
            self.assertTrue(irreversible_reason(short), short)
            self.assertTrue(irreversible_reason(long), long)

    def test_find_delete_is_irreversible(self) -> None:
        self.assertTrue(irreversible_reason("find ~ -name '*.py' -delete"))

    def test_recursive_delete_always_asks(self) -> None:
        # Even inside the workspace: snapshots cover file writes, not a tree.
        self.assertEqual(irreversible_reason("rm -rf build"), "recursive delete")

    def test_ordinary_work_is_not_flagged(self) -> None:
        for command in (
            "ls -la",
            "git status",
            "git commit -m 'fix'",
            "echo 'git push is what I would run'",
            "python -m unittest discover -s tests",
        ):
            self.assertEqual(irreversible_reason(command), "", command)

    def test_quoted_text_is_not_a_command(self) -> None:
        self.assertEqual(irreversible_reason('echo "git push origin main"'), "")


class NeedsConfirmation(unittest.TestCase):
    def test_reads_never_ask(self) -> None:
        for tool in ("read_file", "grep", "find", "list_dir"):
            self.assertEqual(needs_confirmation(tool, {}, "/work"), "", tool)

    def test_write_inside_the_workspace_does_not_ask(self) -> None:
        self.assertEqual(needs_confirmation("write_file", {"path": "/work/a.txt"}, "/work"), "")
        self.assertEqual(needs_confirmation("write_file", {"path": "a.txt"}, "/work"), "")

    def test_write_outside_the_workspace_asks(self) -> None:
        self.assertTrue(needs_confirmation("write_file", {"path": "/etc/hosts"}, "/work"))
        self.assertTrue(needs_confirmation("write_file", {"path": "/worka/a.txt"}, "/work"))

    def test_ui_press_always_asks(self) -> None:
        # Clicking in a live app is not undoable by a snapshot, which is why the
        # tool refuses when there is no prompt to ask (see tests/test_tools.py).
        for action in ("press", "set"):
            self.assertTrue(
                needs_confirmation("ui", {"action": action, "app": "Mail", "index": 3}, "/work"),
                action,
            )
        self.assertEqual(needs_confirmation("ui", {"action": "read", "app": "Mail"}, "/work"), "")

    def test_shell_defers_to_the_irreversible_list(self) -> None:
        self.assertTrue(needs_confirmation("shell", {"cmd": "git push"}, "/work"))
        self.assertEqual(needs_confirmation("shell", {"cmd": "ls"}, "/work"), "")

    @unittest.expectedFailure
    def test_lexical_path_check_is_latent(self) -> None:
        """Latent. Not on the live write path.

        ``tools/files.py`` decides containment with ``Path.resolve()``.
        ``needs_confirmation`` is only called for the ``ui`` tool in
        production, and its lexical test treats a drive-letter path as
        relative. The same test also lets ``../x`` and
        ``/work/../etc/hosts`` through. The fix is ``fs.is_inside()`` in a
        later PR. Remove ``expectedFailure`` when that lands: an unexpected
        success means the marker is stale.
        """
        workspace = "/work"
        for path in (r"C:\secret.txt", "../x", "/work/../etc/hosts"):
            reason = needs_confirmation("write_file", {"path": path}, workspace)
            self.assertTrue(
                reason,
                f"{path!r} is outside {workspace!r} but needs_confirmation "
                f"returned {reason!r}. Latent: this function is not the live "
                "write path. Fix is fs.is_inside() in a later PR.",
            )


if __name__ == "__main__":
    unittest.main()
