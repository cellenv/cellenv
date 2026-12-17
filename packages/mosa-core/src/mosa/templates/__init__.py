from .stim_response import StimResponse
from .baseline import Baseline

REGISTRY = {t.id: t for t in (StimResponse, Baseline)}
