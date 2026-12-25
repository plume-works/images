import pytest
from support import diagnose, live


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item, call):
    report = yield
    if report.failed:
        report.sections += [(f'container {c.name}', diagnose(c)) for c in list(live.values())]
    return report
