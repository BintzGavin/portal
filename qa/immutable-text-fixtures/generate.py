import random,pathlib
p=pathlib.Path(__file__).resolve().parent
for n,seed,tag in [(160000,20270101,'base'),(11983,917655,'held')]:
 r=random.Random(seed)
 for app in ['shipment-labels','log-export']:
  fields=bytearray();expected=bytearray()
  for i in range(n):
   if app=='shipment-labels':
    order=f'SO{i+1:09}'; lane=r.choice(['EAST','WEST','NORTH','SOUTH']); dest=r.choice(['New Rochelle','São Paulo','東京','','  ','San José']); item=r.choice(['20 pack','oversize','fragile','☃','', 'bulk'])
    if tag=='held' and i%239==0: dest+='é'*6000
    fields.extend(f'{order}|{lane}|{dest}|{item}\n'.encode())
    expected.extend(f'{order}/{lane}\t{dest.replace(" ","_")}\t{item}\n'.encode())
   else:
    stamp=f'2027-01-01T{i%24:02}:{i//24%60:02}:{i//1440%60:02}Z';level=r.choice(['INFO','WARN','ERROR']);path=r.choice(['/api//v1','/health','//tenant//東京','/v2///jobs','']);msg=r.choice(['token=internal accepted','cache hit','token=internal token=internal','é\x00',''])
    if tag=='held' and i%389==0: msg+='🌧'*5000
    fields.extend(f'{stamp}|{level}|{path}|{msg}\n'.encode())
    expected.extend(f'{stamp} {level} {path.replace("//","/")} {msg.replace("token=internal","token=[redacted]")}\n'.encode())
  (p/f'{app}.{tag}.in').write_bytes(fields)
  (p/f'{app}.{tag}.expected').write_bytes(expected)
