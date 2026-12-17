"""A single atomic JSON transaction covers facts, decisions and their provenance."""
import fcntl
import hashlib
import json
import os
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile

from task_discovery.core import read_jsonl
from task_discovery.documented import capabilities_with_documents

ROOT = Path(__file__).resolve().parent.parent
TABLES = ('apps', 'documents', 'capabilities', 'tasks', 'validations', 'patches',
          'experiences', 'runs', 'fixtures')


def now():
    return datetime.now(timezone.utc).isoformat()


def uid(prefix, obj):
    raw = json.dumps(obj, ensure_ascii=False, sort_keys=True).encode()
    return prefix + '_' + hashlib.sha256(raw).hexdigest()[:20]


def dump(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile('w', dir=path.parent, encoding='utf-8', delete=False) as f:
        try:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write('\n')
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            os.unlink(f.name)
            raise
    os.replace(f.name, path)


@contextmanager
def transaction(folder):
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / '.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        path = folder / 'wheel.json'
        db = json.loads(path.read_text()) if path.exists() else {
            'schema_version': 1, **{k: {} for k in TABLES}}
        if db['schema_version'] != 1:
            raise ValueError('Unsupported wheel schema')
        yield db
        dump(path, db)


def require(value, message):
    if not value:
        raise ValueError(message)


def string(s):
    return isinstance(s, str) and bool(s.strip())


def strings(xs):
    return isinstance(xs, list) and all(string(x) for x in xs)


# Bind specific AndroidWorld distributions only when present in the inventory.
PACKAGES = dict(gallery='com.simplemobiletools.gallery.pro', files='com.google.android.documentsui',
                collabora='com.collabora.libreoffice.snapshot', system_ui='com.android.systemui',
                camera='com.android.camera2', audio_recorder='com.dimowner.audiorecorder',
                vlc='org.videolan.vlc', joplin='net.cozic.joplin', tasks='org.tasks',
                simple_draw_pro='com.simplemobiletools.draw.pro', retro_music='code.name.monkey.retromusic',
                open_tracks='de.dennisguse.opentracks', simple_calendar_pro='com.simplemobiletools.calendar.pro',
                broccoli='com.flauschcode.broccoli', pro_expense='com.arduia.expense')


def initialize(db, project):
    src = project / 'task_discovery/data'
    inventory = json.loads((src / 'inventory.json').read_text())
    environment = uid('env', inventory)
    require(db.get('environment_id', environment) == environment,
            'Inventory changed; initialize a separate wheel directory for this environment')
    db.update(environment_id=environment, inventory_date=inventory.get('collected_at'))
    aliases = {r['app_id']: r.get('package_hint') for r in json.loads((src/'apps.json').read_text())['apps']}
    aliases.update(PACKAGES)
    for a in inventory['apps']:
        pkg = a['package_name']
        db['apps'].setdefault(pkg, {**a, 'roles': [k for k, v in aliases.items() if v == pkg],
                                    'maskable': False})
    for d in read_jsonl(src/'evidence/records.jsonl'):
        db['documents'].setdefault(d['evidence_id'], {**d, 'content_hash': uid('text', d['excerpt'])})
    for seed in read_jsonl(src/'seeds.jsonl'):
        db['documents'].setdefault(seed['task_id'], {'excerpt': seed['original_block'],
            'source_type': 'legacy_seed', 'source_location': seed['source']})
    for c in capabilities_with_documents(src.parent):
        roles = c['app_ids']
        pkg = aliases.get(roles[0]) if len(roles) == 1 else None
        key = c['capability_id']
        db['capabilities'].setdefault(key, {'operation': c['target'], 'description': c['strategy'],
            'package': pkg if pkg in db['apps'] and 'docs_files' not in c['evidence_ids'] else None, 'roles': roles,
            'input': c.get('input', {}), 'output': c.get('output', {}),
            'scope': c.get('scope', ''), 'status': 'documented' if c['verification_status']=='documented'
            else 'legacy_route', 'evidence_ids': c['evidence_ids']})
    for fname, status in [(src/'candidates.json','candidate'), (project/'tasks/tasks_manual.json','adopted')]:
        for t in json.loads(fname.read_text()):
            db['tasks'].setdefault(t['task_id'], {**t, 'status': status, 'paths': [],
                'initial_state': t.get('initial_state', t.get('workspace','')), 'legacy': True})
