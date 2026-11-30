"""Local connection settings; never stores analysis data."""
import json
import os
from pathlib import Path
import tempfile

DEFAULTS = {'base': 'http://localhost:11434/v1', 'key': '', 'model': '', 'port': 8765, 'ca_file': ''}


def config_path():
    return Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config') / 'tablebuddy' / 'config.json'


def validate_settings(values):
    out = dict(DEFAULTS)
    for k in ('base', 'key', 'model', 'ca_file'):
        if k in values:
            if not isinstance(values[k], str):
                raise ValueError(f'{k}: 文字列が必要です')
            out[k] = values[k]
    port = values.get('port', out['port'])
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError('ポート番号は1〜65535です')
    out['port'] = port
    return out


def load_settings():
    path = config_path()
    try:
        with path.open(encoding='utf-8') as f:
            obj = json.load(f)
    except FileNotFoundError:
        legacy = path.parent.parent / 'datachat' / 'config.json'
        try:
            with legacy.open(encoding='utf-8') as f:
                obj = json.load(f)
        except FileNotFoundError:
            return dict(DEFAULTS)
        if not isinstance(obj, dict):
            raise ValueError('旧設定ファイルの形式が不正です')
        return save_settings(obj)
    if not isinstance(obj, dict):
        raise ValueError('設定ファイルの形式が不正です')
    return validate_settings(obj)


def save_settings(values):
    values = validate_settings(values)
    path = config_path()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix='.config-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(values, f, ensure_ascii=False, indent=2)
            f.write('\n')
            f.flush()
            os.fsync(f.fileno())
        if os.name != 'nt':
            os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return values
