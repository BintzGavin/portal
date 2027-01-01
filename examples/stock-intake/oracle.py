"""Held-out inventory intake correctness. No production files."""
import pathlib,collections,random,subprocess,tempfile,sys,time,json,os
exe=pathlib.Path(sys.argv[1]).resolve(); rng=random.Random(0x6328);MAX=2**63-1
valid=[(b'bolt 2\nnut 4\nbolt 7\n',b'bolt 9\nnut 4\nTOTAL 13\n'),(f'z {MAX}'.encode(),f'z {MAX}\nTOTAL {MAX}\n'.encode())]
for n in [100]*10+[1000]*10+[10000]:
 rows=[(f'SKU{rng.randrange(25):02d}',rng.randrange(1,50000)) for _ in range(n)]
 counts=collections.Counter()
 for k,v in rows:counts[k]+=v
 valid.append((''.join(f'{k} {v}\n' for k,v in rows).encode(),(''.join(f'{k} {counts[k]}\n' for k in sorted(counts))+f'TOTAL {sum(counts.values())}\n').encode()))
invalid=[f'z {MAX}\nz 1'.encode(),f'x {MAX}\ny 1'.encode(),b'x 0',b'x -2',b'a 3 b',b'x \xff',b'']
count=0
with tempfile.TemporaryDirectory(prefix='stock-intake-') as tmp:
 root=pathlib.Path(tmp)
 def fixture():
  global count
  count+=1;d=root/f'case-{count}';d.mkdir()
  for n in ('inbox','accepted','rejected'):(d/n).mkdir()
  (d/'sentinel').write_bytes(b'intact');return d
 def run(d,code,expect=None):
  p=subprocess.run([exe,d,'batch.bin'],capture_output=True,timeout=15)
  assert p.returncode==code,(d,p.returncode,p.stdout,p.stderr,code)
  if expect is not None:assert p.stdout==expect,(p.stdout[:100],expect[:100])
  assert (d/'sentinel').read_bytes()==b'intact'
  return p
 for data,out in valid:
  d=fixture();(d/'inbox/batch.bin').write_bytes(data);run(d,0,out)
  assert not (d/'inbox/batch.bin').exists() and (d/'accepted/batch.bin').read_bytes()==data and not (d/'rejected/batch.bin').exists()
 for data in invalid:
  d=fixture();(d/'inbox/batch.bin').write_bytes(data);run(d,4,b'')
  assert not (d/'inbox/batch.bin').exists() and (d/'rejected/batch.bin').read_bytes()==data
 for data,dest in [(valid[0][0],'accepted'),(invalid[0],'rejected')]:
  d=fixture();(d/'inbox/batch.bin').write_bytes(data);(d/dest/'batch.bin').write_bytes(b'keep')
  run(d,3,b'');assert (d/'inbox/batch.bin').read_bytes()==data and (d/dest/'batch.bin').read_bytes()==b'keep'
 d=fixture();run(d,2,b'')
 d=fixture();(d/'inbox/batch.bin').symlink_to(d/'sentinel');run(d,2,b'');assert (d/'inbox/batch.bin').is_symlink()
 d=fixture();(d/'inbox/batch.bin').mkdir();run(d,2,b'')
 d=fixture();(d/'inbox/batch.bin').write_bytes(b'a 1\n'*(262145));run(d,2,b'');assert (d/'inbox/batch.bin').exists()
 print(json.dumps(dict(cases=count,valid=len(valid),invalid=len(invalid),sha='fixed seed 0x6328',binary=exe.stat().st_size)))
