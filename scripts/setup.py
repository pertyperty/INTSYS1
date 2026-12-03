#!/usr/bin/env python3
"""Set up the local app and its private RAG index without committing credentials."""

import argparse
import json
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import venv

from sandig import (ROOT, app_key_valid, configured_path, environment, json_request,
                    ollama_url, php_environment, program, python_path, read_env, run, runtime_version)


def update_env(path, values):
    lines = path.read_text(encoding='utf-8-sig').splitlines() if path.exists() else []
    remaining = dict(values)
    output = []
    def assignment(key, value):
        value = str(value)
        if '\n' in value or '\r' in value or '\x00' in value:
            raise RuntimeError(f'{key} must be a single-line value.')
        if re.fullmatch(r'[A-Za-z0-9_./:@+=~-]*', value) is None:
            value = ('\'' + value + '\'') if "'" not in value else ('"' + value.replace('\\', '\\\\').replace('"', '\\"').replace('$', '\\$') + '"')
        return f'{key}={value}'
    for line in lines:
        match = re.match(r'^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=', line)
        key = match[1] if match else None
        if key in values:
            if key in remaining:
                output.append(assignment(key, remaining.pop(key)))
        else:
            output.append(line)
    output.extend(assignment(key, value) for key, value in remaining.items())
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', newline='\n', dir=path.parent,
                                         prefix=path.name + '.', delete=False) as handle:
            temporary = Path(handle.name)
            handle.write('\n'.join(output) + '\n')
        if path.exists():
            temporary.chmod(path.stat().st_mode & 0o777)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def pull_model(model, base_url):
    request = urllib.request.Request(base_url + '/api/pull',
        data=json.dumps({'model': model, 'stream': True}).encode(),
        headers={'Content-Type': 'application/json'})
    previous = None
    complete = False
    print(f'Preparing local model {model} ...', flush=True)
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=1200) as response:
        for line in response:
            event = json.loads(line)
            if event.get('error'):
                raise RuntimeError(event['error'])
            complete = event.get('status') == 'success'
            total = event.get('total', 0)
            percentage = int(event.get('completed', 0) * 10 / total) * 10 if total else None
            marker = (event.get('status'), percentage)
            if marker != previous:
                print(f"  {event.get('status', '')}" + (f' {percentage}%' if percentage is not None else ''), flush=True)
                previous = marker
    if not complete:
        raise RuntimeError(f'The download of {model} ended before completion. Rerun setup to resume it.')


def setup(skip_models=False):
    runtime_version(sys.executable, 'Python')
    php = program('php')
    composer = program('composer')
    npm = program('npm')
    runtime_version(php, 'PHP')
    runtime_version(program('node'), 'Node')
    if not (ROOT / '.venv').exists():
        print('Creating the project Python environment ...', flush=True)
        venv.EnvBuilder(with_pip=True).create(ROOT / '.venv')
    runtime_version(python_path(), 'Python')
    run([python_path(), '-m', 'pip', 'install', '-r', ROOT / 'backend/requirements-rag.txt'])
    for destination, example in [(ROOT / '.env', ROOT / '.env.example'), (ROOT / 'main/.env', ROOT / 'main/.env.example')]:
        if not destination.exists():
            shutil.copy2(example, destination)
            destination.chmod(0o600)
    current = read_env(ROOT / '.env')
    php_settings = read_env(ROOT / 'main/.env')
    token = current.get('SANDIG_SERVICE_TOKEN') or php_settings.get('SANDIG_SERVICE_TOKEN') or secrets.token_hex(32)
    updates = {'SANDIG_SERVICE_TOKEN': token}
    if (current.get('SANDIG_KNOWLEDGE_MANIFEST') == 'backend/source-downloads/manifest.json'
            and not (ROOT / 'backend/source-downloads/manifest.json').is_file()
            and (ROOT / 'backend/data/source-downloads/manifest.json').is_file()):
        updates['SANDIG_KNOWLEDGE_MANIFEST'] = 'backend/data/source-downloads/manifest.json'
    update_env(ROOT / '.env', updates)
    db_path = ROOT / 'main/database/database.sqlite'
    db_path.touch(exist_ok=True)
    update_env(ROOT / 'main/.env', {
        'APP_NAME': 'SANDIG', 'APP_DEBUG': 'false', 'APP_URL': 'http://127.0.0.1:8000',
        'SANDIG_SERVICE_TOKEN': token, 'DB_CONNECTION': 'sqlite',
        'DB_DATABASE': db_path.as_posix(), 'SESSION_DRIVER': 'file',
        'CACHE_STORE': 'file', 'QUEUE_CONNECTION': 'sync',
    })
    php_env = php_environment()
    run([composer, 'install', '--no-interaction', '--prefer-dist'], ROOT / 'main', env=php_env)
    run([php, 'artisan', 'config:clear', '--no-interaction'], ROOT / 'main', env=php_env)
    if not php_settings.get('APP_KEY'):
        run([php, 'artisan', 'key:generate', '--no-interaction'], ROOT / 'main', env=php_env)
    elif not app_key_valid(php_settings['APP_KEY']):
        raise RuntimeError('main/.env has an invalid APP_KEY. Correct it before rerunning setup; existing encrypted sessions need their original key.')
    run([php, 'artisan', 'migrate', '--force', '--no-interaction'], ROOT / 'main', env=php_env)
    run([npm, 'ci', '--ignore-scripts'], ROOT / 'main')
    run([npm, 'run', 'build'], ROOT / 'main')
    if skip_models:
        print('App installed. Models and index were skipped; run setup again without --skip-models before the demo.')
        return 0
    env = environment()
    base_url = ollama_url(env)
    try:
        json_request(base_url + '/api/tags')
    except OSError as error:
        raise RuntimeError('App installed. Open the Ollama app (or run ollama serve), then rerun setup.') from error
    for model in [env.get('SANDIG_EMBEDDING_MODEL', 'qwen3-embedding:0.6b'), env.get('SANDIG_CHAT_MODEL', 'qwen2.5:3b')]:
        pull_model(model, base_url)
    manifest = configured_path(env, 'SANDIG_KNOWLEDGE_MANIFEST', 'backend/data/source-downloads/manifest.json')
    if not manifest.is_file():
        raise RuntimeError('Knowledge manifest missing. Restore backend/data/source-downloads/ from the repository or correct SANDIG_KNOWLEDGE_MANIFEST, then rerun setup.')
    run([python_path(), '-m', 'sandig.rag_local', 'ingest'])
    print('\nSetup complete. Run: python scripts/sandig.py doctor\nThen: python scripts/sandig.py start')
    return 0


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--skip-models', action='store_true', help='Install app dependencies only; do not pull models or build the index.')
    args = parser.parse_args()
    try:
        raise SystemExit(setup(args.skip_models))
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        print(f'Setup stopped: {error}', file=sys.stderr)
        raise SystemExit(1)
