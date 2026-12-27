import io
import json
import tarfile
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
from pathlib import Path

import pytest
from pytest_bdd import given, parsers, then
from support import SYSTEM, Container, container, eventually, image, mise_toml, sh, start_hook

ORIGIN = '/home/dev/origin'
REPO = '/home/dev/repo'
TOKEN = 'image-test-agent-token'
VARIABLE = 'image-test-imported'
PASSWORD = 'image-test-password'
OAUTH_TOKEN = 'not-a-token'

# Where the startup script is started. Python's own subprocess module must win over the one here.
START_DIR = '/home/dev/start-dir'
SHADOW_MARK = '/home/dev/shadow-ran'
SHADOW = f"open('{SHADOW_MARK}', 'w').close()\n"

STARTUP = Path(__file__).parents[2] / 'templates/coder/startup.py'

AGENT_INIT = Path(__file__).with_name('agent_init.py')
# coder-agent.service runs what Coder uploads with sh.
AGENT_INIT_SH = 'exec /usr/bin/python3 /etc/coder/agent-init.py\n'

# The repository enables one plugin, and leaves one off, from a marketplace it declares and holds itself, so no
# network is needed. Its path, with no ./ and with a space, must still be read as the repository's directory.
MARKET = 'my market'
PLUGIN = 'wanted@test-market'
PLUGIN_MANIFEST = f'{MARKET}/wanted/.claude-plugin/plugin.json'
REPO_SETTINGS = {
    'extraKnownMarketplaces': {'test-market': {'source': {'source': 'directory', 'path': MARKET}}},
    'enabledPlugins': {PLUGIN: True, 'off@test-market': False},
}
REPO_FILES = {
    f'{MARKET}/.claude-plugin/marketplace.json': json.dumps(
        {
            'name': 'test-market',
            'owner': {'name': 'image-test'},
            'plugins': [{'name': 'wanted', 'source': './wanted'}, {'name': 'off', 'source': './wanted'}],
        }
    ),
    PLUGIN_MANIFEST: json.dumps({'name': 'wanted', 'version': '1.0.0'}),
}

DIAGNOSTICS = (
    (
        *('runuser', '-u', 'dev', '--', 'env', 'XDG_RUNTIME_DIR=/run/user/1000'),
        *('systemctl', '--user', 'status', '--no-pager', 'agent-services.target', 'opencode.service'),
        *('claude-default-settings.service', 'claude-pre-approval.service', 'repo-update.service'),
        *('claude-remote-control.service', 'repo-update.timer'),
    ),
    ('cat', '/home/dev/startup-log'),
)


