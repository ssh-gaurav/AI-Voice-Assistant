"""Browser search, window controls, and isolated code drafting for Jarvis."""
import ast
import json
import os
import re
import subprocess
import time
import uuid
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path
from task_control import checkpoint, wait_for_request

WORKSPACE = Path(__file__).resolve().parent / 'generated_projects'
APP_PATHS = {
    'vs code': [Path(os.environ['LOCALAPPDATA'])/'Programs/Microsoft VS Code/Code.exe',
                Path(os.environ.get('ProgramFiles', 'C:/Program Files'))/'Microsoft VS Code/Code.exe'],
    'chrome': [Path(os.environ.get('ProgramFiles', 'C:/Program Files'))/'Google/Chrome/Application/chrome.exe',
               Path(os.environ['LOCALAPPDATA'])/'Google/Chrome/Application/chrome.exe'],
    'edge': [Path(os.environ.get('ProgramFiles(x86)', 'C:/Program Files (x86)'))/'Microsoft/Edge/Application/msedge.exe'],
}


def launch_app(name, file=None):
    checkpoint()
    for path in APP_PATHS.get(name, []):
        if path.is_file():
            subprocess.Popen([str(path)] + ([str(file)] if file else []))
            return f'Opening {name}' + (f' with {Path(file).name}.' if file else '.')
    return f'I could not find {name} in its usual installation locations.'


def browser_search(query, engine='google', browser='browser'):
    checkpoint()
    if not query.strip() or len(query) > 500:
        raise ValueError('Provide a short search query.')
    endpoints = {'google': 'https://www.google.com/search?q=',
                 'youtube': 'https://www.youtube.com/results?search_query=',
                 'bing': 'https://www.bing.com/search?q='}
    url = endpoints[engine] + urllib.parse.quote_plus(query)
    from browser_tools import remember_url
    if browser in {'chrome','edge'}:
        for path in APP_PATHS[browser]:
            if path.is_file():
                subprocess.Popen([str(path), url])
                remember_url(url)
                return f'Opened {engine} search results for {query} in {browser}.'
        return f'I could not find {browser}.'
    if not webbrowser.open(url):
        return 'Windows could not launch the default browser.'
    remember_url(url)
    return f'Opened {engine} search results for {query}.'


def open_website(address):
    checkpoint()
    address = address.strip()
    aliases = {'youtube':'youtube.com', 'google':'google.com', 'github':'github.com',
               'gmail':'mail.google.com', 'wikipedia':'wikipedia.org'}
    address = aliases.get(address.casefold(), address)
    if '://' not in address:
        address = 'https://' + address
    parsed = urllib.parse.urlsplit(address)
    if parsed.scheme != 'https' or not parsed.hostname or '.' not in parsed.hostname or parsed.username:
        raise ValueError('Please give a public HTTPS website address.')
    if not webbrowser.open(address):
        return 'Windows could not open that website.'
    from browser_tools import remember_url
    remember_url(address)
    return f'Opening {parsed.hostname}.'


def window_action(action, target=''):
    checkpoint()
    import pyautogui as gui
    import pygetwindow as windows
    gui.FAILSAFE = True
    matches = [w for w in windows.getAllWindows() if w.title and target.casefold() in w.title.casefold()] if target else []
    if target:
        if len(matches) != 1:
            return 'Please name one window more precisely: ' + '; '.join(w.title for w in matches[:5]) if matches else 'No matching window is open.'
        window = matches[0]
    else:
        window = windows.getActiveWindow()
    if window is None:
        return 'No active window found.'
    if action == 'focus':
        if window.isMinimized:
            window.restore()
        window.activate()
    elif action == 'minimize':
        window.minimize()
    elif action == 'maximize':
        window.maximize()
    elif action in {'scroll down', 'scroll up'}:
        if windows.getActiveWindow() != window:
            return 'Focus the target window before scrolling.'
        gui.scroll(-5 if action == 'scroll down' else 5)
    else:
        raise ValueError('Unsupported window action')
    return f'{action.capitalize()}: {window.title}'


def save_code(data, workspace=WORKSPACE):
    name, content = data.get('filename'), data.get('content')
    if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,50}\.(?:py|html|css|js|txt)', name):
        raise ValueError('Invalid generated filename')
    if not isinstance(content, str) or not content.strip() or len(content) > 30000:
        raise ValueError('Invalid or oversized code')
    if name.endswith('.py'):
        ast.parse(content)  # Syntax check only; generated code is not executed.
    folder = workspace / (time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:6])
    folder.mkdir(parents=True, exist_ok=True)
    path = folder/name
    with path.open('x', encoding='utf-8') as output:
        output.write(content)
    return path


def draft_code(request):
    from planner import MODEL, URL
    schema = {'type':'object', 'properties':{'filename':{'type':'string'}, 'content':{'type':'string'}},
              'required':['filename','content'], 'additionalProperties':False}
    payload = {'model':MODEL, 'stream':False, 'think':False, 'keep_alive':0, 'format':schema,
               'options':{'temperature':0.2, 'num_ctx':4096, 'num_predict':1800},
               'messages':[{'role':'system','content':'Write a small, self-contained beginner program for the user. Return JSON filename and content only. Use a simple .py, .html, .css, .js, or .txt filename. No markdown fences. No commands that install dependencies. No shell execution, file deletion, credential access, or network requests. Prefer Python standard library or standalone HTML. The file is a draft and will not be executed.'},
                           {'role':'user','content':request[:1500]}]}
    req = urllib.request.Request(URL, data=json.dumps(payload).encode(), headers={'Content-Type':'application/json'})
    def fetch():
        with urllib.request.urlopen(req, timeout=180) as response:
            return json.loads(json.load(response)['message']['content'])
    data = wait_for_request(fetch)
    checkpoint()
    path = save_code(data)
    return f'Created a code draft: {path.name}. It has not been executed.\n{path}\n' + launch_app('vs code', path)


