from .baseline import Baseline
from .reservoir_features import ReservoirFeatures
from .stim_response import StimResponse

# The v1 open-loop catalog (design doc, Part A): baseline, stim-response, reservoir features.
REGISTRY = {t.id: t for t in (Baseline, StimResponse, ReservoirFeatures)}
