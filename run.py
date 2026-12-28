import json,sys,time,urllib.request as u
B='http://127.0.0.1:8188'
p=json.load(open('/root/prompt.json'));img=sys.argv[1];tag=sys.argv[2]
p['11']['inputs']['image']=img
p['62']['inputs']['filename_prefix']='Synthid-Bypass_'+tag
def j(path,d=None):
    r=u.Request(B+path,data=json.dumps(d).encode() if d else None,headers={'Content-Type':'application/json'})
    try: return json.load(u.urlopen(r,timeout=20))
    except u.HTTPError as e: print(e.code,e.read().decode()[:1500]);sys.exit(1)
t=time.time();i=j('/prompt',{'prompt':p})['prompt_id']
while time.time()-t<float(sys.argv[3]):
    h=j('/history/'+i)
    if i in h:
        s=h[i]['status'];print(s['status_str'],round(time.time()-t,1),'s')
        for m in s['messages']:
            if m[0]=='execution_error': print(m[1]['node_type'],m[1]['exception_message'][:800])
        print(json.dumps({k:v.get('images') for k,v in h[i]['outputs'].items() if v.get('images')})[:900]);break
    time.sleep(1)
else: print('still running',i)
