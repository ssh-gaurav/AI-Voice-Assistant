"""One local inference interface with bounded requests and cancellation."""
import json
import urllib.request
from task_control import checkpoint, wait_for_request

MODEL = 'qwen3:1.7b'
URL = 'http://127.0.0.1:11434/api/chat'


def chat(messages, schema=None, max_tokens=500, timeout=120):
    checkpoint()
    payload = {'model':MODEL, 'messages':messages, 'stream':False, 'think':False,
               'keep_alive':0, 'options':{'temperature':0,'num_ctx':4096,'num_predict':max_tokens}}
    if schema:
        payload['format'] = schema
    def request():
        req = urllib.request.Request(URL, data=json.dumps(payload).encode(), headers={'Content-Type':'application/json'})
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return json.load(response)['message']['content']
    result = wait_for_request(request)
    checkpoint()
    return result
