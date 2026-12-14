import random
from metrics import Metrics, mean_ci
from Active_Lists.ActiveList import ActiveNodes, NodesforRoad, ActiveRoads, ActiveCarsNow
from Object_Classes.Router import Router
from Object_Classes.turn import build_turn_table
from Simulation_Helpers import Initialize_Map, spawn_arrivals, simulation_step, DT

def build_world(coordinates, radius):
    scale, locations = Initialize_Map(coordinates, radius, ActiveNodes, NodesforRoad)
    router = Router(ActiveRoads)
    build_turn_table(ActiveRoads)
    return router, locations

def run(router, locations, seed, demand_vph, duration=900.0, warmup=120.0):
    random.seed(seed)
    ActiveCarsNow.clear()
    metrics = Metrics(ActiveRoads, warmup=warmup)
    t = 0.0
    while t < duration:
        spawn_arrivals(router, locations, DT, demand_vph, metrics)
        simulation_step(ActiveCarsNow, DT, t, metrics)
        t += DT
    return metrics.summary()

def replicate(router, locations, seeds, demand_vph, **kw):
    #runs several seeds and find mean
    runs = [run(router, locations, s, demand_vph, **kw) for s in seeds]
    return {k: mean_ci([r[k] for r in run]) for k in runs[0] if k != 'measured_s' and all(k in r for r in runs)}

coordinates, radius = (52,-0.7), 800
if __name__ == "__main__":
    router, locations = build_world(coordinates, radius)
    print(f"{'demand':>7} {'throughput':>14} {'speed km/h':>14} {'TTI':>12} {'blocked':>12}")
    for demand in (500, 1000, 1500, 2000, 2500, 3000):
        r = replicate(router, locations, range(5), demand)
        f = lambda k: f"{r[k][0]:7.1f} +-{r[k][1]:4.1f}"
        print(f"{demand:7d} {f('throughput_vph')} {f('mean_speed_kmh')} {f('travel_time_index')} {f('blocked_arrivals')}")