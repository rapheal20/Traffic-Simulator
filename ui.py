import pygame

PANEL_BG = (20, 24, 32, 215)
TEXT = (230, 235, 240)
MUTED = (150, 160, 175)

def heat_color(ratio):
    '''red ==> jammed, green ==> free flow'''
    r = max(0.0, min(1.0, ratio))
    if r < 0.5:
        return (200, int(40 + 320 *r), 40)      #red to yellow
    return (int(200 - 330 * (r - 0.5)), 190, 40)    #yellow to green

def draw_panel(screen, font, metrics, sim_time, extra_lines=()):
    s = metrics.summary()
    lat = metrics.latest or {}  #fetches most recent persindow snapshot
    rows = [
        (f"t = {sim_time:6.0f} s" if sim_time < metrics.warmup else "", TEXT),
        (f"cars in network      {lat.get('cars', 0):5d}", TEXT),
        (f"mean speed           {s['mean_speed_kmh']:5.1f} km/h", TEXT),
        (f"stopped now          {lat.get('stopped', 0):5d}", TEXT),
        (f"throughput           {s['throughput_vph']:5.0f} veh/h", TEXT),
        (f"mean delay           {s.get('mean_delay_s', 0):5.1f} s", TEXT),
        (f"travel-time index    {s.get('travel_time_index', 1):5.2f}", TEXT),
        (f"stops per trip       {s.get('stops_per_trip', 0):5.2f}", TEXT),
        (f"time stopped         {s.get('pct_time_stopped', 0):5.1f} %", TEXT),
        (f"mean delay           {s['blocked_arrivals']:5d} /  {s['arrivals']}", TEXT)
    ] + [(line, MUTED) for line in extra_lines]

    line_h = font.get_height() + 2
    w, h = 300, line_h + len(rows) + 100
    panel = pygame.Surface((w, h), pygame.SRCALPHA) #SRCALPHA for aplha transparency
    panel.fill(PANEL_BG)
    for k, (text, colour) in enumerate(rows):
        panel.blit(font.render(text, True, colour), (10, 8 + k * line_h))

    #mini chart/mean speed over last 60 samples
    pts = [p['speed_kmh'] for p in metrics.series[-60::]]
    top = 8 + len(rows) * line_h + 6
    pygame.draw.rect(panel, (45, 52, 66), (10, top, w - 20, 70), 1)
    if len(pts) >= 2:
        hi = max(max(pts), 1.0)
        xy = [(10 + (w- 20) * i/59, top + 68 -64 * v / hi) for i, v in enumerate(pts)]
        pygame.draw.lines(panel, (90, 200, 255), False, xy, 2)
    panel.blit(font.render("mean speed, last 5 min", True, MUTED), (14, top +4))
    screen.blit(panel, (10, 10))

    