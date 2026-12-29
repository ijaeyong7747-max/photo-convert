"""gcube 컨테이너 안에서 도는 서버. 화면을 먼저 띄우고, 뒤에서 ComfyUI를 설치·실행한 뒤 변환 요청을 중계한다.
python3 server.py        화면. 시작하자마자 아래 설치기를 따로 띄운다
python3 server.py setup  설치기(기본 파이썬 기능만 씀). 모델 받기·프로그램 설치를 한꺼번에 하고 setup.json에 진행 상황을 적는다"""
import collections, errno, hashlib, hmac, http.client, io, json, multiprocessing, os, pathlib, random, shutil, ssl, subprocess, sys, tarfile, threading, time, urllib.parse, urllib.request, uuid

START = time.time()
HERE = pathlib.Path(__file__).resolve().parent
ROOT = pathlib.Path(os.environ.get('WORK', '/workspace')); COMFY = ROOT / 'ComfyUI'
SETUP, BOOTED, MARKS = ROOT / 'setup.json', ROOT / 'boot.ok', ROOT / 'marks'

HF = 'https://huggingface.co/'
MODELS = [  # 폴더, 파일 이름, 주소(버전 고정), 크기(바이트), sha256. 12-29에 성공한 파일과 같은 것만 받는다
 ('diffusion_models', 'qwen-image-2512-Q4_K_M.gguf', HF+'unsloth/Qwen-Image-2512-GGUF/resolve/899597deea5b6e8593a021684b4571e06b59ebea/qwen-image-2512-Q4_K_M.gguf', 13299575328, '134aa66a4cb27b46e7528486a37d87736a03e48cea6ba88e5de2068543ec6bcc'),
 ('diffusion_models', 'z_image_turbo-Q4_K_M.gguf', HF+'jayn7/Z-Image-Turbo-GGUF/resolve/6e2dff8e3abd78051c1211fb5833a03818a2f3cc/z_image_turbo-Q4_K_M.gguf', 4981532736, '745ec270db042409fde084d6b5cfccabf214a7fe5a494edf994a391125656afd'),
 ('clip', 'Qwen2.5-VL-7B-Instruct-Q4_K_M.gguf', HF+'unsloth/Qwen2.5-VL-7B-Instruct-GGUF/resolve/68bb8bc4b7df5289c143aaec0ab477a7d4051aab/Qwen2.5-VL-7B-Instruct-Q4_K_M.gguf', 4683072384, 'd16776dcd9a28d42758c2958ed3a752aabf20a305252cd64ff2be72b4a78c503'),
 ('clip', 'Qwen_3_4b-imatrix-IQ4_XS.gguf', HF+'worstplayer/Z-Image_Qwen_3_4b_text_encoder_GGUF/resolve/be61e80900a2c05a7d6c43a2834c46821ec7325c/Qwen_3_4b-imatrix-IQ4_XS.gguf', 2270751136, '44ab0366e0a805e1b10adc78304e301184a2e86a20fa9897c5d81e418eb4340a'),
 ('vae', 'qwen_image_vae.safetensors', HF+'Comfy-Org/Qwen-Image/resolve/1f12b17be14c89b026c51a91d67c32f84bb047bc/split_files/vae/qwen_image_vae.safetensors', 253806246, 'a70580f0213e67967ee9c95f05bb400e8fb08307e017a924bf3441223e023d1f'),
 ('vae', 'ae.safetensors', HF+'Comfy-Org/Z-Image-Turbo/resolve/6fc90a3b1b653e935a0d175e260736de25b84df5/split_files/vae/ae.safetensors', 335304388, 'afc8e28272cd15db3919bacdb6918ce9c1ed22e96cb12c4d5ed0fba823529e38'),
 ('model_patches', 'qwen_image_canny_diffsynth_controlnet.safetensors', HF+'Comfy-Org/Qwen-Image-DiffSynth-ControlNets/resolve/5ad28a1b22cd0d947b59226c4b569d293eb695ef/split_files/model_patches/qwen_image_canny_diffsynth_controlnet.safetensors', 2266838080, '16f54f5c3c84cb213eba98d304e7486816a39b2891715c662024f40192093429'),
 ('loras', 'Qwen-Image-2512-Lightning-4steps-V1.0-fp32.safetensors', HF+'lightx2v/Qwen-Image-2512-Lightning/resolve/4609161e308ce82018a42c2a0c9b107e865bb751/Qwen-Image-2512-Lightning-4steps-V1.0-fp32.safetensors', 1698951104, 'ad12117461cb41e2ea637fec8df6392ce8e8550c47fbe2b829ed3deb98262066'),
 ('ultralytics/bbox', 'yolov8n-face.pt', HF+'Bingsu/adetailer/resolve/53cc19de382014514d9d4038601d261a7faa9b7b/face_yolov8n.pt', 6230011, '70b640f8f60b1cf0dcc72f30caf3da9495eb2fb6509da48c53374ad6806e6a9c'),
 ('sams', 'sam_vit_b_01ec64.pth', 'https://dl.fbaipublicfiles.com/segment_anything/sam_vit_b_01ec64.pth', 375042383, '')]

