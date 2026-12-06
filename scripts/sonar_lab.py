"""Configuration et preuves SonarQube du lab. Aucun secret n'est enregistré dans le dépôt."""
from pathlib import Path
import argparse
import base64
import ctypes
from ctypes import wintypes
from datetime import date, timedelta
import json
import os
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

PROJECT = 'mon-app-qualite'


class Blob(ctypes.Structure):
    _fields_ = [('cbData', wintypes.DWORD), ('pbData', ctypes.POINTER(ctypes.c_ubyte))]


def protect(data, decrypt=False):
    if os.name != 'nt':
        raise RuntimeError('Le coffre DPAPI nécessite Windows.')
    source = ctypes.create_string_buffer(data)
    incoming = Blob(len(data), ctypes.cast(source, ctypes.POINTER(ctypes.c_ubyte)))
    outgoing = Blob()
    if decrypt:
        ok = ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(incoming), None, None, None, None, 0, ctypes.byref(outgoing))
    else:
        ok = ctypes.windll.crypt32.CryptProtectData(ctypes.byref(incoming), 'SonarQube Lab 7', None, None, None, 0, ctypes.byref(outgoing))
    if not ok:
        raise ctypes.WinError()
    try:
        return ctypes.string_at(outgoing.pbData, outgoing.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(outgoing.pbData)


def save_state(path, state):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(state).encode('utf-8')
    path.write_bytes(protect(payload) if path.suffix == '.dpapi' else payload)
    if os.name != 'nt':
        path.chmod(0o600)


def load_state(path):
    path = Path(path)
    payload = path.read_bytes()
    return json.loads(protect(payload, decrypt=True) if path.suffix == '.dpapi' else payload)


def api(host, endpoint, params=None, credentials=None, post=False):
    encoded = urllib.parse.urlencode(params or {}).encode('utf-8')
    url = host.rstrip('/') + '/api/' + endpoint
    if not post and encoded:
        url += '?' + encoded.decode('utf-8')
    headers = {}
    if credentials:
        user, password = credentials
        headers['Authorization'] = 'Basic ' + base64.b64encode((user + ':' + password).encode('utf-8')).decode('ascii')
    request = urllib.request.Request(url, data=encoded if post else None, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read()
        return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as error:
        # Les paramètres d'authentification ne sont jamais imprimés.
        message = error.read().decode('utf-8', errors='replace')
        raise RuntimeError(endpoint + ': HTTP ' + str(error.code) + ' ' + message) from None


def wait_ready(host, seconds):
    deadline = time.monotonic() + seconds
    last = 'indisponible'
    while time.monotonic() < deadline:
        try:
            status = api(host, 'system/status')
            last = status.get('status', 'inconnu')
            if last == 'UP':
                print('SonarQube UP — version ' + status.get('version', '?'), flush=True)
                return status
        except (OSError, RuntimeError):
            pass
        time.sleep(5)
    raise RuntimeError('SonarQube non disponible après attente ; dernier état : ' + last)


def configure_gate(host, credentials):
    name = 'Lab 7 - Couverture 80'
    existing = api(host, 'qualitygates/list', credentials=credentials)
    gate = next((g for g in existing.get('qualitygates', []) if g['name'] == name), None)
    if gate is None:
        gate = api(host, 'qualitygates/create', {'name': name}, credentials, post=True)
    details = api(host, 'qualitygates/show', {'name': name}, credentials)
    if not any(condition.get('metric') == 'coverage' for condition in details.get('conditions', [])):
        api(host, 'qualitygates/create_condition', {'gateName': name, 'metric': 'coverage', 'op': 'LT', 'error': '80'}, credentials, post=True)
    api(host, 'qualitygates/select', {'gateName': name, 'projectKey': PROJECT}, credentials, post=True)
    print('Quality Gate pédagogique assigné : couverture globale >= 80 %.', flush=True)


def configure_profile(host, credentials):
    name = 'Lab 7 Java'
    profiles = api(host, 'qualityprofiles/search', {'language': 'java'}, credentials)['profiles']
    profile = next((p for p in profiles if p['name'] == name), None)
    if profile is None:
        profile = api(host, 'qualityprofiles/create', {'language': 'java', 'name': name}, credentials, post=True)['profile']
        parent = next(p['name'] for p in profiles if p['isDefault'])
        api(host, 'qualityprofiles/change_parent', {'language': 'java', 'qualityProfile': name, 'parentQualityProfile': parent}, credentials, post=True)
    for rule in ['java:S1481', 'java:S106', 'java:S2068', 'java:S6437', 'java:S9344']:
        api(host, 'qualityprofiles/activate_rule', {'key': profile['key'], 'rule': rule}, credentials, post=True)
    api(host, 'qualityprofiles/add_project', {'language': 'java', 'qualityProfile': name, 'project': PROJECT}, credentials, post=True)
    print('Profil Lab 7 Java assigné : variables inutilisées, sorties console, identifiants en clair et masque nul.', flush=True)


def bootstrap(args):
    wait_ready(args.host, args.timeout)
    path = Path(args.state)
    if path.exists():
        state = load_state(path)
        creds = ('admin', state['admin_password'])
        assert api(args.host, 'authentication/validate', credentials=creds)['valid']
    else:
        # Cette initialisation est réservée à une instance neuve du lab.
        if not api(args.host, 'authentication/validate', credentials=('admin', 'admin'))['valid']:
            raise RuntimeError('Instance déjà initialisée : conserver ses accès et fournir un état existant.')
        password = 'Aa1!' + secrets.token_urlsafe(32)
        api(args.host, 'users/change_password', {'login': 'admin', 'previousPassword': 'admin', 'password': password}, ('admin', 'admin'), post=True)
        state = {'host': args.host, 'admin_password': password}
        save_state(path, state)
        creds = ('admin', password)
        api(args.host, 'projects/create', {'project': PROJECT, 'name': 'Mon Application Qualité'}, creds, post=True)
        token = api(args.host, 'user_tokens/generate', {
            'name': 'token-ci-pipeline', 'type': 'PROJECT_ANALYSIS_TOKEN', 'projectKey': PROJECT,
            'expirationDate': str(date.today() + timedelta(days=7))
        }, creds, post=True)['token']
        state['token'] = token
        save_state(path, state)
    if args.gate:
        configure_profile(args.host, creds)
        configure_gate(args.host, creds)
    gate = api(args.host, 'qualitygates/get_by_project', {'project': PROJECT}, creds)
    print('Projet prêt : ' + PROJECT + ' ; token d’analyse limité au projet et à 7 jours.', flush=True)
    print('Quality Gate : ' + gate.get('qualityGate', {}).get('name', '?'), flush=True)
    if args.github:
        print('::add-mask::' + state['admin_password'])
        print('::add-mask::' + state['token'])
        with open(os.environ['GITHUB_ENV'], 'a', encoding='utf-8') as env:
            env.write('SONAR_TOKEN=' + state['token'] + '\n')
            env.write('SONAR_HOST_URL=' + args.host + '\n')


def collect(args):
    credentials = None
    if args.state and Path(args.state).exists():
        state = load_state(args.state)
        credentials = ('admin', state['admin_password'])
    elif os.environ.get('SONAR_TOKEN'):
        credentials = (os.environ['SONAR_TOKEN'], '')
    report = Path(args.report)
    if report.exists():
        properties = dict(line.split('=', 1) for line in report.read_text(encoding='utf-8').splitlines() if '=' in line)
        task_id = properties.get('ceTaskId')
        if task_id:
            for _ in range(90):
                task = api(args.host, 'ce/task', {'id': task_id}, credentials)['task']
                if task['status'] in {'SUCCESS', 'FAILED', 'CANCELED'}:
                    break
                time.sleep(2)
            if task['status'] != 'SUCCESS':
                raise RuntimeError('Traitement SonarQube : ' + task['status'])
    measures = api(args.host, 'measures/component', {
        'component': PROJECT,
        'metricKeys': 'bugs,vulnerabilities,code_smells,security_hotspots,coverage,line_coverage,duplicated_lines_density,sqale_index,ncloc,alert_status'
    }, credentials)
    issues = api(args.host, 'issues/search', {'componentKeys': PROJECT, 'ps': '100', 'resolved': 'false'}, credentials)
    hotspots = api(args.host, 'hotspots/search', {'project': PROJECT, 'ps': '100'}, credentials)
    quality_gate = api(args.host, 'qualitygates/project_status', {'projectKey': PROJECT}, credentials)
    applied_gate = api(args.host, 'qualitygates/get_by_project', {'project': PROJECT}, credentials)
    result = {'server': api(args.host, 'system/status'), 'measures': measures, 'issues': issues,
              'hotspots': hotspots, 'qualityGate': quality_gate, 'appliedGate': applied_gate}
    target = Path(args.output)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'metrics': {m['metric']: m.get('value') for m in measures['component']['measures']},
                      'gate': quality_gate['projectStatus']['status']}, ensure_ascii=True), flush=True)


def main():
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=['bootstrap', 'collect', 'show-local-access'])
    parser.add_argument('--host', default=os.environ.get('SONAR_HOST_URL', 'http://localhost:9000'))
    parser.add_argument('--state')
    parser.add_argument('--timeout', type=int, default=300)
    parser.add_argument('--gate', action='store_true')
    parser.add_argument('--github', action='store_true')
    parser.add_argument('--report', default='target/sonar/report-task.txt')
    parser.add_argument('--output', default='reports/sonarqube.json')
    args = parser.parse_args()
    if args.command == 'bootstrap':
        if not args.state:
            parser.error('--state est requis pour bootstrap')
        bootstrap(args)
    elif args.command == 'collect':
        collect(args)
    else:
        if not args.state or Path(args.state).suffix != '.dpapi':
            parser.error('Accès local : fournir le coffre Windows .dpapi')
        state = load_state(args.state)
        print('Instance locale : ' + state['host'])
        print('Utilisateur : admin')
        print('Mot de passe : ' + state['admin_password'])
        print('Token projet : ' + state['token'])
        print('Ne pas copier ces valeurs dans le dépôt ni dans une conversation.')


if __name__ == '__main__':
    main()
