"""gcube 컨테이너 안에서 도는 서버. 화면을 먼저 띄우고, 뒤에서 ComfyUI를 설치·실행한 뒤 변환 요청을 중계한다."""
import asyncio, hmac, io, json, os, pathlib, random, shutil, subprocess, sys, time, uuid
try:
    import aiohttp; from aiohttp import web; from PIL import Image, ImageOps
except ImportError:
    subprocess.check_call([sys.executable, '-m', 'pip', 'install', '-q', '--break-system-packages', 'aiohttp', 'pillow'])
    os.execv(sys.executable, [sys.executable, *sys.argv])

HERE = pathlib.Path(__file__).parent
ROOT = pathlib.Path(os.environ.get('WORK', '/workspace')); COMFY = ROOT / 'ComfyUI'
API = os.environ.get('COMFY_URL', 'http://127.0.0.1:8188')
KEY = os.environ.get('APP_KEY', '')
if len(KEY) < 16: sys.exit('APP_KEY가 없습니다. 접속 키 없이는 켜지 않습니다.')
MAX_SIDE, MAX_BYTES = 2048, 30_000_000
boot = {'ready': False, 'pct': 0, 'stage': '서버를 켜는 중', 'eta': None}
jobs, order, seen = {}, [], {'t': time.time()}
WAIT = ROOT / 'waiting'  # 준비가 끝나기 전에 올린 사진을 두는 곳(ComfyUI 폴더는 설치 전이라 아직 만들면 안 된다)
LEAD = 60  # 준비 중에 올린 사진: 0~60%는 서버 준비, 60~100%는 변환

HF = 'https://huggingface.co/'
MODELS = [  # 폴더, 파일 이름, 주소, 크기(바이트)
 ('diffusion_models', 'qwen-image-2512-Q4_K_M.gguf', HF+'unsloth/Qwen-Image-2512-GGUF/resolve/main/qwen-image-2512-Q4_K_M.gguf', 13299575328),
 ('diffusion_models', 'z_image_turbo-Q4_K_M.gguf', HF+'jayn7/Z-Image-Turbo-GGUF/resolve/main/z_image_turbo-Q4_K_M.gguf', 4981532736),
 ('clip', 'Qwen2.5-VL-7B-Instruct-Q4_K_M.gguf', HF+'unsloth/Qwen2.5-VL-7B-Instruct-GGUF/resolve/main/Qwen2.5-VL-7B-Instruct-Q4_K_M.gguf', 4683072384),
 ('clip', 'Qwen_3_4b-imatrix-IQ4_XS.gguf', HF+'worstplayer/Z-Image_Qwen_3_4b_text_encoder_GGUF/resolve/main/Qwen_3_4b-imatrix-IQ4_XS.gguf', 2270751136),
 ('vae', 'qwen_image_vae.safetensors', HF+'Comfy-Org/Qwen-Image_ComfyUI/resolve/main/split_files/vae/qwen_image_vae.safetensors', 253806246),
 ('vae', 'ae.safetensors', HF+'Comfy-Org/z_image_turbo/resolve/main/split_files/vae/ae.safetensors', 335304388),
 ('model_patches', 'qwen_image_canny_diffsynth_controlnet.safetensors', HF+'Comfy-Org/Qwen-Image-DiffSynth-ControlNets/resolve/main/split_files/model_patches/qwen_image_canny_diffsynth_controlnet.safetensors', 2266838080),
 ('loras', 'Qwen-Image-2512-Lightning-4steps-V1.0-fp32.safetensors', HF+'lightx2v/Qwen-Image-2512-Lightning/resolve/main/Qwen-Image-2512-Lightning-4steps-V1.0-fp32.safetensors', 1698951104),
 ('ultralytics/bbox', 'yolov8n-face.pt', HF+'Bingsu/adetailer/resolve/main/face_yolov8n.pt', 6230011),
 ('sams', 'sam_vit_b_01ec64.pth', 'https://dl.fbaipublicfiles.com/segment_anything/sam_vit_b_01ec64.pth', 375042383)]
PACKS = {  # 맥에 설치된 것과 같은 버전으로 고정
 'ComfyUI-GGUF': 'city96/ComfyUI-GGUF@6ea2651e7df66d7585f6ffee804b20e92fb38b8a',
 'ComfyUI-Impact-Pack': 'ltdrdata/ComfyUI-Impact-Pack@d85521874f1f6491379840b87df31cb281b057e4',
 'ComfyUI-Impact-Subpack': 'ltdrdata/ComfyUI-Impact-Subpack@31b729a',
 'ComfyUI-Inpaint-CropAndStitch': 'lquesada/ComfyUI-Inpaint-CropAndStitch@6005efc02f7745649118edd89cdd084c2b9bd3ae',
 'ComfyUI-KJNodes': 'kijai/ComfyUI-KJNodes@01cec8f4519e35fdbd4f3e40c8e72bcf3fe692db',
 'RES4LYF': 'ClownsharkBatwing/RES4LYF@0dd475a83a2dfc9a5c40eb5fa0ccacdf62c74800',
 'comfyui_controlnet_aux': 'Fannovel16/comfyui_controlnet_aux@31f5a0558a8453ba1305d5fc10b4f75ed8f82b7c',
 'masquerade-nodes-comfyui': 'BadCafeCode/masquerade-nodes-comfyui@432cb4d146a391b387a0cd25ace824328b5b61cf',
 'rgthree-comfy': 'rgthree/rgthree-comfy@274be266c91a00b99123230ba6b7cba210e48fd5'}
