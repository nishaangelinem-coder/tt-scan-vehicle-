"""Pin-level stand-in for the chip on the demo board.

Lets scan_tester.py run on a PC with no hardware, and records every pin
operation so the same sequence can be replayed against the RTL.

defect: force one of the injected faults permanently, whatever the fault
select pins say. Used to check that the tester reports a bad chip.
"""
from scan_model import Model, CHAIN_MASK


class FakeBoard:
    name = "simulated chip"

    def __init__(self, defect=0):
        self.defect = defect
        self.ui = 0
        self.fault = 0
        self.q = 0              # scan copy state
        self.ref = Model()      # reference copy
        self.trace = []         # (operation, value) for replay

    def _fault(self):
        return self.defect or self.fault

    def set_ui(self, value):
        self.ui = value & 0xFF
        self.trace.append(("ui", self.ui))

    def set_fault(self, fault):
        self.fault = fault & 3
        self.trace.append(("fault", self.fault))

    def reset(self):
        self.q = 0
        self.ref = Model()
        self.trace.append(("reset", 0))

    def clock(self):
        d, op = self.ui & 0xF, (self.ui >> 4) & 3
        scan_en, scan_in = (self.ui >> 6) & 1, (self.ui >> 7) & 1
        self.ref.fault = self._fault()
        self.ref.step(d, op)
        if scan_en:
            self.q = ((self.q << 1) | scan_in) & CHAIN_MASK
        else:
            m = Model(self._fault())
            m.set_state(self.q)
            m.step(d, op)
            self.q = m.state()
        self.trace.append(("clock", 0))

    def _scan_outputs(self):
        m = Model()
        m.set_state(self.q)
        return m.outputs()

    def read_uo(self):
        po = self._scan_outputs()
        match = 1 if po == self.ref.outputs() else 0
        value = po | ((self.q >> 16) << 6) | (match << 7)
        self.trace.append(("uo", value))
        return value

    def read_uio(self):
        value = self.ref.outputs()
        self.trace.append(("uio", value))
        return value
