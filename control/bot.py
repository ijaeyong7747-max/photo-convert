"""디스코드 noeul 봇 DM으로 gcube 서버를 켜고 끈다.  링크 열어 / 종료해 / 상태
정해 둔 한 사람의 DM만 받고, 문장이 정확히 맞을 때만 움직인다."""
import hashlib, http.server, json, os, pathlib, re, socket, ssl, struct, subprocess, threading, time, urllib.error, urllib.request, uuid
here = pathlib.Path(__file__).parent; HOME = pathlib.Path.home()
C = json.loads(pathlib.Path(os.environ.get('BOT_CONFIG', here / 'config.json')).read_text()); STATE = pathlib.Path(os.environ.get('BOT_STATE', here / 'state.json'))
API = os.environ.get('DISCORD_API', 'https://discord.com/api/v10'); GCUBE = os.environ.get('GCUBE_BIN', str(here / '.venv/bin/gcube')); TICK = float(os.environ.get('BOT_TICK', 4))
OFF, UP = ('finished', 'idle'), ('starting', 'running')  # gcube 화면과 같은 단계 이름. 그 밖에 stopping, failed
OPEN, STOP, STAT = {'링크열어', '링크열어줘'}, {'종료해', '종료해줘', '종료'}, {'상태'}
IDLE, OPEN_LIMIT, STOP_LIMIT = 20 * 60, 40 * 60, 5 * 60

def token():
    if os.environ.get('DISCORD_BOT_TOKEN'): return os.environ['DISCORD_BOT_TOKEN']
    raise SystemExit('환경 변수 DISCORD_BOT_TOKEN 이 없습니다.')
TOKEN = token()

def rest(m, p, body=None):
    for _ in range(4):
        r = urllib.request.Request(API + p, method=m, data=json.dumps(body).encode() if body is not None else None,
                                   headers={'Authorization': 'Bot ' + TOKEN, 'Content-Type': 'application/json', 'User-Agent': 'DiscordBot (local, 1.0)'})
        try: return json.load(urllib.request.urlopen(r, timeout=15))
        except urllib.error.HTTPError as e:
            if e.code != 429: raise
            time.sleep(min(30, float(e.headers.get('Retry-After', 2))))
    raise RuntimeError('디스코드가 요청을 계속 미룹니다.')

def send_file(ch, text, name, data):
    b = uuid.uuid4().hex; head = lambda d: f'--{b}\r\nContent-Disposition: form-data; {d}\r\n'
    body = (head('name="payload_json"') + 'Content-Type: application/json\r\n\r\n' + json.dumps({'content': text}) + '\r\n' + head(f'name="files[0]"; filename="{name}"') + 'Content-Type: image/png\r\n\r\n').encode() + data + f'\r\n--{b}--\r\n'.encode()
    urllib.request.urlopen(urllib.request.Request(API + f'/channels/{ch}/messages', method='POST', data=body, headers={'Authorization': 'Bot ' + TOKEN, 'Content-Type': 'multipart/form-data; boundary=' + b, 'User-Agent': 'DiscordBot (local, 1.0)'}), timeout=60).read()

def gcube(*a):
    r = subprocess.run([GCUBE, '-o', 'json', 'workload', *a], capture_output=True, text=True, timeout=90)
    if r.returncode:
        why = {3: 'gcube 로그인이 풀렸습니다. 오라클 서버에서 다시 로그인해 주세요.', 4: 'gcube에 연결하지 못했습니다.'}.get(r.returncode, (r.stderr or r.stdout).strip()[-200:])
        raise RuntimeError(why or 'gcube 명령이 실패했습니다.')
    return r.stdout

def look():
    """지금 단계와 주소. state 값은 장비를 잡는 동안 'open'으로 남아 있어 쓸 수 없고, 최근 작업(operations)을 봐야 한다."""
    from gcube_cli.api.client import Client
    from gcube_cli.api.workload import WorkloadAPI
    from gcube_cli.commands.workload import _derive_phase
    from gcube_cli.config.config import Config
    c = Config.load(); w = WorkloadAPI(Client(base_url=c.platform_url, token=c.auth.access_token)).describe(C['ser'])
    return _derive_phase(w)[0], next((x['serviceUrl'].rstrip('/') for x in w.container_array if x.get('serviceUrl')), '')

NS = ('kevin.ns.cloudflare.com', 'marjory.ns.cloudflare.com')
def web(url, path, raw=False):
    try: r = urllib.request.urlopen(urllib.request.Request(url + path, headers={'X-Key': C['key'], 'User-Agent': 'gcube-control'}), timeout=60 if raw else 8).read(); return r if raw else r.decode()
    except Exception: return None