PIP = ('gguf sentencepiece protobuf segment-anything scikit-image piexif opencv-python-headless scipy dill matplotlib color-matcher mss '
       'ultralytics>=8.3.162 huggingface_hub filelock python-dateutil mediapipe>=0.8.0 omegaconf addict yacs trimesh rtree albumentations '
       'scikit-learn pywavelets onnxruntime').split()


# ───────── 설치 ─────────
async def sh(cmd, name):
    log = open(ROOT / f'{name}.log', 'ab')
    p = await asyncio.create_subprocess_shell(cmd, stdout=log, stderr=log, executable='/bin/bash')
    if await p.wait(): raise RuntimeError(f'{name} 단계에서 실패했습니다.')

async def install():
    ROOT.mkdir(parents=True, exist_ok=True)
    boot.update(pct=2, stage='기본 프로그램 설치 중')
    await sh('export DEBIAN_FRONTEND=noninteractive; apt-get update -qq && apt-get install -y -qq git aria2 curl ca-certificates libgl1 libglib2.0-0', 'apt')
    if not COMFY.exists(): await sh(f'git clone -q --depth 1 -b v0.50.0 https://github.com/comfyanonymous/ComfyUI.git {COMFY}', 'git')
    boot.update(pct=8, stage='모델 내려받는 중')
    nodes = COMFY / 'custom_nodes'
    get = lambda repo, dst, strip=1, sub='': f'mkdir -p {dst} && curl -fsSL --retry 4 https://codeload.github.com/{repo.replace("@", "/tar.gz/")} | tar -xz -C {dst} --strip-components={strip} {sub}'
    packs = [sh(get(r, nodes / n), 'pack-' + n) for n, r in PACKS.items() if not (nodes / n).exists()]
    if not (nodes / 'Comfyui-SynthidBypass').exists():
        sha = 'c45d3bddc33d71ef925521f65e8ca9439c8a7efa'
        packs.append(sh(get(f'{"cebeuq/Synthid-Bypass"}@{sha}', nodes / 'Comfyui-SynthidBypass', 3, f'--wildcards "*/custom_nodes/Comfyui-SynthidBypass/*"'), 'pack-bypass'))
    lines = []
    for d, n, u, _ in MODELS:
        (COMFY / 'models' / d).mkdir(parents=True, exist_ok=True); lines += [u, f'  dir={COMFY}/models/{d}', f'  out={n}']
    (ROOT / 'dl.txt').write_text('\n'.join(lines) + '\n')
    async def models():
        for k in range(3):
            try: await sh(f'aria2c -i {ROOT}/dl.txt -j 5 -x 8 -s 8 -k 20M -c --auto-file-renaming=false --file-allocation=none --console-log-level=warn --max-tries=8 --retry-wait=3', 'models')
            except RuntimeError:
                if k == 2: raise
                continue
            bad = [n for d, n, _, s in MODELS if (COMFY / 'models' / d / n).stat().st_size != s]
            if not bad: return
        raise RuntimeError('모델 파일 크기가 맞지 않습니다: ' + ', '.join(bad))
    pins = '; '.join(["import importlib.metadata as m", "print('\\n'.join(p+'=='+m.version(p) for p in ('torch','torchvision','torchaudio') if any(d.metadata['Name']==p for d in m.distributions())))"])
    pip = sh(f'''python3 -c "{pins}" > {ROOT}/pins.txt; python3 -m pip install -q --break-system-packages uv && python3 -m uv pip install --system --break-system-packages --torch-backend cu126 -c {ROOT}/pins.txt 'torch==2.14.1' torchvision torchaudio -r {COMFY}/requirements.txt {" ".join(f"'{x}'" for x in PIP)}''', 'pip')
    total = sum(m[3] for m in MODELS)
    async def meter():
        t0 = time.time()
        while True:
            got = sum(f.stat().st_blocks * 512 for d, n, _, _ in MODELS if (f := COMFY / 'models' / d / n).exists())
            r = min(1, got / total); el = time.time() - t0
            boot.update(pct=8 + 78 * r, eta=int(el * (1 - r) / r + 45) if r > .02 else None); await asyncio.sleep(1)
    m = asyncio.create_task(meter())
    try: await asyncio.gather(models(), pip, *packs)
    finally: m.cancel()

