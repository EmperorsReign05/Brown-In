"""Battery profile comparison for synthetic what-if scenarios.

The values below are demonstration assumptions, not device specifications.
"""
PROFILES = {
    'lead_acid': {'label':'Lead-acid', 'discharge_efficiency':.80, 'charge_efficiency':.85,
                  'max_discharge_kw':.5, 'max_charge_kw':.4},
    'lithium_ion': {'label':'Lithium-ion', 'discharge_efficiency':.92, 'charge_efficiency':.93,
                    'max_discharge_kw':1.0, 'max_charge_kw':.8},
}


def compare_profile(profile, capacity_kwh, soc, reserve, uncertainty, backed_kw,
                    usable_fraction, temperature_factor, duration_hours, wear_cost_per_kwh=None):
    """Conservative comparison with user-specified capacity factors."""
    common = {'label':'[SIM]', 'profile':profile}
    profile = PROFILES.get(profile)
    if profile is None:
        return {**common, 'status':'unknown', 'eligible':False,
                'reason':'Battery profile unknown; this comparison cannot estimate available energy.'}
    effective = capacity_kwh * usable_fraction * temperature_factor
    lower_soc = max(0.0, soc-uncertainty)
    usable = max(0.0, lower_soc-reserve)*effective
    delivered = usable*profile['discharge_efficiency']
    runtime = delivered / backed_kw * 60 if backed_kw else None
    power_ok = backed_kw <= profile['max_discharge_kw']
    eligible = power_ok and usable > 0 and delivered + 1e-12 >= backed_kw*duration_hours
    battery_used = backed_kw*duration_hours/profile['discharge_efficiency'] if eligible else None
    wear_cost = (battery_used*wear_cost_per_kwh
                 if battery_used is not None and wear_cost_per_kwh is not None else None)
    return {**common, **profile, 'status':'estimated', 'effective_capacity_kwh':effective,
            'lower_soc':lower_soc, 'available_battery_kwh':usable,
            'available_load_kwh':delivered, 'backup_minutes':runtime,
            'eligible':eligible,
            'reason':('Backed load exceeds assumed discharge limit.' if not power_ok else
                      'Insufficient energy above the assumed reserve.' if not eligible else
                      'Estimated energy and power cover the requested duration.'),
            'requested_load_kwh':backed_kw*duration_hours,
            'battery_energy_requested_kwh':battery_used, 'assumed_wear_cost':wear_cost,
            'grid_recharge_kwh':(backed_kw*duration_hours / profile['discharge_efficiency'] /
                                 profile['charge_efficiency']) if eligible else None}
