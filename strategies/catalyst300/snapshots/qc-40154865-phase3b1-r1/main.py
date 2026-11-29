# Catalyst 300 - DEV - Phase 3B-1 platform probe dispatcher (P0 file layout).
#
# Run parameters:
#   probe = p1..p9       which probe module to run
#   sd, ed = YYYY-MM-DD  optional window override (default window per probe)
#
# Isolation (P0): this project contains only probe files authorized by the
# Phase 3B-1 directive. Frozen project 39591404 is never imported, modified,
# or referenced at runtime.

# region imports
from AlgorithmImports import *
# endregion

from probe_common import assert_log, tstamp


class DevProbeDispatcher(QCAlgorithm):

    def initialize(self):
        probe = (self.get_parameter("probe") or "p1").lower()
        sd = self.get_parameter("sd")
        ed = self.get_parameter("ed")
        self._probe = probe
        self._dates_explicit = bool(sd or ed)
        self._last_od_slice_time = None
        if sd:
            self.set_start_date(datetime.strptime(sd, "%Y-%m-%d"))
        if ed:
            self.set_end_date(datetime.strptime(ed, "%Y-%m-%d"))
        self.set_cash(100000)
        self._data_hooks = []
        self._order_hooks = []
        self._end_hooks = []
        assert_log(
            self, probe.upper(),
            "boot probe=%s sd=%s ed=%s (Phase 3B-1 mechanism probe, no frozen source imported)" % (
                probe, sd, ed))
        if probe == "p1":
            from probe_p1 import setup as p_setup
        elif probe == "p2":
            from probe_p2 import setup as p_setup
        elif probe == "p3":
            from probe_p3 import setup as p_setup
        elif probe == "p4":
            from probe_p4 import setup as p_setup
        elif probe == "p5":
            from probe_p5 import setup as p_setup
        elif probe == "p6":
            from probe_p6 import setup as p_setup
        elif probe == "p7":
            from probe_p7 import setup as p_setup
        elif probe == "p8":
            from probe_p8 import setup as p_setup
        elif probe == "p9":
            from probe_p9 import setup as p_setup
        elif probe == "p3r1":
            from probe_p3r1 import setup as p_setup
        elif probe == "p4r1":
            from probe_p4r1 import setup as p_setup
        elif probe == "p5r1":
            from probe_p5r1 import setup as p_setup
        elif probe == "p6r1":
            from probe_p6r1 import setup as p_setup
        elif probe == "p8r1":
            from probe_p8r1 import setup as p_setup
        else:
            raise ValueError("unknown probe parameter: %s" % probe)
        p_setup(self)

    def on_data(self, data: Slice):
        self._last_od_slice_time = self.time
        for hook in list(self._data_hooks):
            hook(data)

    def on_order_event(self, order_event: OrderEvent):
        for hook in list(self._order_hooks):
            hook(order_event)

    def on_end_of_algorithm(self):
        for hook in list(self._end_hooks):
            hook()
