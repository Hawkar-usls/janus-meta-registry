"""Exact-integer cross-runtime check of the R2.2 bounded-error subset.
Executed in a separate Python environment. No imports from the JS model.
This is an independent arithmetic implementation, not an independent lab,
blind examiner, or full replay of the 30-case JavaScript suite.
The 1444 cases use the same offset within each epoch for both channels.
"""
from itertools import product

def run():
    counts = {"DECREASE": 0, "INCREASE": 0, "UNRESOLVED": 0}
    wrong = 0
    for a, b, e1, e2 in product(range(13), range(13), [-1, 0, 1], [-1, 0, 1]):
        oa, ob = 4*a+e1, 4*b+e2
        if min(oa, ob) < 0:
            continue
        lo1, hi1 = max(0, oa-1), oa+1
        lo2, hi2 = max(0, ob-1), ob+1
        if hi2 < lo1:
            d = "DECREASE"
            wrong += int(b >= a)
        elif lo2 > hi1:
            d = "INCREASE"
            wrong += int(b <= a)
        else:
            d = "UNRESOLVED"
        counts[d] += 1
    return sum(counts.values()), counts, wrong

if __name__ == "__main__":
    total, counts, wrong = run()
    print(total, counts, wrong)
    assert total == 1444 and wrong == 0
    assert counts == {"DECREASE": 654, "INCREASE": 654, "UNRESOLVED": 136}

# Observed separate Python run:
# 1444 {'DECREASE': 654, 'INCREASE': 654, 'UNRESOLVED': 136} 0
# Conditional on correct quarter-unit error bounds; does not test dishonest
# calibration, full provenance verification, or therapeutic efficacy.