async def bring_up():
    try:
        if not os.environ.get('SKIP_INSTALL'):
            await install(); boot.update(pct=88, stage='변환 프로그램 켜는 중', eta=30)
            log = open(ROOT / 'comfy.log', 'ab')
            await asyncio.create_subprocess_exec('python3', 'main.py', '--listen', '127.0.0.1', '--port', '8188', cwd=COMFY, stdout=log, stderr=log)
        async with aiohttp.ClientSession() as s:
            for _ in range(180):
                try:
                    async with s.get(API + '/system_stats', timeout=aiohttp.ClientTimeout(total=3)) as r:
                        if r.status == 200: break
                except Exception: pass
                boot['pct'] = min(99, boot['pct'] + .3); await asyncio.sleep(1)
            else: raise RuntimeError('변환 프로그램이 켜지지 않았습니다.')
        seen['t'] = time.time(); boot.update(ready=True, pct=100, stage='준비됨', eta=0)
    except Exception as e:
        boot.update(stage=str(e) if isinstance(e, RuntimeError) else '서버 준비에 실패했습니다.', failed=True, eta=None); print('boot', repr(e), flush=True)


# ───────── 변환 ─────────
BASE = json.loads((HERE / 'prompt.json').read_text(encoding='utf-8'))
WEIGHT = {'3': 30, '605': 8, '607': 8, '401': 4, '9': 3, '8': 3, '61': 4, '592': 6}
TOTAL = sum(WEIGHT.get(k, 1) for k in BASE)

def prompt_for(job):
    p = json.loads(json.dumps(BASE)); t = job['text']
    p['11']['inputs']['image'] = job['id'] + '.png'
    p['9']['inputs']['text'] = 'a sharp realistic photo of industrial machinery in a factory' + (f', a white paper sign with the black bold text "{t}"' if t else '')
    p['10']['inputs']['text'] = 'blurry, distorted text, misspelled text'
    p['3']['inputs']['seed'] = p['592']['inputs']['seed'] = random.randrange(2**48)
    p['62']['inputs']['filename_prefix'] = 'web_' + job['id']
    return p

def guess(job):
    past = [j['sec'] / j['mp'] for j in jobs.values() if j.get('sec')]
    return (sum(past) / len(past) if past else 40) * job['mp'] + 2

async def run(job):
    job.update(state='running', stage='사진 읽는 중', t0=time.time()); done, now = set(), None; cid = uuid.uuid4().hex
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
                    job['stage'] = '다시 그리는 중' if now == '3' else '마무리하는 중' if '3' in done else '사진 읽는 중'
                    if now is None: break
                elif k == 'progress' and v.get('node') in BASE: bump(WEIGHT.get(v['node'], 1) * v['value'] / max(1, v['max']))
                elif k == 'execution_success': break
                elif k == 'execution_interrupted': raise asyncio.CancelledError
                elif k == 'execution_error':
                    print('error', v.get('node_type'), str(v.get('exception_message'))[:600], flush=True)
                    raise RuntimeError('서버 메모리가 부족합니다. 더 작은 사진으로 해 주세요.' if 'memory' in str(v.get('exception_message')).lower() else '변환 중에 오류가 났습니다. 다시 시도해 주세요.')
            async with s.get(f'{API}/history/{pid}') as r: out = (await r.json())[pid]['outputs']['62']['images'][0]
            async with s.get(API + '/view', params={k: out[k] for k in ('filename', 'subfolder', 'type')}) as r: job['png'] = await r.read()
        job.update(state='done', pct=100, stage='완성', sec=round(time.time() - job['t0'], 1), end=time.time())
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
    jobs[id] = {'id': id, 'state': 'queued', 'pct': 0, 'stage': '차례를 기다리는 중', 'text': text, 'mp': im.width * im.height / 1e6, 'early': not boot['ready']}
    order.append(id); seen['t'] = time.time()
    while len(order) > 30: jobs.pop(order.pop(0), None)
    req.app['q'].put_nowait(id); return web.json_response({'id': id})

def find(req):
    j = jobs.get(req.match_info['id'])
    if not j: raise web.HTTPNotFound(text='{"error":"없는 작업입니다."}', content_type='application/json')
    return j
async def job(req):
    j = find(req); r = {k: j[k] for k in ('state', 'pct', 'stage', 'error', 'sec') if k in j}
    r['eta'] = max(1, round(guess(j) - (time.time() - j['t0']))) if j['state'] == 'running' else None
    if j['early']:
        if j['state'] == 'queued': r.update(pct=LEAD * boot['pct'] / 100, stage='서버 준비 중' if not boot['ready'] else j['stage'], eta=round(boot['eta'] + guess(j)) if boot['eta'] is not None else None)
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
