import csv
from dataclasses import dataclass
import math

STOP_V = 0.5 #below this v, car is considered stationary
EMA_ALPHA = 0.05 #exponential moving avergae smoothing factor



#TWO sided 95% t-values
_T95 = {
    1: 12.71,
    2: 4.30,
    3: 3.18,
    4: 2.78,
    5: 2.57,
    6: 2.45,
    7: 2.36,
    8: 2.31,
    9: 2.26,
    10: 2.23,
    15: 2.13,
    20: 2.09,
    30: 2.05
}

@dataclass
class Trip:
    t0: float       #sim time when the car was 1st seen
    free_flow: float        #time of trip if perfect conditions no stops
    dist: float = 0.0         #m driven so far
    stopped: float = 0.0      #s spent stopped
    stops: int = 0      #number of seperate stops
    was_stopped: bool = False

class Metrics:
    '''collects traffic data, does not need pygame'''
    def __init__(self, roads, warmup=0.0, window=5.0):
        self.roads = roads
        self.warmup = warmup    #simulated time ignored at the start
        self.window = window    #times bwteen time series samples
        self.trips = {}         #carID : Trip - current cars only
        self.done = []          #number of finished trips
        self.series = []        #one dict per window
        self.blocked = 0        #arrivals that could not enter the netwrok
        self.arrived = 0
        self.measured = 0.0     #simulated time measured
        self.v_time = self.v_dist = 0.0
        self.live = {}          #roadID : mean speed
        self.road_stats = {}    #roadID : [vehicle-s, vehicle-m, stopped vehicle-s, peak stopped cars]
        self._next_sample = 0.0
        self._win_done = 0
        self.latest = {}


    #INPUTS
    def on_arrival(self, ok):
        self.arrived += 1
        if not ok:
            self.blocked += 1

    def _free_flow(self, car):
        total, last = 0.0, len(car.route) - 1
        for k, rid in enumerate(car.route[car.route_index:], start=car.route_index):
            r = self.roads[rid]
            start = car.x if k == car.route_index else 0.0
            end = car.dest_x if (k == last and car.dest_x is not None) else r.lenght
            total += max(end - start, 0.0) / max(r.speed_limit / 3.6, 1.0)
        return total

    def update(self, cars, dt, t):
        '''Call once per simulation step, after finshed cars are removed'''

        measuring = (
            t >= self.warmup
        )#true after the initial warmup phase

        if measuring:
            self.measured += dt

        per_road = (
            {}
        ) #temperory per tick accumulator, {road_id: (car_count, sum_of_speeds, stopped_car_count)}

        for c in cars:
            #creates a trip tracker when the car is first seen
            trip = self.trips.get(c.id)
            if trip is None:
                trip = self.trips[c.id] = Trip(
                    t0=t, free_flow=self._free_flow(c)
                )

            trip.dist += c.v * dt
            stopped = c.v < STOP_V
            if stopped:
                trip.stopped += 1
                if not trip.was_stopped:
                    trip.stops += 1
            trip.was_stopped = stopped

            #adding car`s data to road tick
            n, vsum, nstop = per_road.get(c.road_id, (0, 0.0, 0))
            per_road[c.road_id] = (n +1, vsum + c.v, nstop + stopped)

            if measuring:
                self.v_time += dt
                self.v_dist += c.v * dt

            #once reached on destniation, finalize its trip recoreds and add it to self.done
            if c.finished:
                trip = self.trips.pop(c.id)
                if measuring:
                    travel = (
                        t + dt - trip.t0
                    )   #total elapsed trip duration
                    self.done.append(
                        dict(
                            travel=travel,
                            free_flow=trip.free_flow,
                            delay=travel - trip.free_flow,
                            dist = trip.dist,
                            stopped=trip.stopped,
                            stops=trip.stops,
                            t_end=t,
                        )
                    )
                    self._win_done += 1

        #update exponetial moving averages
        for rid, (n, v_sum, nstop) in per_road.items():
            mean_v = v_sum / n
            self.live[rid] = self.live.get(rid, mean_v) + EMA_ALPHA * (mean_v - self.live.get(rid, mean_v)) 

            if measuring:
                s = self.road_stats.setdefault(rid, [0.0, 0.0, 0.0, 0])
                s[0] += n * dt      #total vehicle-second spent on this road
                s[1] += vsum * dt       #total vehicle-meters driven on this road
                s[2] += nstop * dt      #total stopped vehicle-seconds on this road
                s[3] = max(s[3], nstop)

        #for empty roads to decay their heatmap back to freeflow
        for rid in self.live:
            if rid not in per_road:
                free = self.roads[rid].speed_limit / 3.6
                self.live[rid] += EMA_ALPHA * (free - self.live[rid])

        #record a periodic time-series snapshot every self.window seconds
        if t >= self._next_sample:
            self._sample(cars, t)
            self._next_sample = t + self.window

    #OUTPUTS
    def _sample(self,cars, t):
        n = len(cars)

        #sum up all car speeds and count number of cars
        total_speed_ms = 0.0
        stopped_count = 0

        for car in cars:
            total_speed_ms += car.v
            if car.v < STOP_V:
                stopped_count += 1

        #calculate avg speed
        if n > 0:
            avg_speed_ms = total_speed_ms / n
            avg_speed_kmh = avg_speed_ms * 3.6
        else:
            avg_speed_kmh = 0.0

        #calculate hourly throughput rate
        if t >= self.warmup:
            windows_per_hour = 3600.0 / self.window
            throughput_vpn = self._win_done * windows_per_hour
        else:
            throughput_vpn = 0.0

        #save the snapshot dict and reset window counter
        self.latest = {
            't' : round(t, 1),
            'cars' : n,
            'speed_kmh' : avg_speed_kmh,
            'stopped' : stopped_count,
            'throughput_vph' : throughput_vpn
        }

        self._win_done = 0
        self.series.append(self.latest)

    def road_speed_ratio(self, rid):
        '''live mean speed of the road divided by its limit (1 = freeflow, 0 = fully jammed)'''

        current_speed_ms = self.live.get(rid)   #gets smoothed current speed
        if current_speed_ms is None:        #if no cars then free floe assumed
            return 1.0

        #kmh to ms
        road = self.roads[rid]
        current_speed_ms = road.speed_limit / 3.6

        safe_limit_ms = max(current_speed_ms, 1.0)
        ratio = current_speed_ms / safe_limit_ms

        return min(1.5, ratio)  #cap it, so aggressive drivers dont skew the limit

    