SOURCE = 'comfyanonymous/ComfyUI@908b255d84823bcd8449ce149bdd1ef3706a6490'  # v0.50.0
PACKS = {  # 맥에 설치된 것과 같은 버전으로 고정
 'ComfyUI-GGUF': 'city96/ComfyUI-GGUF@6ea2651e7df66d7585f6ffee804b20e92fb38b8a',
 'ComfyUI-Impact-Pack': 'ltdrdata/ComfyUI-Impact-Pack@d85521874f1f6491379840b87df31cb281b057e4',
 'ComfyUI-Impact-Subpack': 'ltdrdata/ComfyUI-Impact-Subpack@31b729aaa8d5e5c183e2d5b942064a204eec2d34',
 'ComfyUI-Inpaint-CropAndStitch': 'lquesada/ComfyUI-Inpaint-CropAndStitch@6005efc02f7745649118edd89cdd084c2b9bd3ae',
 'ComfyUI-KJNodes': 'kijai/ComfyUI-KJNodes@01cec8f4519e35fdbd4f3e40c8e72bcf3fe692db',
 'RES4LYF': 'ClownsharkBatwing/RES4LYF@0dd475a83a2dfc9a5c40eb5fa0ccacdf62c74800',
 'comfyui_controlnet_aux': 'Fannovel16/comfyui_controlnet_aux@31f5a0558a8453ba1305d5fc10b4f75ed8f82b7c',
 'masquerade-nodes-comfyui': 'BadCafeCode/masquerade-nodes-comfyui@432cb4d146a391b387a0cd25ace824328b5b61cf',
 'rgthree-comfy': 'rgthree/rgthree-comfy@274be266c91a00b99123230ba6b7cba210e48fd5'}
BYPASS = 'cebeuq/Synthid-Bypass', 'c45d3bddc33d71ef925521f65e8ca9439c8a7efa', 'custom_nodes/Comfyui-SynthidBypass/', ('__init__.py', 'segs_detailer_modelswap.py', 'requirements.txt', 'README.md')
SKIP = {'RES4LYF': ('example_workflows/', 'workflows/'), 'comfyui_controlnet_aux': ('examples/',), 'ComfyUI-Inpaint-CropAndStitch': ('example_workflows/',)}  # 예제 그림
UV = 'uv==0.14.0'


# ───────── 설치기(별도 프로세스) ─────────
class Stop(Exception): '다시 시도해도 소용없는 오류'

