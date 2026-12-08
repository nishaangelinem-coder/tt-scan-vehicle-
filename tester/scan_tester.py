"""Tester for the scan-test vehicle (tt_um_nishaangeline_scan_vehicle).

On the Tiny Tapeout demo board (MicroPython on the RP2040):

    import scan_tester
    scan_tester.run()

On a PC, the same call runs against a simulated chip (fake_board.py).

Every test compares the chip with the model in scan_model.py. The fault tests
also record, per pattern, what the model predicts and what the chip did, and
can write those records to a CSV file for later analysis.
"""
from scan_model import Model, Rng, CHAIN, FAULTS, HOLD, LOAD, ADD, ROTX

PROJECT = "tt_um_nishaangeline_scan_vehicle"
OP_MIX = (HOLD, LOAD, LOAD, LOAD, ADD, ADD, ADD, ROTX)   # functional op weights


class DemoBoardIO:
    """Pin access through the Tiny Tapeout demo board firmware (ttboard)."""

    name = "demo board"

    def __init__(self):
        from ttboard.demoboard import DemoBoard
        from ttboard.mode import RPMode
        self.tt = DemoBoard.get()
        getattr(self.tt.shuttle, PROJECT).enable()
        self.tt.mode = RPMode.ASIC_RP_CONTROL
        self.tt.clock_project_stop()
        self.tt.uio_oe_pico.value = 0b11000000   # RP2040 drives fault[1:0] only
        self.tt.uio_in.value = 0
        self.tt.ui_in.value = 0

    def set_ui(self, value):
        self.tt.ui_in.value = value

    def set_fault(self, fault):
        self.tt.uio_in.value = (fault & 3) << 6

    def reset(self):
        self.tt.reset_project(True)
        for _ in range(3):                       # reset is synchronous
            self.tt.clock_project_once()
        self.tt.reset_project(False)

    def clock(self):
        self.tt.clock_project_once()

    def read_uo(self):
        return int(self.tt.uo_out.value)

    def read_uio(self):
        return int(self.tt.uio_out.value) & 0x3F


def ui_word(d=0, op=HOLD, scan_en=0, scan_in=0):
    return d | (op << 4) | (scan_en << 6) | (scan_in << 7)


