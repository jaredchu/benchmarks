"""Measurement reference. No CLI, credential discovery, retries or automatic calls.

One deliberate call to measure() can cost money. Run only in a dedicated
macOS process (uses a process-wide alarm, DNS and an interface-bound socket).
"""
import contextlib
import http.client
import json
import re
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

from .cases import C, grade, schedule

SYSTEM = json.loads((Path(__file__).resolve().parents[1] / 'anchor.json').read_text(encoding='utf-8'))['system']
APIS = {
    'V': ('viettelai.vn', '/model-as-a-service/v1/chat/completions', 'VAI-1.3', 'enable_thinking'),
    'F': ('token-api.fpt.ai', '/v1/chat/completions', 'VN:DeepSeek-V4.1-Flash', 'thinking'),
}


def request_body(provider, job):
    _, _, model, flag = APIS[provider]
    messages = [{'role': 'system', 'content': SYSTEM}]
    for i, turn in enumerate(C[job['key']]['turns']):
        messages.append({'role': ('user', 'assistant')[i % 2], 'content': turn})
    return json.dumps(dict(model=model, messages=messages, stream=True,
                           stream_options={'include_usage': True}, temperature=0,
                           max_tokens=job['limit'], chat_template_kwargs={flag: False}),
                      ensure_ascii=False).encode()


class IPv4(http.client.HTTPSConnection):
    def __init__(self, host, interface):
        super().__init__(host, timeout=60)
        self.interface = interface

    def connect(self):
        address = socket.getaddrinfo(self.host, 443, socket.AF_INET, socket.SOCK_STREAM)[0][4]
        route = subprocess.check_output(['/sbin/route', '-n', 'get', address[0]], text=True, timeout=3)
        if not re.search(r'interface: ' + re.escape(self.interface) + r'\s', route):
            raise RuntimeError('Unexpected network route')
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(60)
        try:
            sock.setsockopt(socket.IPPROTO_IP, 25, socket.if_nametoindex(self.interface))  # Darwin IP_BOUND_IF
            sock.connect(address)
            self.sock = self._context.wrap_socket(sock, server_hostname=self.host)
        except BaseException:
            sock.close()
            raise


def consume(lines, now_ms):
    """Original single-line data: event format. Do not treat reasoning as visible text."""
    parts = []
    result = dict(model=None, ttft=None, finish=None, done=False, reasoning=False, usage={})
    for line in lines:
        if not line.startswith(b'data:'):
            continue
        data = line[5:].strip()
        if data == b'[DONE]':
            result['done'] = True
            break
        event = json.loads(data)
        if event.get('error'):
            raise ValueError('Stream error')
        if event.get('model'):
            result['model'] = event['model']
        u = event.get('usage')
        if u:
            result['usage'] = dict(input=u.get('prompt_tokens'), output=u.get('completion_tokens'),
                                   cache=(u.get('prompt_tokens_details') or {}).get('cached_tokens', u.get('prompt_cache_hit_tokens')),
                                   think=(u.get('completion_tokens_details') or {}).get('reasoning_tokens'))
        for choice in event.get('choices') or []:
            delta = choice.get('delta') or {}
            text = delta.get('content') or ''
            result['reasoning'] |= bool(delta.get('reasoning_content') or delta.get('reasoning'))
            if text.strip() and result['ttft'] is None:
                result['ttft'] = now_ms()
            parts.append(text)
            if choice.get('finish_reason'):
                result['finish'] = choice['finish_reason']
    result['answer'] = ''.join(parts)
    return result


def timeout(*_):
    raise TimeoutError()


def measure(pair, provider, *, key, interface, allow_paid=False):
    """One request, returns private text. Do not commit the return value."""
    if allow_paid is not True:
        raise PermissionError('Live API billing not acknowledged')
    if sys.platform != 'darwin' or not interface:
        raise RuntimeError('Requires macOS and an explicit network interface')
    if not re.fullmatch(r'[!-~]+', key) or not 1 <= pair <= 624:
        raise ValueError('Invalid key or pair')
    job = schedule()[pair - 1]
    host, path, _, _ = APIS[provider]
    body = request_body(provider, job)
    headers = {'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json',
               'Connection': 'close', 'Accept': 'text/event-stream'}
    previous = signal.signal(signal.SIGALRM, timeout)
    signal.alarm(60)
    start = time.monotonic()

    def elapsed():
        return round(1000 * (time.monotonic() - start), 2)

    try:
        with contextlib.closing(IPv4(host, interface)) as conn:
            conn.request('POST', path, body=body, headers=headers)
            with conn.getresponse() as resp:
                if resp.status != 200 or 'text/event-stream' not in resp.getheader('Content-Type', ''):
                    raise RuntimeError(f'Unexpected HTTP response ({resp.status})')
                result = consume(resp, elapsed)
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)
    result['ms'] = elapsed()
    answer = result['answer']
    if result['reasoning'] or result['usage'].get('think') or '<think>' in answer or '</think>' in answer:
        raise ValueError('Unexpected reasoning')
    if not result['done'] or result['finish'] not in ('stop', 'length'):
        raise ValueError('Incomplete stream')
    if result['finish'] == 'length':
        label = 'cap'
    elif not answer.strip():
        label = 'empty'
    else:
        label = grade(C[job['key']], answer) or 'unscored'
    return dict(result, result=label)