CHUNK = 16 << 20
def grab(files, base, procs=max(2, min(8, os.cpu_count() or 2)), threads=5):
    """파일마다 16MB 조각으로 나눠 여러 연결로 한꺼번에 받는다. 끊기면 그 자리부터, 설치기가 죽었다 살아나도 받은 조각은 건너뛴다."""
    mp = multiprocessing.get_context('fork'); todo = []; boss = os.getpid(); left = mp.Array('q', len(files)); got = mp.Value('q', 0); nxt = mp.Value('i', 0); bad = mp.Array('c', 400)
    for f, (d, n, _, size, _) in enumerate(files):
        p = base / d / n; p.parent.mkdir(parents=True, exist_ok=True); part, ok = p.with_name(n + '.part'), p.with_name(n + '.part.ok')
        if p.exists() and p.stat().st_size == size: got.value += size; continue
        have = {int(x) for x in ok.read_text().split()} if ok.exists() and part.exists() else set()
        with open(part, 'ab') as h: h.truncate(size)
        need = [a for a in range(0, size, CHUNK) if a not in have]; left[f] = len(need); got.value += size - sum(min(CHUNK, size - a) for a in need)
        if not need: finish(p, part, ok, size)
        todo += [(f, a, min(CHUNK, size - a)) for a in need]
    todo.sort(key=lambda t: files[t[0]][3])  # 작은 파일부터

    def work():
        urls, locks = {}, [threading.Lock() for _ in files]
        def where(f):  # 다운로드 주소로 넘겨받으면서, 성공했을 때와 같은 파일인지 확인한다
            with locks[f]:
                if f in urls: return urls[f]
                u, sha = files[f][2], files[f][4]
                for _ in range(6):
                    q = urllib.parse.urlsplit(u); c = (http.client.HTTPSConnection if q.scheme == 'https' else http.client.HTTPConnection)(q.netloc, timeout=20)
                    c.request('HEAD', q.path + ('?' + q.query if q.query else ''), headers={'User-Agent': 'model-fetch/1'}); r = c.getresponse(); tag = (r.getheader('X-Linked-ETag') or '').strip('"'); to = r.getheader('Location'); c.close()
                    if sha and tag and tag != sha: raise Stop(f'모델 파일이 바뀌었습니다: {files[f][1]}')
                    if r.status in (301, 302, 303, 307, 308): u = urllib.parse.urljoin(u, to)
                    if r.status == 200 or tag and to: urls[f] = u; return u  # 확인 값이 붙은 응답 다음 주소가 실제 파일
                    if to: continue
                    raise OSError(f'HTTP {r.status}')
                raise OSError('주소가 계속 넘어갑니다')
        def loop():
            conns, buf = {}, memoryview(bytearray(1 << 20))
            def one(f, a, n):
                d, name, _, size, _ = files[f]; fd = os.open(base / d / (name + '.part'), os.O_WRONLY); at = tries = 0
                try:
                    while at < n:
                        host = None
                        try:
                            u = where(f); q = urllib.parse.urlsplit(u); host = q.scheme, q.netloc
                            c = conns.get(host) or conns.setdefault(host, (http.client.HTTPSConnection if q.scheme == 'https' else http.client.HTTPConnection)(q.netloc, timeout=20))
                            c.request('GET', q.path + ('?' + q.query if q.query else ''), headers={'Range': f'bytes={a + at}-{a + n - 1}', 'User-Agent': 'model-fetch/1'}); r = c.getresponse()
                            if r.status in (401, 403, 404, 410):
                                with locks[f]: urls.pop(f, None)
                            if r.status != 206: raise OSError(f'HTTP {r.status}')
                            rng = r.getheader('Content-Range', '')
                            if not rng.startswith(f'bytes {a + at}-') or not rng.endswith(f'/{size}'): raise Stop(f'모델 파일 크기가 맞지 않습니다: {name}')
                            t0, b0 = time.time(), at
                            while at < n:
                                k = r.readinto(buf[:n - at])
                                if not k: raise OSError('연결이 끊겼습니다')
                                os.pwrite(fd, buf[:k], a + at); at += k; tries = 0
                                with got.get_lock(): got.value += k
                                if time.time() - t0 > 10 and at - b0 < 2_000_000: raise OSError('너무 느린 연결')
                            r.read()
                        except (OSError, http.client.HTTPException, ssl.SSLError) as e:
                            if getattr(e, 'errno', None) == errno.ENOSPC: raise Stop('서버 저장 공간이 부족합니다.')
                            c = conns.pop(host, None); c and c.close(); tries += 1
                            print('받기 다시', name, a, at, tries, repr(e)[:160], flush=True)
                            if tries > 9: raise Stop(f'모델을 받지 못했습니다: {name}')
                            time.sleep(min(12, .4 * 2 ** tries))
                finally: os.close(fd)
            while not bad.value and os.getppid() == boss:
                with nxt.get_lock(): i = nxt.value; nxt.value += 1
                if i >= len(todo): return
                f, a, n = todo[i]; d, name, _, size, _ = files[f]; p = base / d / name; ok = p.with_name(name + '.part.ok')
                try:
                    one(f, a, n)
                    with open(ok, 'a') as h: h.write(f'{a}\n')
                    with left.get_lock(): left[f] -= 1; last = left[f] == 0
                    if last: finish(p, p.with_name(name + '.part'), ok, size)
                except Exception as e: bad.value = (str(e) if isinstance(e, Stop) else '모델을 받지 못했습니다.').encode()[:399]; print('받기 실패', repr(e), flush=True)
        ts = [threading.Thread(target=loop) for _ in range(threads)]; [t.start() for t in ts]; [t.join() for t in ts]
    ps = [mp.Process(target=work, daemon=True) for _ in range(procs)]; [p.start() for p in ps]
    def done():
        if bad.value: raise Stop(bad.value.decode(errors='ignore'))
        if any(p.is_alive() for p in ps): return False
        if any((base / d / n).stat().st_size != z if (base / d / n).exists() else True for d, n, _, z, _ in files): raise Stop('모델 파일을 모두 받지 못했습니다.')
        return True
    return got, done