class ScanTester:
    def __init__(self, io, log=None):
        self.io = io
        self.log = log          # open file for CSV records, or None
        self.results = []       # (test name, passed, detail)

    # ---- pin-level procedures -------------------------------------------
    def start(self, fault=0):
        self.io.set_ui(0)
        self.io.set_fault(fault)
        self.io.reset()

    def scan_load(self, q):
        for i in range(CHAIN - 1, -1, -1):       # bit 16 goes in first
            self.io.set_ui(ui_word(scan_en=1, scan_in=(q >> i) & 1))
            self.io.clock()

    def scan_unload(self):
        q = 0
        self.io.set_ui(ui_word(scan_en=1))
        for i in range(CHAIN - 1, -1, -1):       # bit 16 comes out first
            q |= ((self.io.read_uo() >> 6) & 1) << i
            self.io.clock()
        return q

    def scan_pattern(self, q, d, op):
        """Load state q, apply d/op for one capture clock, unload.
        Returns (outputs after capture, captured state)."""
        self.scan_load(q)
        self.io.set_ui(ui_word(d=d, op=op))
        self.io.clock()
        po = self.io.read_uo() & 0x3F
        return po, self.scan_unload()

    # ---- bookkeeping ------------------------------------------------------
    def _record(self, name, passed, detail):
        self.results.append((name, passed, detail))
        print("%-4s %-24s %s" % ("PASS" if passed else "FAIL", name, detail))

    def _csv(self, *fields):
        if self.log:
            self.log.write(",".join(str(f) for f in fields) + "\n")

    # ---- tests ------------------------------------------------------------
    def test_reset(self):
        self.start()
        uo, uio = self.io.read_uo(), self.io.read_uio()
        self._record("reset", uo == 0xA0 and uio == 0x20,
                     "uo_out=0x%02X (expect 0xA0), uio=0x%02X (expect 0x20)" % (uo, uio))

    def test_functional(self, cycles=2000, seed=1):
        """Both copies against the model, scan_en low."""
        self.start()
        rng, m, bad = Rng(seed), Model(), 0
        for _ in range(cycles):
            d, op = rng.bits(4), OP_MIX[rng.bits(3)]
            self.io.set_ui(ui_word(d=d, op=op))
            self.io.clock()
            m.step(d, op)
            uo = self.io.read_uo()
            if (uo & 0x3F) != m.outputs() or self.io.read_uio() != m.outputs() or not uo >> 7:
                bad += 1
        self._record("functional", bad == 0, "%d of %d cycles wrong" % (bad, cycles))

    def test_chain(self, patterns=20, seed=2):
        """Shift patterns through the chain and read them back."""
        self.start()
        rng, bad = Rng(seed), 0
        fixed = [0, (1 << CHAIN) - 1, 0x0AAAA, 0x15555]
        for q in fixed + [rng.bits(CHAIN) for _ in range(patterns)]:
            self.scan_load(q)
            if self.scan_unload() != q:
                bad += 1
        self._record("scan chain", bad == 0, "%d of %d patterns wrong" % (bad, patterns + len(fixed)))

    def test_scan_capture(self, patterns=300, seed=3):
        """Load-capture-unload on the fault-free circuit."""
        self.start()
        rng, bad = Rng(seed), 0
        for n in range(patterns):
            q, d, op = rng.bits(CHAIN), rng.bits(4), rng.bits(2)
            m = Model()
            m.set_state(q)
            m.step(d, op)
            po, cap = self.scan_pattern(q, d, op)
            ok = cap == m.state() and po == m.outputs()
            bad += 0 if ok else 1
            self._csv("scan", 0, n, q, d, op, m.state(), m.state(), cap)
        self._record("scan capture", bad == 0, "%d of %d patterns wrong" % (bad, patterns))

    def test_fault_scan(self, patterns=200, seed=10):
        """Grade random scan patterns against each injected fault.
        predicted: patterns the model says detect the fault.
        observed : patterns whose chip response differs from fault-free."""
        for fault in FAULTS:
            self.start(fault)
            rng = Rng(seed + fault)
            predicted = observed = disagree = 0
            for n in range(patterns):
                q, d, op = rng.bits(CHAIN), rng.bits(4), rng.bits(2)
                good, bad = Model(), Model(fault)
                for m in (good, bad):
                    m.set_state(q)
                    m.step(d, op)
                _, cap = self.scan_pattern(q, d, op)
                predicted += 1 if bad.state() != good.state() else 0
                observed += 1 if cap != good.state() else 0
                disagree += 1 if cap != bad.state() else 0
                self._csv("fault_scan", fault, n, q, d, op, good.state(), bad.state(), cap)
            self._record("fault %d by scan" % fault, disagree == 0 and observed > 0,
                         "detected by %d of %d patterns (model predicts %d), %d responses differ from model"
                         % (observed, patterns, predicted, disagree))

    def test_fault_functional(self, cycles=500, seed=20):
        """Same faults, functional test only: cycles until the pins first differ
        from the fault-free circuit."""
        for fault in FAULTS:
            self.start(fault)
            rng, good, bad = Rng(seed + fault), Model(), Model(fault)
            first_pred = first_obs = None
            disagree = 0
            for n in range(1, cycles + 1):
                d, op = rng.bits(4), OP_MIX[rng.bits(3)]
                self.io.set_ui(ui_word(d=d, op=op))
                self.io.clock()
                good.step(d, op)
                bad.step(d, op)
                po = self.io.read_uo() & 0x3F
                if first_pred is None and bad.outputs() != good.outputs():
                    first_pred = n
                if first_obs is None and po != good.outputs():
                    first_obs = n
                disagree += 1 if po != bad.outputs() else 0
                self._csv("fault_func", fault, n, "", d, op, good.outputs(), bad.outputs(), po)
            self._record("fault %d functional" % fault, disagree == 0 and first_obs == first_pred,
                         "first seen at cycle %s (model predicts %s), %d responses differ from model"
                         % (first_obs, first_pred, disagree))

    def run_all(self):
        print("Scan-test vehicle tester on %s" % self.io.name)
        self._csv("test", "fault", "index", "state_in", "d", "op",
                  "expected_fault_free", "expected_faulty", "observed")
        self.test_reset()
        self.test_functional()
        self.test_chain()
        self.test_scan_capture()
        self.test_fault_scan()
        self.test_fault_functional()
        self.start()                              # leave the chip fault-free
        failed = [r[0] for r in self.results if not r[1]]
        print("%d of %d tests passed%s" % (len(self.results) - len(failed), len(self.results),
                                           "" if not failed else "; FAILED: " + ", ".join(failed)))
        return not failed


def make_io():
    try:
        return DemoBoardIO()
    except ImportError:                           # no ttboard: running on a PC
        from fake_board import FakeBoard
        return FakeBoard()


def run(csv_path=None, io=None):
    """Run every test. csv_path: file to receive one record per pattern."""
    io = io or make_io()
    if csv_path is None:
        return ScanTester(io).run_all()
    with open(csv_path, "w") as log:
        return ScanTester(io, log).run_all()


if __name__ == "__main__":
    run()
