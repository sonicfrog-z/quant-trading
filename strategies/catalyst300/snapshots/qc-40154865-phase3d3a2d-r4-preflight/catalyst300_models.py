"""Fee/slippage models extracted verbatim from catalyst300_frozen_main
(directive section 2: frozen_main deleted after extraction)."""
from AlgorithmImports import *


class BpsFeeModel:
    """Flat bps-of-notional fee per side. 0 bps reproduces Alpaca zero-commission."""

    def __init__(self, bps: float):
        self._bps = bps

    def get_order_fee(self, parameters) -> OrderFee:
        if self._bps <= 0.0:
            return OrderFee(CashAmount(0.0, "USD"))
        notional = abs(float(parameters.order.quantity)) * float(parameters.security.price)
        return OrderFee(CashAmount(notional * self._bps / 10000.0, "USD"))


class BpsSlippageModel:
    """Flat bps slippage as a per-share price delta (LEAN adds this to the fill)."""

    def __init__(self, bps: float):
        self._bps = bps

    def get_slippage_approximation(self, asset, order) -> float:
        return float(asset.price) * self._bps / 10000.0
