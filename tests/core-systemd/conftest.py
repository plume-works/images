import pytest
from pytest_bdd import given
from support import booted, image


@pytest.fixture(scope='session')
def ref():
    return image('core-systemd')


@given('a freshly booted system', target_fixture='system')
def fresh_system(ref):
    with booted(ref) as made:
        yield made
