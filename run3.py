import json,time,urllib.request as u
B='http://127.0.0.1:8188'
T={'sealer':'a photo of an industrial stainless steel hopper with a control panel in a factory workshop, a white paper sign with the black bold text "FLYMAX", sharp realistic photo',
'cleat':'a photo of an industrial inclined cleated belt conveyor with a blue motor in a factory workshop, a white paper sign with the black bold text "FLYMAX", sharp realistic photo',
'tumbler':'a photo of a round stainless steel tumbler screening machine on a green factory floor, a white paper sign with the black bold lowercase text "flymax", sharp realistic photo'}
def j(path,d=None):
    return json.load(u.urlopen(u.Request(B+path,data=json.dumps(d).encode() if d else None,headers={'Content-Type':'application/json'}),timeout=20))
ids={}
for n,t in T.items():
    for k,seed in enumerate((175980638202027,11,22)):
        p=json.load(open('/root/prompt.json'))
        p['9']['inputs']['text']=t;p['10']['inputs']['text']='blurry, distorted text, misspelled text'
        p['11']['inputs']['image']=n+'.png';p['3']['inputs']['seed']=seed;p['62']['inputs']['filename_prefix']=f'M_{n}_{k}'
        ids[j('/prompt',{'prompt':p})['prompt_id']]=f'{n}_{k}'
t0=time.time()
while ids and time.time()-t0<100:
    for i in list(ids):
        h=j('/history/'+i)
        if i in h: print(ids.pop(i),h[i]['status']['status_str'],round(time.time()-t0,1))
    time.sleep(1)
print('left',ids)
