"""Guided two-pose calibration; robust against outliers and overlapping poses."""
from statistics import median

def thresholds(open_samples, pinch_samples):
    if min(len(open_samples), len(pinch_samples)) < 10:
        raise ValueError('Not enough tracked samples')
    opened, pinched = median(open_samples), median(pinch_samples)
    if opened - pinched < .15 or pinched >= .55:
        raise ValueError('Poses too similar; try again with a wider opening')
    press = min(.60, max(.05, pinched + (opened-pinched)*.30))
    release = min(.80, max(press+.05, pinched+(opened-pinched)*.60))
    return press, release
