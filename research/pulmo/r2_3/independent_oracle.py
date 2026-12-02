"""Independent integer enumeration of synthetic feasible latent states."""
from itertools import product
from collections import Counter

def run():
    counts = Counter()
    wrong = 0
    for d,b,e1,e2,e3 in product(range(-4,5),range(-4,5),range(-1,2),range(-1,2),range(-1,2)):
        y,z,l = d+b+e1,b+e2,d+e3
        feasible = [q for q in range(-12,13) if abs(q-l)<=1 and any(abs(y-q-c)<=1 and abs(z-c)<=1 for c in range(-12,13))]
        assert d in feasible
        v = "DECREASE" if max(feasible)<0 else "INCREASE" if min(feasible)>0 else "UNRESOLVED"
        counts[v] += 1
        wrong += int(v=="DECREASE" and d>=0 or v=="INCREASE" and d<=0)
    return dict(counts),wrong

if __name__ == "__main__":
    counts,wrong = run()
    print(counts, sum(counts.values()), wrong)
    assert counts == {"DECREASE":774,"INCREASE":774,"UNRESOLVED":639}
    assert wrong == 0
