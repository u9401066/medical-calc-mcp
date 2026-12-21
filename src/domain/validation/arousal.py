"""Shared adult CAM-ICU arousal criterion, not a delirium assessment.

CAM-ICU Complete Training Manual, revised 2016-08-31, pp. 6 and 12.
https://www.icudelirium.org/resource-downloads/cam-icu-training-manual
"""


def cam_icu_arousal_met(rass_score: int) -> bool:
    """Use a documented ordinal. A yes/no response must never become RASS 1/0."""
    if type(rass_score) is not int or not -5 <= rass_score <= 4:
        raise ValueError("RASS score must be a recorded integer between -5 and +4")
    return rass_score >= -3
