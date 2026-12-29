"""Published load anchors and separately specified synthetic topology inputs."""

from dataclasses import dataclass

import numpy as np

from scenarios.congestion_business import SOURCE


LOAD_SOURCE = 'https://energy.prayaspune.org/our-work/article-and-blog/electricity-load-patterns'
DATASET = 'https://dataverse.harvard.edu/dataset.xhtml?persistentId=doi:10.7910/DVN/YJ5SP1'
CAPEX = 'https://www.orierc.org/UploadData/LatestUpdates/92304913-18a7-44c0-b54c-d78892606aa2.pdf#page=21'
AUDIT = 'https://www.tpsouthernodisha.com/Editor_UploadedDocuments/Content/Q-1_FY25-26_BEE_Energy_Audit_Report.pdf#page=99'
TARIFF = 'https://www.orierc.org/CuteSoft_Client/writereaddata/upload/DISCOMs_Tariff_Notification_FY_2026-27.PDF#page=3'
OEM = 'https://www.victronenergy.com/media/pg/Cerbo_GX/en/dvcc---distributed-voltage-and-current-control.html'
BUCKETS = ((0, 1, 2), (3, 4, 5))
PHASE_LIMITS = np.array([8., 9., 9., 10., 9., 8.])
DT_LIMITS = np.array([24., 24.])
FEEDER_LIMIT = 45.
SLOTS = 12
STEP = .25
SECOND_OUTAGE = 3
SITE_CONFIG = (
    ('Pune winter morning', 8.25, (0, 7, 9, 12, 21, 24), (.13, .25, .35, .21, .225, .13)),
    ('Pune summer night', 23.5, (0, 1, 5, 9, 21, 24), (.35, .35, .17, .23, .29, .35)),
    ('Gonda winter night', 21., (0, 5, 9, 18, 21, 24), (.15, .15, .14, .15, .15, .15)),
    ('Gonda summer night', 22., (0, 5, 9, 18, 22, 24), (.45, .40, .24, .32, .42, .45)),
    ('Kanpur Rural winter night', 21., (0, 5, 9, 18, 21, 24), (.06, .06, .09, .10, .09, .06)),
    ('Kanpur Rural summer night', 22., (0, 5, 9, 18, 22, 24), (.35, .29, .20, .27, .33, .35)),
)


@dataclass(frozen=True)
class Cohort:
    phase: np.ndarray
    capacity: np.ndarray
    start: np.ndarray
    reserve: np.ndarray
    backup_load: np.ndarray
    charger_kw: np.ndarray
    deadline: np.ndarray
    compatible: np.ndarray
    opted_out: np.ndarray
    critical: np.ndarray


@dataclass(frozen=True)
class Window:
    name: str
    load: np.ndarray
    forecast: np.ndarray
    price: np.ndarray
    offline: np.ndarray
    shortage_kw: float
    target_phase: int
    abort_slot: int
    outage_hours: float


def cohort():
    rng = np.random.default_rng(53115)
    sizes = [21, 17, 22, 20, 18, 22]
    phase = np.repeat(np.arange(6), sizes)
    n = len(phase)
    capacity = rng.uniform(1.1, 2.4, n)
    compatible = rng.random(n) < np.take([.2, .7, .5, .65, .35, .8], phase)
    return Cohort(phase, capacity, capacity * rng.uniform(.76, .92, n), rng.uniform(.34, .51, n),
                  rng.uniform(.14, .29, n), rng.uniform(.30, .54, n), rng.choice((5, 7, 9), n),
                  compatible, rng.random(n) < .15, rng.random(n) < .08)


def windows(homes, count, first_seed):
    sizes = np.bincount(homes.phase)
    output = []
    for index in range(count):
        rng = np.random.default_rng(first_seed + index)
        name, hour, knots, anchors = SITE_CONFIG[index % len(SITE_CONFIG)]
        mean = np.interp((hour + np.arange(SLOTS) * STEP) % 24, knots, anchors)
        # Interpolated handbook anchors + modeled hot branch and coincident recovery.
        # Neither phase allocation nor the fixed additional loading comes from eMARC.
        forecast = mean[:, None] * sizes + np.take([.8, 1., .5, 1., 1.2, 1.3], np.arange(6))
        forecast = np.maximum(.4, forecast + rng.normal(0, .35, (1, 6)))
        common = rng.normal(0, .75, SLOTS).cumsum() / 2
        error = np.clip(common[:, None] + rng.normal(0, .60, (SLOTS, 6)), -1.8, 1.8)
        actual = np.maximum(.2, forecast + error)
        prices = np.interp(np.arange(SLOTS), [0, 4, 7, 11], [7., 9., 5., 4.])
        failed_dt = -1 if index % 5 else index % 2
        offline = (homes.phase // 3 == failed_dt) & (rng.random(len(homes.phase)) < .60)
        output.append(Window(name, actual, forecast, prices, offline, [1.0, 3., 8.][index % 3],
                             index % 6, 2 if index % 7 == 6 else -1, [.5, .75, 1.][index % 3]))
    return output


SOURCES = {
    'load': {'url': LOAD_SOURCE, 'scope': 'Figures 1 and 4, published cohort means; unprinted anchors are interpolated assumptions.',
             'dataset': DATASET, 'raw_file': 'Unavailable (access challenge/HTTP 403); file version, licence and hash unattested.',
             'cadence': '15-minute profiles based on published aggregates, synthetic household and network layout.'},
    'candidate': {'url': AUDIT, 'capex_benchmark': CAPEX, 'name': 'TPSODL Bhanjanagar/BNED, Panchabhuti 11 kV',
                  'scope': 'Public metering and planning lead. No measured post-restoration overload, verified charger inventory '
                           'or deferral at this location.'},
    'equipment': {'url': OEM, 'scope': 'DVCC §12.4.1. Supported equipment and write authority require an OEM test.'},
    'prices': {'url': SOURCE['iex_price_blocks'],
               'scope': 'Main replay uses synthetic prices. Separate 29 December 2026 09:00 IST four-block sensitivity.'},
    'tariff': {'url': TARIFF, 'scope': 'Odisha FY 2026–27 published LT domestic energy slabs. Exact account category and rebates unverified.'},
}
