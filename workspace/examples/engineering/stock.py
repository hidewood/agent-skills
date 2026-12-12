"""Integer millimetres, equal pieces, one gap between neighbours only."""
import json
import sys


def solve(length,piece,gap):
    if length <= 0 or piece <= 0 or gap < 0:
        raise ValueError("Invalid length, piece size or gap")
    quantity=(length+gap)//(piece+gap)
    lost=max(0,quantity-1)*gap
    remaining=length-quantity*piece-lost
    if remaining < 0 or remaining >= piece+(gap if quantity else 0):
        raise ArithmeticError("Inconsistent capacity or remainder")
    return dict(length_mm=length,piece_mm=piece,gap_mm=gap,quantity=quantity,
                total_gap_mm=lost,remainder_mm=remaining)


if __name__=="__main__":
    print(json.dumps(solve(*map(int,sys.argv[1:]))))