def finish(p, part, ok, size):
    if part.stat().st_size != size: raise Stop(f'모델 파일 크기가 맞지 않습니다: {p.name}')
    part.rename(p); ok.unlink(missing_ok=True); print(f'{time.time() - START:.0f}초 모델 완료 {p.name}', flush=True)

def once(name, f, tries=4):  # 한 번 끝낸 일은 표시해 두고, 실패하면 몇 번 더 해 본다
    if (MARKS / name).exists(): return
    for k in range(tries):
        try: f(); (MARKS / name).touch(); print(f'{time.time() - START:.0f}초 끝 {name}', flush=True); return
        except Exception as e:
            print('다시', name, repr(e)[:300], flush=True)
            if k == tries - 1: raise Stop(f'{name} 단계에서 실패했습니다.')
            time.sleep(1.5 * (k + 1))

def unpack(repo, dst, skip=(), only=''):
    with urllib.request.urlopen(urllib.request.Request('https://codeload.github.com/' + repo.replace('@', '/tar.gz/'), headers={'User-Agent': 'model-fetch/1'}), timeout=30) as r, tarfile.open(fileobj=r, mode='r|gz') as t:
        for m in t:
            n = m.name.split('/', 1)[1] if '/' in m.name else ''
            if not n.startswith(only) or not n[len(only):] or n.startswith(skip or '\0'): continue
            m.name = n[len(only):]; t.extract(m, dst, filter='data')

def bypass():
    repo, sha, sub, names = BYPASS; dst = COMFY / 'custom_nodes/Comfyui-SynthidBypass'; dst.mkdir(parents=True, exist_ok=True)
    try:  # 저장소 전체는 예제 그림 때문에 200MB라 필요한 파일 4개만 받는다
        for n in names:
            with urllib.request.urlopen(f'https://raw.githubusercontent.com/{repo}/{sha}/{sub}{n}', timeout=20) as r: (dst / n).write_bytes(r.read())
    except Exception as e: print('하나씩 받기 실패, 전체로', repr(e)[:200], flush=True); unpack(f'{repo}@{sha}', dst, only=sub)

def cmd(line):
    def f(): subprocess.run(['/bin/bash', '-c', line], check=True, stdout=open(ROOT / 'setup-cmd.log', 'ab'), stderr=subprocess.STDOUT)
    return f

def setup():
    MARKS.mkdir(parents=True, exist_ok=True); nodes = COMFY / 'custom_nodes'; state = {'got': 0, 'total': sum(m[3] for m in MODELS), 'env': False, 'models': False, 'error': None}
    def note(**k):
        state.update(k); t = SETUP.with_suffix('.tmp'); t.write_text(json.dumps(state)); t.replace(SETUP)
    got, done = grab(MODELS, COMFY / 'models')  # 프로세스를 나누는 일이라 스레드보다 먼저 한다
    def pip():
        while not BOOTED.exists(): time.sleep(.1)  # 화면 쪽 설치와 겹치지 않게
        once('프로그램 설치', cmd(f'python3 -m pip install -q --break-system-packages --root-user-action=ignore --disable-pip-version-check {UV} && python3 -m uv pip install --system --break-system-packages --no-deps --torch-backend cu126 -r {HERE}/lock.txt'))
    jobs = [pip, lambda: once('기본 프로그램 설치', cmd('export DEBIAN_FRONTEND=noninteractive; apt-get update -qq -o Acquire::Retries=3 && apt-get install -y -qq --no-install-recommends -o Acquire::Retries=3 gcc libc6-dev libgl1 libglib2.0-0 libegl1 libgles2')),
            lambda: once('ComfyUI 받기', lambda: unpack(SOURCE, COMFY)), lambda: once('노드 Comfyui-SynthidBypass', bypass)]
    jobs += [lambda n=n, r=r: once('노드 ' + n, lambda: unpack(r, nodes / n, SKIP.get(n, ()))) for n, r in PACKS.items()]
    errs = []
    def safe(f):
        try: f()
        except Exception as e: errs.append(str(e) if isinstance(e, Stop) else '서버 준비에 실패했습니다.'); print('설치 실패', repr(e), flush=True)
    ts = [threading.Thread(target=safe, args=(f,), daemon=True) for f in jobs]; [t.start() for t in ts]
    while True:
        try: m = done()
        except Stop as e: errs.append(str(e)); m = False
        note(got=got.value, models=m, env=not errs and not any(t.is_alive() for t in ts), error=errs[0] if errs else None)
        if errs: [p.terminate() for p in multiprocessing.active_children()]; sys.stdout.flush(); os._exit(1)
        if state['models'] and state['env']: print(f'{time.time() - START:.0f}초 설치 끝', flush=True); return
        time.sleep(.4)

