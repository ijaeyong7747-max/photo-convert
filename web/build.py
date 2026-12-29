"""app.html 하나로 화면을 만든다: index.html(실제 서버용), ui.html(GPU 없이 화면만), preview.html(서버 없이 보는 미리보기)"""
import base64, json, pathlib
here = pathlib.Path(__file__).parent
src = (here / 'app.html').read_text(encoding='utf-8')
uri = lambda n: 'data:image/jpeg;base64,' + base64.b64encode((here / 'demo' / n).read_bytes()).decode()
photos = [{'before': uri(f'{n}-before.jpg'), 'after': uri(f'{n}-after.jpg'), 'text': t}
          for n, t in (('screw', 'FLYMAX'), ('tumbler', 'flymax'), ('sealer', 'FLYMAX'))]
mark = '<script>/*DEMO_DATA*/</script>'
assert src.count(mark) == 1
head, body = src.split('</style>', 1)
wrap = lambda b: ('<!doctype html><html lang="ko"><head><meta charset="utf-8">'
                  '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'
                  '<meta name="robots" content="noindex"><meta name="theme-color" content="#0f0f10">' + head + '[hidden]{display:none!important}</style></head><body>' + b + '</body></html>')
(here / 'index.html').write_text(wrap(body.replace(mark, '')), encoding='utf-8')
demo = f'<script>window.DEMO={json.dumps({"photos": photos})}</script>'
(here / 'preview.html').write_text(wrap(body.replace(mark, demo)), encoding='utf-8')
(here / 'artifact.html').write_text(src.replace(mark, demo), encoding='utf-8')
(here / 'ui.html').write_text(wrap(body.replace(mark, '<script>window.DEMO={bare:true,photos:[]}</script>')), encoding='utf-8')  # GPU 서버 없이 화면만 켤 때
print({p: (here / p).stat().st_size for p in ('index.html', 'ui.html', 'preview.html', 'artifact.html')})
