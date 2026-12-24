import pytest
from support import live


def diagnose(container) -> str:
    if container.run('true', check=False).returncode:
        return 'not running'
    commands = (
        ('systemctl', '--failed', '--no-pager'),
        *container.diagnostics,
        ('journalctl', '-b', '--no-pager', '-n', '50'),
    )
    return '\n'.join(f'$ {" ".join(command)}\n{container.says(*command)}' for command in commands)


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item, call):
    report = yield
    if report.failed:
        report.sections += [(f'container {c.name}', diagnose(c)) for c in list(live.values())]
    return report
