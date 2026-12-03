#!/usr/bin/env python3
"""Local SANDIG commands. Run from any directory; no secrets are printed."""

import argparse
import base64
import json
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]


def read_env(path):
    """Read the single-line dotenv values used by the local setup files."""
    result = {}
    if path.exists():
        for number, line in enumerate(path.read_text(encoding='utf-8-sig').splitlines(), 1):
            match = re.match(r'^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$', line)
            if not match:
                continue
            key, value = match.groups()
            if value.startswith(('"', "'")):
                quote = value[0]
                quoted = re.fullmatch(r'(["\'])((?:\\.|[^\\])*?)\1\s*(?:#.*)?', value)
                if not quoted:
                    raise RuntimeError(f'{path.name} line {number} needs a complete, single-line quoted value.')
                value = quoted.group(2)
                escapes = {'\\': '\\', "'": "'"} if quote == "'" else {
                    '\\': '\\', '"': '"', "'": "'", '$': '$', 'n': '\n', 'r': '\r', 't': '\t',
                }
                value = re.sub(r'\\(.)', lambda m: escapes.get(m[1], m[0]), value)
            else:
                value = re.split(r'\s+#', value, maxsplit=1)[0].strip()
                if value.startswith('#'):
                    value = ''
            result[key] = value
    return result


def environment():
    env = os.environ.copy()
    env.update(read_env(ROOT / '.env'))
    env['PYTHONPATH'] = str(ROOT / 'backend')
    return env


def php_environment():
    env = environment()
    # Let Laravel's own dotenv parser read its settings and interpolation. An
    # unrelated APP_KEY/DB_CONNECTION in the invoking shell must not override it.
    for key in read_env(ROOT / 'main/.env'):
        if not key.startswith('SANDIG_'):
            env.pop(key, None)
    return env


def python_path():
    path = ROOT / '.venv' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    if not path.is_file():
        raise RuntimeError('Run python scripts/setup.py first; the project virtual environment is missing.')
    return str(path)


def program(name):
    found = shutil.which(name)
    if not found:
        raise RuntimeError(f'{name} is not on PATH. Install the prerequisite and reopen your terminal.')
    return found


def run(args, cwd=ROOT, env=None, check=True):
    command = list(map(str, args))
    if os.name == 'nt' and command[0].lower().endswith(('.cmd', '.bat')):
        command = ['cmd.exe', '/d', '/c', *command]
    return subprocess.run(command, cwd=cwd, env=environment() if env is None else env, check=check)


def runtime_version(executable, kind):
    command = [executable, '-r', 'echo PHP_VERSION;'] if kind == 'PHP' else (
        [executable, '-c', 'import platform; print(platform.python_version())'] if kind == 'Python'
        else [executable, '--version'])
    output = subprocess.check_output(command, text=True, stderr=subprocess.STDOUT, timeout=15).strip()
    match = re.search(r'^v?(\d+)\.(\d+)\.(\d+)[\w.+-]*$', output, re.MULTILINE)
    if not match:
        raise RuntimeError(f'Could not determine the installed {kind} version.')
    version = tuple(map(int, match.groups()))
    valid = {'PHP': version >= (8, 4, 1), 'Python': (3, 11) <= version[:2] <= (3, 13),
             'Node': (version[0] == 20 and version >= (20, 19, 0)) or version >= (22, 12, 0)}[kind]
    if not valid:
        requirements = {'PHP': 'PHP 8.4.1+ (8.5 tested)', 'Python': 'Python 3.11-3.13 (3.12 tested)',
                        'Node': 'Node 20.19+ in the 20.x series or Node 22.12+ (24 tested)'}
        raise RuntimeError(f'{kind} {".".join(map(str, version))} is unsupported. Install {requirements[kind]}.')
    return '.'.join(map(str, version))


def app_key_valid(value):
    if not value:
        return False
    try:
        return len(base64.b64decode(value[7:], validate=True)) == 32 if value.startswith('base64:') else len(value.encode()) == 32
    except (ValueError, TypeError):
        return False


def configured_path(env, key, default):
    path = Path(env.get(key) or default).expanduser()
    return path if path.is_absolute() else ROOT / path