def spawn():
    ROOT.mkdir(parents=True, exist_ok=True); SETUP.unlink(missing_ok=True); return subprocess.Popen([sys.executable, str(HERE / 'server.py'), 'setup'], stdout=open(ROOT / 'setup.log', 'ab'), stderr=subprocess.STDOUT)

if __name__ == '__main__' and sys.argv[1:] == ['setup']: setup(); sys.exit()


# ───────── 여기부터 화면 서버 ─────────
KEY = os.environ.get('APP_KEY', '')
if len(KEY) < 16: sys.exit('APP_KEY가 없습니다. 접속 키 없이는 켜지 않습니다.')
installer = None if os.environ.get('SKIP_INSTALL') else spawn()  # 무엇보다 먼저 모델부터 받기 시작한다
try:
    import aiohttp; from aiohttp import web; from PIL import Image, ImageOps
except ImportError:
    for k in range(4):  # 잠깐 끊긴 것이면 다시
        if not subprocess.call([sys.executable, '-m', 'pip', 'install', '-q', '--break-system-packages', '--root-user-action=ignore', '--disable-pip-version-check', '-c', str(HERE / 'lock.txt'), 'aiohttp', 'pillow']): break
        time.sleep(2)
    import importlib; importlib.invalidate_caches()
    import aiohttp; from aiohttp import web; from PIL import Image, ImageOps
import asyncio
if installer: BOOTED.touch()

API = os.environ.get('COMFY_URL', 'http://127.0.0.1:8188')
MAX_SIDE, MAX_BYTES = 2048, 30_000_000
boot = {'ready': False, 'pct': 0, 'stage': '서버를 켜는 중', 'eta': None}
jobs, order, seen = {}, [], {'t': time.time()}
WAIT = ROOT / 'waiting'  # 준비가 끝나기 전에 올린 사진을 두는 곳
LEAD = 60  # 준비 중에 올린 사진: 0~60%는 서버 준비, 60~100%는 변환


# ───────── 켜기 ─────────
async def bring_up():
    """설치기가 적는 진행 상황을 읽는다. 프로그램 설치가 끝나면 모델을 받는 중이라도 ComfyUI를 켜 두고, 둘 다 끝나면 준비 완료."""
    global installer
    try:
        comfy, up, born, again, past = None, False, None, 0, collections.deque(maxlen=40)
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=3)) as s:
            while True:
                now = time.time(); st = {'got': 1, 'total': 1, 'env': True, 'models': True, 'error': None}
                if installer:
                    try: st = json.loads(SETUP.read_text())
                    except (OSError, ValueError): st = {**st, 'got': 0, 'env': False, 'models': False}
                    if st['error']: raise RuntimeError(st['error'])
                    if installer.poll() not in (None, 0):  # 설치기가 갑자기 죽으면 받던 데부터 한 번 더
                        again += 1
                        if again > 2: raise RuntimeError('서버 준비에 실패했습니다.')
                        installer = await asyncio.to_thread(spawn)
                if st['env'] and not born:
                    born = now
                    if installer: comfy = await asyncio.create_subprocess_exec('python3', 'main.py', '--listen', '127.0.0.1', '--port', '8188', cwd=COMFY, stdout=open(ROOT / 'comfy.log', 'ab'), stderr=subprocess.STDOUT)
                if born and not up:
                    try:
                        async with s.get(API + '/system_stats') as r: up = r.status == 200
                    except (aiohttp.ClientError, asyncio.TimeoutError, OSError): pass
                    if not up and (now - born > 180 or comfy and comfy.returncode is not None): raise RuntimeError('변환 프로그램이 켜지지 않았습니다.')
                if up and st['models']: break
                past.append((now, st['got'])); r = st['got'] / st['total']; v = (st['got'] - past[0][1]) / max(.1, now - past[0][0])
                load = 0 if st['models'] else (st['total'] - st['got']) / v if v > 0 and r > .02 else None
                prog = 0 if up else max(3, 25 - (now - born)) if born else max(10, 75 - (now - START)) + 25
                pct = 2 + 84 * r + 6 * bool(st['env']) + 6 * up
                boot.update(pct=min(99, max(boot['pct'] + (.05 if st['models'] else 0), pct)), eta=None if load is None else round(max(load, prog)) + 2,
                            stage='변환 프로그램 켜는 중' if st['models'] else '모델 내려받는 중' if st['got'] else '기본 프로그램 설치 중')
                await asyncio.sleep(.5)
        seen['t'] = time.time(); boot.update(ready=True, pct=100, stage='준비됨', eta=0); print(f'준비 {time.time() - START:.0f}초', flush=True)
        if os.environ.get('WARM', '1' if installer else '') and not any(j['state'] == 'queued' for j in jobs.values()): asyncio.create_task(warm())
    except Exception as e:
        boot.update(stage=str(e) if isinstance(e, RuntimeError) else '서버 준비에 실패했습니다.', failed=True, eta=None); print('boot', repr(e), flush=True)

