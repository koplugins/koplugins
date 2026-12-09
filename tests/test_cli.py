from kop.__main__ import build_parser


def commands() -> set[str]:
    sub = next(a for a in build_parser()._actions if a.dest == "command")
    return set(sub.choices)


def test_crawl_command_exists():
    assert "crawl" in commands()


def test_hosting_command_exists():
    assert "hosting" in commands()


def test_releases_command_exists():
    assert "releases" in commands()


def test_reviews_command_exists():
    assert "reviews" in commands()


def test_check_content_command_exists():
    assert "check-content" in commands()


def test_dev_command_exists():
    assert "dev" in commands()


def test_update_and_check_site_commands_exist():
    assert {"update", "check-site"} <= commands()


def test_weekly_commands_exist():
    assert {"queue", "factsheet", "notices", "publish"} <= commands()


def test_backup_command_exists():
    assert "backup" in commands()
