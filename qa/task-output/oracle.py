# Frozen cases; no adaptive size or output tuning. A/B args count workers fail reuse
def oracle(kind,n,w,fail,reuse):
    if not 1<=w<=8 or not 0<=n<=65536:return b"task arguments\n"
    if kind=="A":
        if 0<=fail<n:return b"invalid shipment\n"
        vals=[i%97*17+11 for i in range(n)]
        return f"{n} {sum(vals)} {sum(v*(i+1) for i,v in enumerate(vals))}\n".encode()
    if fail>=2 and (fail-2)%3==0 and (fail-2)//3<n:return b"invalid reading\n"
    xs=[i*3+2 for i in range(n)]
    return f"{n} {sum(x+(x-3)+(x+5)+x*13+x*x+x%17 for x in xs)} {sum(x*13*(i+1) for i,x in enumerate(xs))}\n".encode()
sizes=(128,8192,65536)
workers=(1,4)
# Timings for fresh result and retained capacity (reuse=n), include preparations
# and full output verification. Failure cases n=0, worker 0/9, fail before/mid/end,
# old capacity 128/8192, n smaller/equal/larger; A n=-1,65537 and B n=65537.
# All valid operations exit0 with exact oracle bytes, invalid CLI exits2.