async def warm():
    """기다리는 사진이 없으면 빈 그림을 한 번 돌려 모델을 GPU에 올려 둔다. 첫 사진이 빨라지고 결과에는 영향이 없다."""
    try:
        (COMFY / 'input').mkdir(parents=True, exist_ok=True); await asyncio.to_thread(Image.new('RGB', (512, 512), (128, 128, 128)).save, COMFY / 'input' / 'warm.png')
        async with aiohttp.ClientSession() as s, s.post(API + '/prompt', json={'prompt': prompt_for({'id': 'warm', 'text': '', 'mark': 'warm'})}) as r: print('warm', r.status, flush=True)
    except Exception as e: print('warm', repr(e), flush=True)


# ───────── 변환 ─────────
BASE = json.loads((HERE / 'prompt.json').read_text(encoding='utf-8'))
WEIGHT = {'3': 30, '605': 8, '607': 8, '401': 4, '9': 3, '8': 3, '61': 4, '592': 6}
TOTAL = sum(WEIGHT.get(k, 1) for k in BASE)

# 화면에 보여 줄 단계 이름. 워크플로의 노드 번호마다 하나씩
STEPS = {'11': '사진 불러오는 중', '520': '사진 크기 확인하는 중', '595': '변환 세기 정하는 중', '605': '이미지 모델 불러오는 중', '608': '언어 모델 불러오는 중', '564': 'LoRA 적용하는 중',
         '6': '모델 설정 맞추는 중', '401': '윤곽 제어 모델 불러오는 중', '12': 'VAE 불러오는 중', '551': '윤곽선 찾는 중', '552': '윤곽선 맞추는 중', '9': '지시문 읽는 중', '10': '피할 표현 읽는 중',
         '8': '사진 분석하는 중', '3': '사진 다시 그리는 중', '61': '이미지로 바꾸는 중', '568': '원본 크기로 맞추는 중', '575': '결과 크기 확인하는 중', '576': '크기 다시 맞추는 중',
         '516': '얼굴 찾기 모델 불러오는 중', '612': '얼굴 영역 모델 불러오는 중', '613': '얼굴 찾는 중', '606': '다듬기 모델 불러오는 중', '607': '다듬기 언어 모델 불러오는 중', '582': '다듬기 VAE 불러오는 중',
         '583': '다듬기 지시문 읽는 중', '581': '다듬기에서 피할 표현 읽는 중', '592': '세부 다듬는 중', '574': '다듬은 부분 합치는 중', '543': '얼굴 위치 확인하는 중', '553': '얼굴 영역 나누는 중',
         '554': '얼굴 영역 합치는 중', '541': '얼굴 부분 잘라내는 중', '545': '미리보기 만드는 중', '62': '결과 저장하는 중'}

SEEDS = {k: BASE[k]['inputs']['seed'] for k in ('3', '592')}; used = set()

def prompt_for(job):
    """원본 워크플로에서 바꾸는 것은 사진 이름, 지시문(기계·팻말 글자), 시드, 저장 이름뿐이다."""
    p = json.loads(json.dumps(BASE)); t = job['text']
    p['11']['inputs']['image'] = job['id'] + '.png'
    # 12-29에 글자가 제대로 나온 문장과 같은 꼴
    p['9']['inputs']['text'] = 'a photo of an industrial machine in a factory workshop, ' + (f'a white paper sign with the black bold {"lowercase " if t.islower() else ""}text "{t}", ' if t else '') + 'sharp realistic photo'
    p['10']['inputs']['text'] = 'blurry, distorted text, misspelled text'
    # 시드 설정이 '실행 뒤 무작위'이므로 원본처럼 첫 변환은 저장된 시드로, 같은 사진을 다시 하면 새 시드로 돌린다
    for k in SEEDS: p[k]['inputs']['seed'] = SEEDS[k] if job['mark'] not in used else random.randrange(2**50)
    p['62']['inputs']['filename_prefix'] = 'web_' + job['id']
    return p