def upload(target: Container, directory: str, files: dict[str, str], uid: int, mode: int, links=None) -> None:
    """Put files in a container as a tar stream, so that owner and mode are not this machine's."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode='w') as tar:

        def add(info: tarfile.TarInfo, content: bytes = b'') -> None:
            info.uid = info.gid = uid
            info.size = len(content)
            tar.addfile(info, io.BytesIO(content))

        parents = {str(p) for name in (*files, *(links or {})) for p in Path(name).parents} - {'.'}
        for parent in sorted(parents):
            info = tarfile.TarInfo(parent)
            info.type, info.mode = tarfile.DIRTYPE, 0o755
            add(info)
        for name, content in files.items():
            info = tarfile.TarInfo(name)
            info.mode = mode
            add(info, content.encode())
        for name, to in (links or {}).items():
            info = tarfile.TarInfo(name)
            info.type, info.linkname = tarfile.SYMTYPE, to
            add(info)
    sh('docker', 'cp', '-a', '-', f'{target.name}:{directory}', input=buffer.getvalue().decode('ascii'))


@dataclass(frozen=True)
class Workspace:
    system: Container
    # What its home held before it first started: files by path, and links by path to their targets.
    files: dict[str, str] = field(default_factory=dict)
    links: dict[str, str] = field(default_factory=dict)
    origin: str = ORIGIN
    repo: str = REPO
    token: str = TOKEN
    plugin: str = PLUGIN
    start_dir: str = START_DIR
    shadow_mark: str = SHADOW_MARK
    plugin_manifest: str = f'{REPO}/{PLUGIN_MANIFEST}'

    @property
    def dev(self) -> Container:
        return self.system.dev

    def user_unit(self, unit: str, prop: str) -> str:
        return self.dev.out('systemctl', '--user', 'show', '-p', prop, '--value', unit)

    def user_active(self, unit: str) -> bool:
        return self.dev.ok('systemctl', '--user', 'is-active', '--quiet', unit)

    def user_failed(self, unit: str) -> bool:
        return self.dev.ok('systemctl', '--user', 'is-failed', '--quiet', unit)

    def assert_succeeded(self, unit: str) -> None:
        # A unit that never ran would report success too.
        assert self.user_unit(unit, 'ExecMainStartTimestamp')
        assert self.user_unit(unit, 'Result') == 'success', self.journal(unit)

    def journal(self, unit: str) -> str:
        return self.dev.out('journalctl', '--user', '-u', unit, '--no-pager', '-q', '-o', 'cat')

    def environment(self) -> dict[str, str]:
        """What the Coder agent handed over to dev's services."""
        lines = self.dev.out('systemctl', '--user', 'show-environment').splitlines()
        return dict(line.split('=', 1) for line in lines if '=' in line)

    def startup(self) -> tuple[int, str]:
        """The exit status and the output of the template's startup script."""
        return int(self.dev.out('cat', '/home/dev/startup-status')), self.dev.out('cat', '/home/dev/startup-log')

    def json(self, path: str) -> dict:
        return json.loads(self.dev.out('cat', f'/home/dev/{path}'))

    def installed_plugins(self) -> dict:
        return self.json('.claude/plugins/installed_plugins.json')['plugins']

    def opencode_pid(self) -> str | None:
        """The OpenCode server's PID, when it is the live process in the pane of tmux socket opencode, and still in
        opencode.service (so systemd supervises and stops it)."""
        pane = ('tmux', '-L', 'opencode', 'display-message', '-p', '-t', 'opencode', '#{pane_dead} #{pane_pid}')
        dead, _, pid = self.dev.out(*pane, check=False).partition(' ')
        if dead != '0':
            return None
        command = self.dev.out('cat', f'/proc/{pid}/cmdline', check=False).replace('\0', ' ')
        cgroup = self.dev.out('cat', f'/proc/{pid}/cgroup', check=False)
        return pid if 'opencode serve' in command and cgroup.endswith('/opencode.service') else None

    def opencode_answers(self) -> bool:
        return self.dev.ok('curl', '-fsS', '-u', f'opencode:{PASSWORD}', 'http://127.0.0.1:4096/api/info')

    def remote_control_asked_for_sign_in(self) -> bool:
        # Its error reaches the journal only as its pane's last screen, which run-in-tmux reads from its tmux.
        return 'You must be logged in to use Remote Control' in self.journal('claude-remote-control.service')

    def stop_services(self) -> None:
        self.dev.run('systemctl', '--user', 'stop', 'agent-services.target')
        # That waits for the target alone, not for the services that stop with it.
        jobs = ('systemctl', '--user', 'list-jobs', '--no-legend')
        eventually(60, lambda: not self.dev.out(*jobs), 'the agent services have stopped')

    def has_tmux(self, socket: str) -> bool:
        return self.dev.ok('tmux', '-L', socket, 'list-sessions')


@contextmanager
def handed_over(
    ref: str,
    *,
    approve: bool = True,
    plugins: bool = True,
    settings: dict = REPO_SETTINGS,
    tools: str | None = None,
    hook: str | None = None,
    branch: str = '',
    dotfiles: bool = False,
    secrets: dict[str, str] | None = None,
) -> Iterator[Workspace]:
    # What stands for the template's agent variables and for Coder user secrets. CLAUDE_CODE_OAUTH_TOKEN is a secret a
    # user may well define for terminal use, and it would stop remote control.
    environment = {
        'REPO_URL': ORIGIN,
        'REPO_BRANCH': branch,
        'REPO_DIR': REPO,
        'CLAUDE_PREAPPROVE_REMOTE_CONTROL': str(approve).lower(),
        'CLAUDE_PREAPPROVE_TRUST_WORKSPACE': str(approve).lower(),
        'CLAUDE_INSTALL_REPO_PLUGINS': str(plugins).lower(),
        'IMAGE_TEST_VAR': VARIABLE,
        'OPENCODE_PASSWORD': PASSWORD,
        'CLAUDE_CODE_OAUTH_TOKEN': OAUTH_TOKEN,
    } | (secrets or {})
    mise = (mise_toml(tools) if tools else '') + (start_hook(hook) if hook else '')
    repo = REPO_FILES | {'.claude/settings.json': json.dumps(settings)} | ({'mise.toml': mise} if mise else {})
    home = {f'origin/{name}': content for name, content in repo.items()}
    home['start-dir/subprocess.py'] = SHADOW
    links = {}
    if dotfiles:
        # Claude's files link into a dotfiles checkout, and must stay links. The checkout tracks no settings.json, so
        # that link dangles.
        home['dotfiles/claude.json'] = '{"mine": "kept"}'
        links = {'.claude.json': 'dotfiles/claude.json', '.claude/settings.json': '../dotfiles/settings.json'}
    with container(ref, *SYSTEM, diagnostics=DIAGNOSTICS) as system:
        upload(system, '/home/dev', home, uid=1000, mode=0o644, links=links)
        coder = {
            'agent-init.sh': AGENT_INIT_SH,
            'agent-init.py': AGENT_INIT.read_text(),
            'agent-init.json': json.dumps({'environment': environment, 'start_dir': START_DIR}),
            'startup.py': STARTUP.read_text(),
        }
        upload(system, '/etc/coder', coder, uid=0, mode=0o755)
        upload(system, '/etc/coder', {'agent-token': f'{TOKEN}\n'}, uid=1000, mode=0o600)
        system.start()
        system.wait_until_booted()
        eventually(
            90, lambda: system.ok('test', '-s', '/home/dev/startup-status'), "the template's startup script has ended"
        )
        yield Workspace(system, files=home, links=links)


