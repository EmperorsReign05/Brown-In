"""Stateless buyer screen. Inputs are planning sensitivities without approval authority."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from scenarios.division_business import ADDENDUM, CFP, GRANT_CAP_RS, contract
from verification import source_fingerprint


TATA = ('https://www.tatapower.com/tenders/tender-listing/corrigendum-document/'
        'Corigendum%20-%202%20-%204100044502%20-BESS.pdf#page=30')
PRESETS = {
    'reference': {},
    'higher_cost': dict(site_setup=35000, site_support=7500, shared_support=48000,
                        annual_verification=275000, annual_fallback=175000),
    'existing_controls': dict(site_setup=10000, metering=2500, site_support=5000),
}


class DivisionInputs(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False, extra='forbid')

    preset: Literal['reference', 'higher_cost', 'existing_controls'] = 'reference'
    sites: int = Field(default=100, ge=1, le=50_000)
    assumed_annual_gross: float | None = Field(default=2_250_000, ge=0, le=1_000_000_000)
    site_support: float | None = Field(default=None, ge=0, le=10_000_000)
    shared_support: float | None = Field(default=None, ge=0, le=100_000_000)
    business_overhead: float | None = Field(default=None, ge=0, le=100_000_000)
    site_setup: float | None = Field(default=None, ge=0, le=10_000_000)
    central_integration: float | None = Field(default=None, ge=0, le=100_000_000)
    metering: float | None = Field(default=None, ge=0, le=10_000_000)
    annual_verification: float | None = Field(default=None, ge=0, le=100_000_000)
    annual_fallback: float | None = Field(default=None, ge=0, le=100_000_000)
    other_pilot_cost: float | None = Field(default=None, ge=0, le=100_000_000)
    other_annual_cost: float | None = Field(default=None, ge=0, le=100_000_000)
    modelled_award_limit: float = Field(default=1_000_000, ge=0, le=GRANT_CAP_RS)
    grant_month: Literal[6, 9] = 6
    acceptance_month: Literal[6, 9] = 6


def screen(inputs):
    options = PRESETS[inputs.preset] | inputs.model_dump(
        exclude_none=True, exclude={'preset', 'modelled_award_limit'})
    options['assumed_annual_gross'] = inputs.assumed_annual_gross
    cases = {
        'no_grant': contract(**options, award_limit=0),
        'partial': contract(**options, award_limit=inputs.modelled_award_limit),
        'max_rate': contract(**options, award_limit=GRANT_CAP_RS),
    }
    return dict(
        source_fingerprint=source_fingerprint(),
        decision='Procurement not qualified', reason='Verify feeder savings and obtain equipment quotes and utility approval.',
        annual_verified_value_rs=None, existing_grant_award_rs=0, quoted_costs=False,
        sources={'addendum': ADDENDUM, 'call': CFP, 'tata': TATA},
        scenarios=cases, inputs=inputs.model_dump(), currency='INR',
        commercial_terms=dict(pilot_months=6, renewal_years=5, discount=.083, savings_hurdle=.10,
                              vendor_margin=.20, performance_bonus=0),
    )