def guess(job):
    past = [j['sec'] / j['mp'] for j in jobs.values() if j.get('sec')]
    return (sum(past) / len(past) if past else 40) * job['mp'] + 2

async def run(job):
    job.update(state='running', stage='변환 준비하는 중', steps=[], t0=time.time()); done, now = set(), None; cid = uuid.uuid4().hex
    try:
        (COMFY / 'input').mkdir(parents=True, exist_ok=True); await asyncio.to_thread(shutil.move, WAIT / (job['id'] + '.png'), COMFY / 'input' / (job['id'] + '.png'))
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=600)) as s, s.ws_connect(f'{API}/ws?clientId={cid}') as ws:
            async with s.post(API + '/prompt', json={'prompt': prompt_for(job), 'client_id': cid}) as r:
                if r.status != 200: print('prompt', (await r.text())[:600], flush=True); raise RuntimeError('변환 설정이 맞지 않습니다.')
                pid = job['pid'] = (await r.json())['prompt_id']
            def bump(part=0):
                w = sum(WEIGHT.get(n, 1) for n in done) + part
                job['pct'] = max(job['pct'], min(99, 3 + 96 * w / TOTAL))
            async for m in ws:
                if m.type != aiohttp.WSMsgType.TEXT: continue
                d = json.loads(m.data); k, v = d['type'], d.get('data', {})
                if v.get('prompt_id') not in (None, pid): continue
                if k == 'execution_cached': done |= set(v['nodes']) & set(BASE); bump()
                elif k == 'executing' and v.get('prompt_id') == pid:
                    if now: done.add(now)
                    now = v.get('node'); bump()
                    if now in STEPS: job['stage'] = STEPS[now]; job['steps'].append(STEPS[now])
                    if now is None: break
                elif k == 'progress' and v.get('node') in BASE:
                    bump(WEIGHT.get(v['node'], 1) * v['value'] / max(1, v['max']))
                    if v['node'] in ('3', '592') and job['steps'] and v['node'] == now: job['steps'][-1] = job['stage'] = f"{STEPS[now]} {v['value']}/{v['max']}"
                elif k == 'execution_success': break
                elif k == 'execution_interrupted': raise asyncio.CancelledError
                elif k == 'execution_error':
                    print('error', v.get('node_type'), str(v.get('exception_message'))[:600], flush=True)
                    raise RuntimeError('서버 메모리가 부족합니다. 더 작은 사진으로 해 주세요.' if 'memory' in str(v.get('exception_message')).lower() else '변환 중에 오류가 났습니다. 다시 시도해 주세요.')
            async with s.get(f'{API}/history/{pid}') as r: out = (await r.json())[pid]['outputs']['62']['images'][0]
            async with s.get(API + '/view', params={k: out[k] for k in ('filename', 'subfolder', 'type')}) as r: job['png'] = await r.read()
        used.add(job['mark']); job.update(state='done', pct=100, stage='완성', sec=round(time.time() - job['t0'], 1), end=time.time())
    except asyncio.CancelledError: job['state'] = 'cancelled'
    except Exception as e:
        print('job', repr(e), flush=True); job.update(state='error', error=str(e) if isinstance(e, RuntimeError) else '변환 서버와 연결이 끊겼습니다. 다시 시도해 주세요.')
    finally: seen['t'] = time.time(); (COMFY / 'input' / (job['id'] + '.png')).unlink(missing_ok=True)

async def worker(q):
    while True:
        job = jobs.get(await q.get())
        while job and job['state'] == 'queued' and not boot['ready']:
            if boot.get('failed'): job.update(state='error', error='서버 준비에 실패했습니다. 디스코드에서 종료한 뒤 다시 켜 주세요.')
            await asyncio.sleep(.5)
        if job and job['state'] == 'queued': await run(job)


# ───────── 웹 ─────────
err = lambda m, s=400: web.json_response({'error': m}, status=s)

@web.middleware
async def guard(req, handler):
    if req.path.startswith('/api/') and not hmac.compare_digest(req.headers.get('X-Key', '').encode(), KEY.encode()):
        await asyncio.sleep(.8); return err('접속 키가 맞지 않습니다.', 401)
    r = await handler(req); r.headers.update({'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer', 'X-Robots-Tag': 'noindex'}); return r

