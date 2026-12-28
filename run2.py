import json,subprocess
p=json.load(open('/root/prompt.json'))
p['9']['inputs']['text']='a photo of an industrial stainless steel screw conveyor in a factory workshop, a white paper sign with the black bold text "FLYMAX", sharp realistic photo'
p['10']['inputs']['text']='blurry, distorted text, misspelled text'
json.dump(p,open('/root/prompt_machine.json','w'))
s=open('/root/run.py').read().replace('/root/prompt.json','/root/prompt_machine.json');open('/root/run_m.py','w').write(s)
print(subprocess.run(['python3','/root/run_m.py','screw_conveyor.png','test2','60'],capture_output=True,text=True).stdout[:300])
