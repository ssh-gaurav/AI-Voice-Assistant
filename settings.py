import json
from pathlib import Path

DEFAULTS = {'microphone_device':None, 'speech_threshold':350, 'wake_threshold':0.5,
            'cpu_threads':4, 'followup_seconds':10, 'pointer_enabled':True}


def load_settings():
    path = Path(__file__).parent/'settings.json'
    values = dict(DEFAULTS)
    if path.exists():
        extra = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(extra,dict):
            raise ValueError('settings.json must be an object')
        values.update({k:v for k,v in extra.items() if k in values})
    for name,low,high in [('speech_threshold',50,5000),('wake_threshold',.1,.95),('cpu_threads',1,8),('followup_seconds',3,30)]:
        if not isinstance(values[name],(int,float)) or not low <= values[name] <= high:
            raise ValueError(f'Invalid {name} in settings.json')
    for name in ['cpu_threads','followup_seconds']:
        if not isinstance(values[name],int):
            raise ValueError(f'{name} must be an integer')
    return values