async def page(_): return web.FileResponse(HERE / 'index.html')
async def health(_): return web.Response(text='ok')
async def state(_):
    busy = any(j['state'] in ('queued', 'running') for j in jobs.values())
    # 화면이 닫혀 있어 아무도 받아 가지 않은 결과. 디스코드 봇이 대신 보낸다
    left = [{'id': j['id'], 'sec': j['sec']} for j in jobs.values() if j['state'] == 'done' and not j.get('taken') and time.time() - j['end'] > float(os.environ.get('HOLD', 12))]
    return web.json_response({**boot, 'pct': round(boot['pct'], 1), 'idle': 0 if busy else int(time.time() - seen['t']), 'left': left})

async def convert(req):
    if boot.get('failed'): return err('서버 준비에 실패했습니다. 디스코드에서 종료한 뒤 다시 켜 주세요.', 503)
    raw, text = None, ''
    async for part in await req.multipart():
        if part.name == 'image': raw = await part.read(decode=False)
        elif part.name == 'text': text = await part.text()
    if not raw: return err('사진이 없습니다.')
    if len(raw) > MAX_BYTES: return err('30MB보다 작은 사진을 올려 주세요.', 413)
    def prep():
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(raw))); im.load()
        if im.mode in ('RGBA', 'LA', 'P'): im = im.convert('RGBA'); bg = Image.new('RGBA', im.size, 'white'); bg.alpha_composite(im); im = bg
        im = im.convert('RGB'); im.thumbnail((MAX_SIDE, MAX_SIDE), Image.LANCZOS); return im
    try: im = await asyncio.to_thread(prep)
    except Exception: return err('열 수 없는 사진입니다. JPG나 PNG로 올려 주세요.')
    if min(im.size) < 64: return err('사진이 너무 작습니다.')
    id = uuid.uuid4().hex; WAIT.mkdir(parents=True, exist_ok=True)
    await asyncio.to_thread(im.save, WAIT / f'{id}.png')
    text = ''.join(c for c in text if c.isprintable() and c not in '"\\').strip()[:40]
    jobs[id] = {'id': id, 'mark': hashlib.sha256(raw + text.encode()).hexdigest(), 'state': 'queued', 'pct': 0, 'stage': '차례를 기다리는 중', 'text': text, 'mp': im.width * im.height / 1e6, 'early': not boot['ready']}
    order.append(id); seen['t'] = time.time()
    while len(order) > 30: jobs.pop(order.pop(0), None)
    req.app['q'].put_nowait(id); return web.json_response({'id': id})

def find(req):
    j = jobs.get(req.match_info['id'])
    if not j: raise web.HTTPNotFound(text='{"error":"없는 작업입니다."}', content_type='application/json')
    return j
async def job(req):
    j = find(req); r = {k: j[k] for k in ('state', 'pct', 'stage', 'steps', 'error', 'sec') if k in j}
    r['eta'] = max(1, round(guess(j) - (time.time() - j['t0']))) if j['state'] == 'running' else None
    if j['early']:
        if j['state'] == 'queued': r.update(pct=LEAD * boot['pct'] / 100, stage=boot['stage'] if not boot['ready'] else j['stage'], eta=round(boot['eta'] + guess(j)) if boot['eta'] is not None else None)
        else: r['pct'] = LEAD + (100 - LEAD) * r['pct'] / 100
    r['pct'] = round(r['pct'], 1)
    return web.json_response(r)
async def result(req):
    j = find(req)
    if not j.get('png'): return err('아직 결과가 없습니다.', 404)
    if 'dm' not in req.query: j['taken'] = True  # 봇이 가져간 것은 전송까지 성공해야 끝이므로 여기서 표시하지 않는다
    return web.Response(body=j['png'], content_type='image/png')
async def cancel(req):
    j = find(req)
    if j['state'] == 'queued': j['state'] = 'cancelled'
    elif j['state'] == 'running' and j.get('pid'):
        async with aiohttp.ClientSession() as s: await s.post(API + '/interrupt', json={'prompt_id': j['pid']})
    return web.json_response({'ok': True})

async def up(app):
    app['q'] = asyncio.Queue(); app['t'] = [asyncio.create_task(bring_up()), asyncio.create_task(worker(app['q']))]
app = web.Application(middlewares=[guard], client_max_size=MAX_BYTES + 1_000_000)
app.add_routes([web.get('/', page), web.get('/healthz', health), web.get('/api/state', state), web.post('/api/convert', convert),
                web.get('/api/jobs/{id}', job), web.get('/api/jobs/{id}/result', result), web.delete('/api/jobs/{id}', cancel)])
app.on_startup.append(up)
if __name__ == '__main__': web.run_app(app, host=os.environ.get('HOST', '0.0.0.0'), port=int(os.environ.get('PORT', 8000)), print=lambda *_: print('web up', flush=True))
