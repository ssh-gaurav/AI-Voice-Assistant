"""Download Qwen with plain progress messages and verify planning."""
import json
import urllib.request
from pathlib import Path
from planner import plan_request


def main():
    request = urllib.request.Request(
        'http://127.0.0.1:11434/api/pull',
        data=json.dumps({'model': 'qwen3:1.7b', 'stream': True}).encode(),
        headers={'Content-Type': 'application/json'},
    )
    previous = None
    with urllib.request.urlopen(request, timeout=600) as response:
        for line in response:
            event = json.loads(line)
            if 'error' in event:
                raise RuntimeError(event['error'])
            status = event.get('status', '')
            if event.get('total'):
                status += f" {int(100 * event.get('completed', 0) / event['total'])}%"
            if status != previous:
                print(status, flush=True)
                previous = status
    print('Testing planner without executing any actions...', flush=True)
    plan = plan_request('Launch Notepad and tell me the time')
    assert [s['action'] for s in plan['steps']] == ['open', 'time'], plan
    print('SUCCESS: Model downloaded and planning test passed. Restart Jarvis.', flush=True)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print(f'SETUP FAILED: {exc}', flush=True)
        raise SystemExit(1)