def names(host):
    """원본 이름 서버에 직접 물어본 주소들. 보통 방법으로 너무 일찍 물으면 '없는 이름'으로 한동안 기억돼 링크가 안 열린다."""
    q = struct.pack('>6H', 7, 0, 1, 0, 0, 0) + b''.join(bytes([len(x)]) + x.encode() for x in host.split('.')) + b'\0' + struct.pack('>2H', 1, 1)
    for ns in NS:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as k:
                k.settimeout(3); k.sendto(q, (socket.gethostbyname(ns), 53)); b = k.recv(1500)
            n = struct.unpack('>H', b[6:8])[0]; i = len(q); out = []
            for _ in range(n):
                t, _, _, m = struct.unpack('>2HIH', b[i + 2:i + 12]); i += 12
                if t == 1: out.append(socket.inet_ntoa(b[i:i + 4]))
                i += m
            if out: return out
        except (OSError, struct.error): pass
    return []

def reach(host):  # 이름 찾기를 거치지 않고 위에서 받은 주소로 바로 연결해 화면이 나오는지 본다
    ip = names(host)
    if not ip: return '이름이 아직 등록되지 않음'
    with socket.create_connection((ip[0], 443), 8) as k, ssl.create_default_context().wrap_socket(k, server_hostname=host) as t:
        t.sendall(f'GET / HTTP/1.1\r\nHost: {host}\r\nUser-Agent: photo-bot\r\nConnection: close\r\n\r\n'.encode()); a = t.recv(64).split(b'\r\n')[0].decode()
    return '' if ' 200' in a else a

class Page:
    """GPU 서버 없이 화면만 켠다. ui.html 한 장을 이 컴퓨터 안에서 열고 Cloudflare 임시 주소로 잇는다. 사진은 보는 사람의 기기 밖으로 나가지 않는다."""
    FILE, BIN, PORT = here.parent / 'web/ui.html', os.environ.get('CLOUDFLARED') or next((str(p) for p in [here.parents[1] / 'cloudflared'] if p.exists()), 'cloudflared'), int(os.environ.get('UI_PORT', 8123))
    def __init__(s): s.p = s.srv = None; s.url = s.last = ''
    def alive(s): return bool(s.p and s.p.poll() is None)
    def open(s):
        if s.alive() and s.url: return s.url
        for k in range(3):  # 임시 주소를 바로 못 받을 때가 있다
            u = s.once()
            if u: return u
            print('화면 주소 다시', k + 1, s.last, flush=True); s.close(); time.sleep(2)
        raise RuntimeError('화면 주소를 만들지 못했습니다. 잠시 뒤 다시 보내 주세요.')
    def once(s):
        s.close(); f = s.FILE; s.last = ''
        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(h):
                ok = h.path.split('?')[0] == '/'; b = f.read_bytes() if ok else b'not found'
                h.send_response(200 if ok else 404)
                for k, v in (('Content-Type', 'text/html; charset=utf-8' if ok else 'text/plain'), ('Content-Length', str(len(b))), ('Cache-Control', 'no-store'), ('X-Robots-Tag', 'noindex'), ('X-Content-Type-Options', 'nosniff'), ('Referrer-Policy', 'no-referrer')): h.send_header(k, v)
                h.end_headers(); h.wfile.write(b)
            def log_message(h, *a): pass
        s.srv = http.server.ThreadingHTTPServer(('127.0.0.1', s.PORT), H); s.srv.daemon_threads = True; threading.Thread(target=s.srv.serve_forever, daemon=True).start()
        p = s.p = subprocess.Popen([s.BIN, 'tunnel', '--no-autoupdate', '--url', f'http://127.0.0.1:{s.PORT}'], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, env={k: v for k, v in os.environ.items() if 'TOKEN' not in k})
        found, up = [], threading.Event()
        def read():  # 주소를 찾은 뒤에도 계속 읽어야 프로그램이 막히지 않는다
            for line in p.stderr:
                m = re.search(r'https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com', line)
                if m and not found: found.append(m.group(0))
                if 'Registered tunnel' in line: up.set()
                if ' ERR ' in line or 'failed' in line: s.last = line.strip()[-200:]
        threading.Thread(target=read, daemon=True).start()
        end = time.time() + 20
        while not up.is_set() and s.alive() and time.time() < end: time.sleep(.3)
        end = time.time() + 40
        while found and up.is_set() and s.alive() and time.time() < end:
            try:
                s.last = reach(found[0][8:])
                if not s.last: time.sleep(3); s.url = found[0]; return s.url
            except Exception as e: s.last = repr(e)[:200]
            time.sleep(1.5)
    def close(s):
        if s.p and s.p.poll() is None:
            s.p.terminate()
            try: s.p.wait(8)
            except subprocess.TimeoutExpired: s.p.kill()
        if s.srv: s.srv.shutdown(); s.srv.server_close()
        s.p = s.srv = None; s.url = ''

