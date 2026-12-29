import json, sys
from multiprocessing import Pool
sys.path.insert(0, __file__.rsplit("/", 1)[0])
import objective_merged as O
if __name__ == "__main__":
    tune = json.loads(sys.argv[1]); n = int(sys.argv[2])
    with Pool() as p:
        O.diag(tune, n, p, levels=tuple(sys.argv[3].split(",")) if len(sys.argv) > 3 else ("padrao",))