def ollama_url(env=None):
    value = (environment() if env is None else env).get('SANDIG_OLLAMA_URL') or 'http://127.0.0.1:11434'
    parsed = urllib.parse.urlsplit(value)
    if (parsed.scheme != 'http' or parsed.hostname not in {'127.0.0.1', 'localhost', '::1'}
            or parsed.username or parsed.password or parsed.path not in {'', '/'} or parsed.query or parsed.fragment):
        raise RuntimeError('SANDIG_OLLAMA_URL must use loopback HTTP, such as http://127.0.0.1:11434.')
    return value.rstrip('/')


def json_request(url, data=None, timeout=10):
    body = None if data is None else json.dumps(data).encode('utf-8')
    request = urllib.request.Request(url, data=body, headers={'Content-Type': 'application/json'})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=timeout) as response:
        return json.load(response)


def index():
    return run([python_path(), '-m', 'sandig.rag_local', 'ingest'], check=False).returncode


def doctor():
    env = environment()
    failed = False
    for name in ['php', 'composer', 'node', 'npm']:
        available = bool(shutil.which(name))
        print(f'{"OK" if available else "MISSING"}: {name}')
        failed |= not available
    for name, kind in [('php', 'PHP'), ('node', 'Node')]:
        if shutil.which(name):
            try:
                print(f'OK: {kind} {runtime_version(program(name), kind)}')
            except (OSError, RuntimeError, subprocess.SubprocessError) as error:
                print(f'FAILED: {error}')
                failed = True
    for label, path in [
        ('Laravel dependencies', ROOT / 'main/vendor/autoload.php'),
        ('Built frontend', ROOT / 'main/public/build/manifest.json'),
        ('Private source manifest', configured_path(env, 'SANDIG_KNOWLEDGE_MANIFEST', 'backend/data/source-downloads/manifest.json')),
    ]:
        exists = path.is_file()
        print(f'{"OK" if exists else "MISSING"}: {label}')
        failed |= not exists
    php_env = read_env(ROOT / 'main/.env')
    token_matches = bool(env.get('SANDIG_SERVICE_TOKEN')) and env['SANDIG_SERVICE_TOKEN'] == php_env.get('SANDIG_SERVICE_TOKEN')
    print(f'{"OK" if token_matches else "MISSING/MISMATCH"}: shared service token')
    failed |= not token_matches
    key_valid = app_key_valid(php_env.get('APP_KEY'))
    print(f'{"OK" if key_valid else "MISSING/INVALID"}: Laravel application key')
    failed |= not key_valid
    cached_config = ROOT / 'main/bootstrap/cache/config.php'
    if cached_config.is_file():
        print('CHECK: Cached Laravel configuration may override setup. Run php artisan config:clear in main/.')
        failed = True
    if shutil.which('composer') and (ROOT / 'main/vendor/autoload.php').is_file():
        result = run([program('composer'), 'check-platform-reqs', '--no-dev'], ROOT / 'main', env=php_environment(), check=False)
        failed |= result.returncode != 0
    try:
        model_data = json_request(ollama_url(env) + '/api/tags')
        if not isinstance(model_data, dict):
            raise ValueError('Invalid model list.')
        installed = {item['name'] for item in model_data.get('models', [])}
        for model in [env.get('SANDIG_CHAT_MODEL', 'qwen2.5:3b'), env.get('SANDIG_EMBEDDING_MODEL', 'qwen3-embedding:0.6b')]:
            found = model in installed or model + ':latest' in installed
            print(f'{"OK" if found else "MISSING"}: Ollama model {model}')
            failed |= not found
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, urllib.error.URLError):
        print('UNAVAILABLE: Ollama. Open the Ollama app or run ollama serve.')
        failed = True
    try:
        print(f'OK: project Python {runtime_version(python_path(), "Python")}')
        dependencies = subprocess.run([python_path(), '-c', 'import fastapi, uvicorn, chromadb, pypdf, openpyxl, filelock, dotenv'],
                                      env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        print(f'{"OK" if dependencies.returncode == 0 else "MISSING/INCOMPATIBLE"}: Python app dependencies')
        failed |= dependencies.returncode != 0
        result = run([python_path(), '-m', 'sandig.rag_local', 'status'], check=False)
        failed |= result.returncode != 0
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        print(str(error))
        failed = True
    print('Local checks passed. Start SANDIG and verify a cited answer before presenting.' if not failed else 'Resolve the items above before the live demo.')
    return 1 if failed else 0


def stop_children(children):
    """Stop process groups too, including artisan's PHP server subprocess."""
    for child in children:
        try:
            if os.name == 'nt':
                if child.poll() is None:
                    # Stop the tree while its parent still exists; killing only
                    # artisan can leave php -S bound to the port on Windows.
                    subprocess.run(['taskkill', '/PID', str(child.pid), '/T', '/F'],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
            else:
                os.killpg(child.pid, signal.SIGTERM)
        except (OSError, ProcessLookupError):
            pass
    deadline = time.monotonic() + 8
    for child in children:
        try:
            child.wait(timeout=max(0, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            if os.name == 'nt':
                subprocess.run(['taskkill', '/PID', str(child.pid), '/T', '/F'],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
            else:
                try:
                    os.killpg(child.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            if child.poll() is None:
                child.kill()
            child.wait()
    if os.name != 'nt':
        # A wrapper may exit before its descendants. Reap any group left behind.
        for child in children:
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass


def wait_for_servers(children):
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        if any(child.poll() is not None for child in children):
            raise RuntimeError('A local server stopped during startup. Review its error above.')
        try:
            if json_request('http://127.0.0.1:8001/api/v1/health', timeout=1) != {'status': 'ok'}:
                raise ValueError('Unexpected backend health response.')
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open('http://127.0.0.1:8000/up', timeout=1) as response:
                if response.status == 200:
                    return
        except (OSError, ValueError, urllib.error.URLError):
            pass
        time.sleep(.2)
    raise RuntimeError('Local services did not become healthy within 45 seconds. Review their errors above.')


def start():
    env = environment()
    php_env = read_env(ROOT / 'main/.env')
    if not env.get('SANDIG_SERVICE_TOKEN') or env['SANDIG_SERVICE_TOKEN'] != php_env.get('SANDIG_SERVICE_TOKEN'):
        raise RuntimeError('The shared service token is missing or differs between the env files. Run python scripts/setup.py.')
    if not app_key_valid(php_env.get('APP_KEY')):
        raise RuntimeError('The Laravel application key is missing or invalid. Run python scripts/setup.py.')
    if not (ROOT / 'main/vendor/autoload.php').is_file():
        raise RuntimeError('Laravel dependencies are missing. Run python scripts/setup.py.')
    if (ROOT / 'main/bootstrap/cache/config.php').is_file():
        raise RuntimeError('Clear cached Laravel settings first: run php artisan config:clear in main/.')
    if not (ROOT / 'main/public/build/manifest.json').exists():
        raise RuntimeError('Frontend build missing. Run npm ci --ignore-scripts and npm run build in main/.')
    for port in [8000, 8001]:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            if os.name != 'nt':
                probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                probe.bind(('127.0.0.1', port))
            except OSError:
                raise RuntimeError(f'Port {port} is already in use. Stop the existing server before starting SANDIG.') from None
    runtime_version(program('php'), 'PHP')
    runtime_version(python_path(), 'Python')
    commands = [
        ([python_path(), '-m', 'uvicorn', 'sandig.llm_rag_api:create_app', '--factory', '--host', '127.0.0.1', '--port', '8001'], ROOT, env),
        ([program('php'), 'artisan', 'serve', '--host=127.0.0.1', '--port=8000', '--tries=1', '--no-reload'], ROOT / 'main', php_environment()),
    ]
    children = []
    previous_handlers = {}
    def stop_requested(_signal, _frame):
        raise KeyboardInterrupt
    try:
        for stop_signal in [signal.SIGTERM] + ([signal.SIGHUP] if hasattr(signal, 'SIGHUP') else []):
            previous_handlers[stop_signal] = signal.signal(stop_signal, stop_requested)
        group = {'creationflags': subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == 'nt' else {'start_new_session': True}
        for args, directory, child_env in commands:
            children.append(subprocess.Popen(args, cwd=directory, env=child_env, **group))
        print('Starting local services ...', flush=True)
        wait_for_servers(children)
        print('\nSANDIG: http://127.0.0.1:8000\nKeep this terminal open. Press Ctrl+C to stop both servers.\n', flush=True)
        while all(child.poll() is None for child in children):
            time.sleep(.5)
        codes = [child.returncode for child in children if child.returncode is not None]
        return next((code for code in codes if code), 1)
    except KeyboardInterrupt:
        return 0
    finally:
        try:
            stop_children(children)
        finally:
            for stop_signal, previous in previous_handlers.items():
                signal.signal(stop_signal, previous)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['start', 'index', 'doctor'])
    args = parser.parse_args()
    try:
        return {'start': start, 'index': index, 'doctor': doctor}[args.command]()
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        print(f'SANDIG: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
