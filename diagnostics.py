"""Read-only installation and model health report; no microphone recording."""
import importlib.metadata
import json
import sys
import urllib.request
from pathlib import Path


def report():
    lines=['Jarvis diagnostics',f'Python: {sys.version.split()[0]}']
    for package in ['faster-whisper','openwakeword','sounddevice','pywin32','playwright']:
        try:
            lines.append(f'{package}: {importlib.metadata.version(package)}')
        except importlib.metadata.PackageNotFoundError:
            lines.append(f'{package}: MISSING - run setup.bat')
    try:
        import sounddevice as sd
        lines.append('Default input: '+str(sd.query_devices(kind='input')['name']))
    except Exception as exc:
        lines.append('Microphone: '+str(exc))
    try:
        with urllib.request.urlopen('http://127.0.0.1:11434/api/tags',timeout=3) as response:
            names=[m['name'] for m in json.load(response).get('models',[])]
        lines.append('Ollama: running; Qwen3 1.7B '+('ready' if 'qwen3:1.7b' in names else 'MISSING - run setup_model.bat'))
    except Exception:
        lines.append('Ollama: unavailable; start Ollama from the Start menu. Basic commands still work.')
    lines.append('Privacy exclusions: '+('local policy exists' if (Path(__file__).parent/'privacy_config.json').exists() else 'default exclusions only'))
    return '\n'.join(lines)