def parse_desktop(text):
    text = re.sub(r'^(?:(?:hey|hello) jarvis[, ]*|please )', '', text.strip(), flags=re.I).rstrip('.!?')
    text = re.sub(r'\s*&\s*', ' and ', text)
    low = text.casefold()
    if low in {'read this page','summarize this page','read the page','summarize the page','summarise this page'}:
        return 'web_read', ''
    if low in {'list web results','read search results','show web results'}:
        return 'web_results', ''
    ref = re.fullmatch(r'open (?:web |search )result (one|two|three|four|five|six|seven|eight|[1-8])', low)
    if ref:
        words = ['one','two','three','four','five','six','seven','eight']
        return 'web_result', ref.group(1) if ref.group(1).isdigit() else str(words.index(ref.group(1))+1)
    research = re.fullmatch(r'(?:search(?: google)? for|research) (.+?)(?: and (?:summarize|summarise)(?: (?:it|the results))?)', text, re.I)
    if research:
        return 'research', 'google|' + research.group(1)
    browser = 'browser'
    named = re.match(r'open (?:the |my )?(google chrome|chrome|microsoft edge|edge) and ', text, re.I)
    if named:
        browser = 'chrome' if 'chrome' in named.group(1).lower() else 'edge'
        text = 'open browser and ' + text[named.end():]
    if re.search(r'\b(?:and then|then)\b', text, re.I):
        return None
    if re.search(r'\b(?:in|from|on) (?:my |the )?(?:downloads?|documents?|desktop|system|computer)\b', text, re.I) and not re.search(r'\b(?:google|youtube|bing|browser)\b', text, re.I):
        return None
    # Preserve the search query and code request instead of lowercasing their content.
    match = re.fullmatch(r'(?:open (?:the |my )?browser and )?(?:search|google|look up)(?: (?:google|the web|online))?(?: for)? (.+)', text, re.I)
    if match:
        query = match.group(1)
        engine = 'google'
        prefix = re.fullmatch(r'(youtube|google|bing) (?:for |and search for )?(.+)', query, re.I)
        if prefix:
            engine, query = prefix.group(1).lower(), prefix.group(2)
        suffix = re.fullmatch(r'(.+?) on (google|youtube|bing)', query, re.I)
        if suffix:
            query, engine = suffix.group(1), suffix.group(2).lower()
        if browser != 'browser':
            return 'named_browser_search', browser + '|' + engine + '|' + query
        return 'web_search', engine + '|' + query
    match = re.fullmatch(r'(?:search|open) (youtube|google|bing) (?:and search |for |search for )(.+)', text, re.I)
    if match:
        return 'web_search', match.group(1).lower() + '|' + match.group(2)
    match = re.fullmatch(r'(?:open|visit|go to) (?:website )?([a-zA-Z0-9.-]+(?:\.[a-zA-Z]{2,})?|https://\S+)', text, re.I)
    if match and ('.' in match.group(1) or match.group(1).lower() in {'youtube','google','github','gmail','wikipedia'}):
        return 'website', match.group(1)
    match = re.fullmatch(r'(?:write|create|make|generate)(?: me)? (?:a |an )?(?:(?:basic|simple) )?(.+?)(?: (?:in|using) (?:vs code|visual studio code))?', text, re.I)
    if match and re.search(r'\b(?:code|program|script|html|python|javascript|webpage)\b', match.group(1), re.I):
        return 'draft_code', match.group(1)
    match = re.fullmatch(r'(switch to|focus|show|maximize|minimize) (.+)', text, re.I)
    if match:
        action = match.group(1).lower()
        target = match.group(2)
        if target.lower() in {'this window','the window','this'}:
            target = ''
        return 'window', ('focus' if action in {'switch to','focus','show'} else action) + '|' + target
    if text.lower() in {'scroll down', 'scroll up'}:
        return 'window', text.lower() + '|'
    return None


def dispatch(action, argument):
    checkpoint()
    if action in {'web_read','web_results','web_result'}:
        from browser_tools import dispatch_browser
        return dispatch_browser(action,argument)
    if action == 'research':
        engine,query = argument.split('|',1)
        result = browser_search(query,engine)
        if not result.startswith('Opened '):
            return result
        from browser_tools import summarize_page
        return result + '\n' + summarize_page()
    if action == 'named_browser_search':
        browser, engine, query = argument.split('|', 2)
        return browser_search(query, engine, browser)
    if action == 'web_search':
        engine, query = argument.split('|', 1)
        return browser_search(query, engine)
    if action == 'website':
        return open_website(argument)
    if action == 'draft_code':
        return draft_code(argument)
    if action == 'window':
        operation, target = argument.split('|', 1)
        return window_action(operation, target)
    raise ValueError('Unknown desktop action')