@pytest.fixture(scope='session')
def ref():
    return image('coder-template')


@pytest.fixture(scope='module')
def shared_workspace(ref):
    with handed_over(ref, tools='1.7.1', dotfiles=True) as made:
        yield made


@given('a workspace handed over to its agent services', target_fixture='workspace')
def observed_workspace(shared_workspace):
    return shared_workspace


@pytest.fixture
def hand_over(ref):
    """Makes workspaces of a scenario's own, which it may change or which differ from the shared one."""
    with ExitStack() as stack:
        yield lambda **choices: stack.enter_context(handed_over(ref, **choices))


@pytest.fixture
def repo_settings():
    return REPO_SETTINGS


@given('a workspace of its own handed over to its agent services', target_fixture='workspace')
def own_workspace(hand_over):
    return hand_over()


@given('its template chose to pre-approve remote control and to trust the workspace')
def pre_approval_on(workspace):
    environment = workspace.environment()
    assert environment['CLAUDE_PREAPPROVE_REMOTE_CONTROL'] == 'true'
    assert environment['CLAUDE_PREAPPROVE_TRUST_WORKSPACE'] == 'true'


@given("its template chose to install the repository's plugins")
def plugins_on(workspace):
    assert workspace.environment()['CLAUDE_INSTALL_REPO_PLUGINS'] == 'true'


@given('its repository enables one plugin and leaves another off')
def repository_plugins(workspace):
    settings = json.loads(workspace.files['origin/.claude/settings.json'])
    assert settings['enabledPlugins'] == {workspace.plugin: True, 'off@test-market': False}


@given(parsers.parse('its repository asks for jq {version} in its mise.toml'))
def repository_tools(workspace, version):
    assert workspace.files['origin/mise.toml'] == mise_toml(version)


@given('nobody has signed in to Claude')
def signed_out(workspace):
    assert '"loggedIn": false' in workspace.dev.says('claude', 'auth', 'status')


@then('the agent services are started')
@then('the agent services are still started')
def target_active(workspace):
    assert workspace.user_active('agent-services.target')


@given('the startup script succeeded')
@then('the startup script succeeded')
def startup_succeeded(workspace):
    status, log = workspace.startup()
    assert status == 0, log


@then(parsers.parse('the startup script failed, saying "{reason}"'))
def startup_failed(workspace, reason):
    status, log = workspace.startup()
    assert status, log
    assert reason in log


def has_jq(workspace, version) -> bool:
    return workspace.dev.ok('mise', 'where', f'jq@{version}')


@given(parsers.parse('jq {version} is not installed'))
def jq_missing(workspace, version):
    assert not has_jq(workspace, version)


@then(parsers.parse('jq {version} is installed'))
def jq_installed(workspace, version):
    assert has_jq(workspace, version)


@given(parsers.parse("version {version} of the repository's plugin is installed"))
@then(parsers.parse("version {version} of the repository's plugin is installed"))
def version_installed(workspace, version):
    assert workspace.installed_plugins()[workspace.plugin][0]['version'] == version
