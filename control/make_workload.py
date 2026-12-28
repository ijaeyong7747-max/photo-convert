"""웹 화면·서버 코드를 묶어 gcube 워크로드 설정(workload.yaml)을 만든다. 등록은 하지 않는다.
사용: python make_workload.py <GPU 코드>   (GPU 코드는 gcube gpu list 의 CODE)"""
import base64, io, json, os, pathlib, secrets, sys, tarfile
here = pathlib.Path(__file__).parent; webdir = here.parent / 'web'; conf = here / 'config.json'
c = json.loads(conf.read_text()) if conf.exists() else {}
c.setdefault('key', secrets.token_urlsafe(24)); c.setdefault('ser', ''); c.setdefault('price', 4697); c.setdefault('user', '')
fd = os.open(conf, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600); os.write(fd, json.dumps(c, indent=1).encode()); os.close(fd); os.chmod(conf, 0o600)
buf = io.BytesIO()
with tarfile.open(fileobj=buf, mode='w:gz') as t:
    for n in ('server.py', 'index.html', 'prompt.json'): t.add(webdir / n, n)
    t.add(here / 'lock.txt', 'lock.txt')  # 12-29에 성공했을 때의 프로그램 버전 150개
code = base64.b64encode(buf.getvalue()).decode()
cmd = ("python3 -c \"p='/workspace/app';__import__('tarfile').open(fileobj=__import__('io').BytesIO(__import__('base64').b64decode(__import__('os').environ['BOOT'])),mode='r:gz').extractall(p);"
       "__import__('os').execvp('python3',['python3',p+'/server.py'])\"")
y = {'description': '사진 변환', 'cuda': '12060', 'sharedMemory': 8,
     'containers': [{'containerImage': 'library/python:3.12-slim-bookworm', 'repo': 'docker.io', 'port': 8000, 'maxConnection': 20,
                     'containerCommand': cmd, 'isCredential': False, 'containerEnvs': [{'APP_KEY': c['key']}, {'BOOT': code}]}],
     'gpuSpecs': [{'gpuCode': sys.argv[1] if len(sys.argv) > 1 else ''}]}
out = here / 'workload.yaml'; out.touch(mode=0o600); os.chmod(out, 0o600); out.write_text(json.dumps(y, ensure_ascii=False, indent=1), encoding='utf-8')  # JSON은 YAML로도 읽힌다
if len(code) > 120_000: sys.exit('코드 묶음이 너무 큽니다(환경 변수 하나는 128KB까지).')
print(f'workload.yaml 작성: 코드 묶음 {len(code)/1024:.0f}KB')
