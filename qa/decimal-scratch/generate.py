import hashlib,json
from pathlib import Path
def decimal(q):
    sign='-' if q<0 else ''
    q=abs(q)
    return f'{sign}{q//4}.{("00","25","50","75")[q%4]}'
def fixtures(n):
    tele=[];ledger=[];a=[0]*5;b=[0]*5
    for i in range(n):
        ident=i+1
        level=((i*53+17)%4093)-2046
        target=((i*97+23)%4013)-2006
        lv=decimal(level);tv=decimal(target)
        negative_zero=i%113==0
        if negative_zero:lv='-0.0';level=0
        if i%137==4: # deliberately invalid finite f32 range; JSON grammar valid
            lv='3.5e38';a[1]+=1
        elif i%149==9:
            tele.append(f'{{"id":{ident},"level":{lv}}}\n');a[1]+=1
            lv=None
        else:
            if i%211==17: # exact long decimal, unchanged numerical value
                lv=lv+'0'*140
            a[0]+=1
            if level>target:a[2]+=1;a[3]+=ident
            if negative_zero:a[4]+=1
        if lv is not None:tele.append(f'{{"id":{ident},"level":{lv},"target":{tv}}}\n')
        observed=((i*79+41)%20003)-10001
        expected=((i*101+71)%20011)-10005
        ob=decimal(observed);ex=decimal(expected)
        if i%127==8:ob='bad';b[1]+=1
        elif i%151==10:ob='1e309';b[1]+=1
        elif i%173==12:
            ob='0.1';ex='0.0';b[1]+=1  # quarter conversion fails
        else:
            if i%223==19:ex=ex+'0'*190
            delta=observed-expected
            b[0]+=1;b[2]+=delta>0;b[3]+=delta;b[4]+=ident*delta
        ledger.append(f'{ident} {ob} {ex}\n')
    return {'telemetry.jsonl':''.join(tele).encode(),'telemetry.expected':(' '.join(map(str,a))+'\n').encode(),'reconciliation.txt':''.join(ledger).encode(),'reconciliation.expected':(' '.join(map(str,b))+'\n').encode()}
def manifest():
    return {str(n):{k:{'sha256':hashlib.sha256(v).hexdigest(),'size':len(v),**({'expected':v.decode()} if k.endswith('.expected') else {})} for k,v in fixtures(n).items()} for n in (0,37,5003,200003)}
if __name__=='__main__':
    import sys
    if len(sys.argv)==2:
        dest=Path(sys.argv[1])
        for n in (0,37,5003,200003):
            d=dest/str(n);d.mkdir(parents=True,exist_ok=True)
            for k,v in fixtures(n).items():(d/k).write_bytes(v)
    print(json.dumps(manifest(),indent=2,sort_keys=True))
