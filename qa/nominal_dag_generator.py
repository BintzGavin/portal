"""Frozen compositional record app sources for RC74 compiler DAG experiment.
No candidate inputs, outputs, benchmark-adaptive size or runtime workload.
Usage: python3 generator.py A|B DEPTH (> stdout source)
Native app args 7, -3, 0, 127, bad; independent oracle below.
"""
import sys
def program(kind,depth):
    if kind not in ('A','B') or depth not in (1,4,8,12,16,20):raise ValueError('unsupported frozen case')
    if kind=='A':
        rows=['record Shipment{units:i64;returns:i64;}'];prev='Shipment'
        a=['let day0:Shipment=Shipment(n,n+3);','let night0:Shipment=Shipment(n+5,n+11);']
        for i in range(1,depth+1):
            t='Depot'+str(i)
            rows.append(f'record {t}{{east:{prev};west:{prev};}}')
            a += [f'let day{i}:{t}={t}(day{i-1},night{i-1});',f'let night{i}:{t}={t}(night{i-1},day{i-1});']
            prev=t
        path='day'+str(depth)+'.'+'.'.join(['east']*depth)
        other='night'+str(depth)+'.'+'.'.join(['east']*(depth-1)+['west'])
        a += [f'print_i64({path}.units);print(" ");print_i64({other}.returns);print("\\n");return 0;']
    else:
        rows=['record Energy{used:i64;limit:i64;}'];prev='Energy'
        a=['let current0:Energy=Energy(n+2,n+18);','let prior0:Energy=Energy(n-4,n+24);']
        left=[];right=[]
        for i in range(1,depth+1):
            t=('Cycle' if i%2 else 'Window')+str(i)
            l,r=('active','baseline') if i%2 else ('peak','idle')
            rows.append(f'record {t}{{{l}:{prev};{r}:{prev};count:i64;}}')
            a += [f'let current{i}:{t}={t}(current{i-1},prior{i-1},n+{i});',f'let prior{i}:{t}={t}(prior{i-1},current{i-1},n-{i});']
            left.insert(0,l);right.insert(0,r);prev=t
        rows.append(f'record Meter{{report:{prev};volts:f32;}}')
        a += [f'let meter:Meter=Meter(current{depth},12.5f32);',
              f'print_i64(meter.report.{".".join(left)}.used);print(" ");print_i64(prior{depth}.{".".join(right)}.limit);print(" ");',
              'if meter.volts==12.5f32{print("ok\\n");return 0;}return 3;']
    # Exhaustive independent output contract: A n,n+3; B n+2,n+18 when depth odd,
    # n+2,n+24 when even. Invalid/missing input exits2 with no stdout.
    return '\n'.join(rows+['fn main()->i64{','if argc()!=2{return 2;}let parsed:result<i64>=parse_i64(arg(1));if !is_ok(parsed){return 2;}let n:i64=value(parsed);']+a+['}'])+'\n'
def oracle(kind,depth,x):
    if x is None or x=='bad':return 2,b''
    n=int(x)
    return 0,(f'{n} {n+3}\n' if kind=='A' else f'{n+2} {n+18 if depth%2 else n+24} ok\n').encode()
if __name__=='__main__':sys.stdout.write(program(sys.argv[1],int(sys.argv[2])))
