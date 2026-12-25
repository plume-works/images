# A stand-in for what coder_agent.init_script starts, run inside the workspace. It records what the agent would see,
# makes the repository to clone, then runs the template's startup script as Coder does.
import json
import os
import pwd
import shlex
import signal
import subprocess
from pathlib import Path

HOME = Path('/home/dev')
STARTUP = Path('/etc/coder/startup.py')


def git(origin: str, *args: str) -> None:
    subprocess.run(['git', '-C', origin, *args], check=True)


def main() -> None:
    choices = json.loads(Path('/etc/coder/agent-init.json').read_text())
    os.environ.update(choices['environment'])
    saw = {
        'user': pwd.getpwuid(os.getuid()).pw_name,
        'token': Path(os.environ['CODER_AGENT_TOKEN_FILE']).read_text().strip(),
        'path': os.environ['PATH'],
    }
    (HOME / 'agent-saw').write_text(json.dumps(saw))

    origin = choices['environment']['REPO_URL']
    git(origin, 'init', '-q')
    git(origin, 'add', '-A')
    identity = ('-c', 'user.name=image-test', '-c', 'user.email=image-test@example.com')
    git(origin, *identity, 'commit', '-q', '--allow-empty', '-m', 'init')

    # Coder takes the shebang's words, then adds -c and the script's text.
    script = STARTUP.read_text()
    command = [*shlex.split(script.splitlines()[0].removeprefix('#!')), '-c', script]
    with (HOME / 'startup-log').open('w') as log:
        done = subprocess.run(
            command, check=False, cwd=choices['start_dir'], stdin=subprocess.DEVNULL, stdout=log, stderr=log
        )
    (HOME / 'startup-status').write_text(str(done.returncode))
    signal.pause()


if __name__ == '__main__':
    main()
