from pathlib import Path
import json,random
p=Path('warehouse');p.mkdir()
p.joinpath('stock.portal').write_text('''pub record Move { bin:i64; units:i64; }
pub record Totals { net:i64; weighted:i64; reorder:i64; }
pub fn reconcile(moves:vec<Move>)->Totals {
 let stock:vec<i64>=value(vec_filled<i64>(8,0));var i:i64=0;
 while i<length(moves){let m:Move=get(moves,i);set(stock,m.bin,get(stock,m.bin)+m.units);i=i+1;}
 var net:i64=0;var weighted:i64=0;var reorder:i64=0;var j:i64=0;
 while j<8{let units:i64=get(stock,j);net=net+units;weighted=weighted+units*(j+1);if units<5{reorder=reorder+1;}j=j+1;}
 return Totals(net,weighted,reorder);
}
''')
r=random.Random(81731);cases=[]
for i in range(9):
 count=(0,1,4,12,25,44,65,97,128)[i]
 events=[(r.randrange(8),r.randrange(-4,14))for _ in range(count)]
 stock=[0]*8
 for b,u in events:stock[b]+=u
 want=(sum(stock),sum((j+1)*v for j,v in enumerate(stock)),sum(v<5 for v in stock))
 code='use "stock.portal" as stock;\nfn main()->i64 {let moves:vec<stock::Move>=vec_new<stock::Move>();\n'+''.join(f'push(moves,stock::Move({b},{u}));\n'for b,u in events)+'let got:stock::Totals=stock::reconcile(moves);\n'
 f='main.portal' if i==8 else f'test{i}.portal'
 if i==8:code+='print_i64(got.net);print(" ");print_i64(got.weighted);print(" ");print_i64(got.reorder);print("\\n");return 0;}\n'
 else:code+=f'if got.net!={want[0]}||got.weighted!={want[1]}||got.reorder!={want[2]}{{return 1;}}return 0;}}\n'
 p.joinpath(f).write_text(code)
 cases.append(dict(file=f,events=events,want=want))
p.joinpath('portal.json').write_text(json.dumps(dict(name='warehouse',entry='main.portal',tests=[f'test{i}.portal'for i in range(8)]))+'\n')
Path('warehouse-oracle.json').write_text(json.dumps(cases,indent=2)+'\n')
