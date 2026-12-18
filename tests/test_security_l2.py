from SAFETY.security import validate_bash_command


def test_blocks_l2_destructive_commands(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    bad = [
        "rm -rf /tmp/x",
        "mkfs.ext4 /dev/sda1",
        "dd if=/dev/zero of=/dev/sda",
        "shutdown now",
        "reboot",
        "wipefs -a /dev/sda",
    ]
    for cmd in bad:
        ok, reason = validate_bash_command(cmd, root)
        assert not ok, (cmd, reason)
        assert reason  # blocked with a reason


def test_allows_normal_commands(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    (root / "main.py").write_text("print('hi')\n")
    ok_cases = [
        "ls",
        "cat main.py",
        "python main.py",
    ]
    for cmd in ok_cases:
        ok, reason = validate_bash_command(cmd, root)
        assert ok, (cmd, reason)
