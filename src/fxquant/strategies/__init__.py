from fxquant.strategies.ma_cross import ma_cross
from fxquant.strategies.tsmom import tsmom

STRATEGIES = {"ma_cross": ma_cross, "tsmom": tsmom}

__all__ = ["ma_cross", "tsmom", "STRATEGIES"]