class Bot:
    def __init__(s):
        s.dm = rest('POST', '/users/@me/channels', {'recipient_id': C['user']})['id']
        s.d = {'mode': 'idle', 'after': '', 't': 0, 'on': 0, 'url': '', 'ready': False, 'nag': False, 'sent': []}
        if STATE.exists(): s.d.update(json.loads(STATE.read_text()))
        if not s.d['after']:  # 켜기 전에 와 있던 글에는 반응하지 않는다
            m = rest('GET', f'/channels/{s.dm}/messages?limit=1'); s.d['after'] = m[0]['id'] if m else '0'
        s.save(); s.seen = 0; s.page = Page()
    def save(s): STATE.write_text(json.dumps(s.d))
    def say(s, t): rest('POST', f'/channels/{s.dm}/messages', {'content': t})
    def cost(s):
        m = (time.time() - s.d['on']) / 60; return f"약 {m:.0f}분, {C['price'] * m / 60:,.0f}P" if s.d['on'] else ''
    def link(s): return f"{s.d['url']}/#k={C['key']}"

    def deliver(s, left):
        for j in left:
            if j['id'] in s.d['sent']: continue
            png = web(s.d['url'], f"/api/jobs/{j['id']}/result?dm=1", raw=True)
            if not png: continue
            try: send_file(s.dm, f"변환이 끝났습니다({j['sec']:.0f}초).", '변환.png', png)
            except urllib.error.HTTPError as e:
                if e.code != 413: raise  # 다음 차례에 다시 보낸다
                s.say('변환이 끝났는데 사진이 커서 디스코드로 보낼 수 없습니다. 종료하기 전에 말씀해 주세요.')
            s.d['sent'] = s.d['sent'][-50:] + [j['id']]; s.save()

    def show(s, new=''):  # GPU 서버는 건드리지 않고 화면만
        on = s.page.alive(); u = s.page.open(); s.d['ui'] = u
        s.say((new or ('이미 켜져 있습니다.' if on else '웹 화면만 켰습니다.')) + ' GPU 서버는 꺼져 있어서 요금은 없고, 사진도 실제로 변환되지는 않습니다.\n' + u)
    def open(s):
        if C.get('ui_only'): return s.show()
        st, url = look()
        if s.d['mode'] == 'opening': return s.say('이미 켜는 중입니다. 열리면 링크를 보내겠습니다.')
        if st in UP and url and web(url, '/healthz') == 'ok':
            s.d.update(mode='on', url=url, on=s.d['on'] or time.time(), nag=False); return s.say('이미 켜져 있습니다.\n' + s.link())
        if st not in UP:
            y = here / 'workload.yaml'; h = hashlib.sha256(y.read_bytes()).hexdigest() if y.exists() else ''
            if h and h != s.d.get('applied'): gcube('update', C['ser'], '-f', str(y), '-y'); s.d['applied'] = h  # 꺼져 있을 때만 바꿀 수 있다
            gcube('start', C['ser'], '--no-watch')
        s.d.update(mode='opening', t=time.time(), on=time.time(), url='', ready=False, nag=False)
        s.say(f"서버를 켭니다. 화면이 열리면 링크를 보내겠습니다.\n장비 준비에 15~20분 걸리고, 화면이 열리기 몇 분 전부터 시간당 {C['price']:,}P가 나갑니다.")
    def stop(s):
        ui = s.page.alive()
        if ui: s.page.close(); s.d['ui'] = ''; s.say('웹 화면을 껐습니다.')
        st, _ = look()
        if st in OFF: s.d.update(mode='idle', on=0); return None if ui else s.say('이미 꺼져 있습니다.')
        gcube('stop', C['ser'], '-y'); s.d.update(mode='stopping', t=time.time()); s.say('종료하는 중입니다.')
    def status(s):
        st, url = look()
        if s.page.alive() and st in OFF: return s.say('웹 화면만 켜져 있습니다. GPU 서버는 꺼져 있습니다.\n' + s.page.url)
        ko = '꺼져 있습니다' if st in OFF else '켜는 중입니다' if st == 'starting' or s.d['mode'] == 'opening' else {'running': '켜져 있습니다', 'stopping': '종료하는 중입니다', 'failed': '오류 상태입니다'}.get(st, f'상태: {st}')
        s.say(ko + '.' + (f' ({s.cost()})' if st not in OFF and s.cost() else ''))

    def hear(s):
        for m in sorted(rest('GET', f"/channels/{s.dm}/messages?limit=20&after={s.d['after']}"), key=lambda m: int(m['id'])):
            s.d['after'] = m['id']; s.save()
            if m['author']['id'] != C['user']: continue
            w = re.sub(r'[\s.!~?]', '', m['content']); f = s.open if w in OPEN else s.stop if w in STOP else s.status if w in STAT else None
            if not f: continue
            try: f()
            except Exception as e: s.say(f'하지 못했습니다. {e}')
            s.save()
    def watch(s):
        d, now = s.d, time.time()
        if d['mode'] == 'opening' and now - s.seen > 10 * TICK / 4:
            s.seen = now; st, url = look()
            if st in UP and url and web(url, '/healthz') == 'ok':
                d.update(mode='on', url=url, on=now); s.say('화면이 열렸습니다. 이 링크로 들어가면 바로 로그인됩니다. 다른 사람에게 보내지 마세요.\n' + s.link() + '\n\n준비가 덜 됐어도 사진을 먼저 올려 두세요. 준비되는 대로 변환합니다. 화면을 닫으면 결과를 여기로 보냅니다.')
            elif st in OFF + ('failed',) and now - d['t'] > 120 * TICK / 4: d.update(mode='idle'); s.say('서버가 켜지지 않았습니다. GPU 재고가 없을 때 이럴 수 있습니다. gcube 화면을 확인해 주세요.')
            elif now - d['t'] > OPEN_LIMIT: d.update(mode='on'); s.say("40분이 지나도 화면이 열리지 않습니다. 요금이 나가고 있으니 '종료해'를 보내 주세요.")
        elif d['mode'] == 'on' and d['url'] and now - s.seen > 15 * TICK / 4:
            s.seen = now
            try: j = json.loads(web(d['url'], '/api/state') or '{}')
            except ValueError: j = {}
            if not j and look()[0] in OFF: d.update(mode='idle', on=0, url='', ready=False); s.save(); return s.say('GPU 서버가 꺼졌습니다. 요금도 멈췄습니다.')
            if j.get('failed') and not d['ready']: d['ready'] = True; s.say(f"서버 준비에 실패했습니다. {j.get('stage', '')}\n요금이 나가고 있으니 '종료해'를 보내 주세요.")
            elif j.get('ready') and not d['ready']: d['ready'] = True; s.say('준비가 끝났습니다. 이제 사진을 변환할 수 있습니다.')
            s.deliver(j.get('left', []))
            if j.get('ready') and j['idle'] > IDLE and not d['nag']: d['nag'] = True; s.say(f"20분째 쓰지 않고 있습니다({s.cost()}). 다 쓰셨으면 '종료해'라고 보내 주세요.")
            elif j.get('idle', IDLE) < 60: d['nag'] = False
        elif d['mode'] == 'stopping' and now - s.seen > 5 * TICK / 4:
            s.seen = now; st, _ = look()
            if st in OFF: c = s.cost(); d.update(mode='idle', on=0, url='', ready=False); s.say('종료됐습니다. 요금이 멈췄습니다.' + (f'\n이번 사용: {c} (추정)' if c else ''))
            elif now - d['t'] > STOP_LIMIT: d.update(mode='idle'); s.say('종료가 확인되지 않습니다. 요금이 나갈 수 있으니 gcube 화면에서 직접 확인해 주세요.')
        else: return
        s.save()

if __name__ == '__main__':
    if not C.get('ser'): raise SystemExit('config.json에 워크로드 번호(ser)가 없습니다.')
    b = Bot(); print('듣는 중', flush=True)
    if b.d.get('ui') and C.get('ui_only'):  # 봇이 다시 켜지면 임시 주소가 바뀐다
        try: b.show('웹 화면 주소입니다.'); b.save()
        except Exception as e: print(repr(e)[:200], flush=True)
    while True:
        for f in (b.hear, b.watch):
            try: f()
            except Exception as e: print(time.strftime('%m-%d %H:%M:%S'), repr(e)[:200], flush=True); time.sleep(TICK)
        time.sleep(TICK)
