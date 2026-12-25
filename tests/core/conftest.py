import pytest
from pytest_bdd import given
from support import container, image


@pytest.fixture(scope='session')
def ref():
    return image('core')


@given('a container of the core image', target_fixture='core')
def core(ref):
    with container(ref, command=('sleep', 'infinity')) as made:
        made.start()
        yield made
