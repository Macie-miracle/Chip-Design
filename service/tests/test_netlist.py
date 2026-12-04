from workbench.examples import rc_lowpass
from workbench.netlist import build_netlist, port_position
from workbench.library import COMPONENT_KINDS
from workbench.schema import Component, ModelDef


def codes(nl):
    return {d.code for d in nl.diagnostics}


def test_rc_netlist():
    nl = build_netlist(rc_lowpass())
    assert nl.ok, nl.diagnostics
    lines = nl.text.splitlines()
    assert "R1 in out 1000" in lines
    assert "C1 out 0 1e-07" in lines
    assert any(l.startswith("V1 in 0 DC 0 AC 1 PULSE(") for l in lines)
    assert nl.nodes == ["in", "out"]
    assert nl.vectors() == ["v(in)", "v(out)", "i(v1)"]


def test_rotation():
    c = Component(id="x", kind="R", x=10, y=0, rotation=90)
    ports = COMPONENT_KINDS["R"]["ports"]
    assert port_position(c, ports[0]) == (10, -3)
    assert port_position(c, ports[1]) == (10, 3)


def test_no_ground_and_unconnected():
    d = rc_lowpass()
    d.components = [c for c in d.components if c.kind != "GND"]
    d.wires = [w for w in d.wires if w.id not in ("wir_3", "wir_4")]
    nl = build_netlist(d)
    assert not nl.ok
    assert "no_ground" in codes(nl)
    assert "unconnected_port" in codes(nl)


def test_bad_unit_message_is_actionable():
    d = rc_lowpass()
    next(c for c in d.components if c.ref == "R1").params["resistance"] = "1kF"
    nl = build_netlist(d)
    msg = next(x for x in nl.diagnostics if x.code == "bad_unit").message
    assert "R1" in msg and "Ω" in msg


def test_missing_and_incompatible_models():
    d = rc_lowpass()
    d.components.append(Component(id="cmp_d", kind="D", ref="D1", x=40, y=40, model="NOPE"))
    assert "missing_model" in codes(build_netlist(d))
    d.components[-1].model = "NMOS_L1"
    assert "incompatible_model" in codes(build_netlist(d))
    d.models.append(ModelDef(name="MYD", type="D", params={"IS": "1e-15"}))
    d.components[-1].model = "MYD"
    assert {"missing_model", "incompatible_model"}.isdisjoint(codes(build_netlist(d)))


def test_duplicate_ref():
    d = rc_lowpass()
    next(c for c in d.components if c.ref == "C1").ref = "R1"
    assert "duplicate_ref" in codes(build_netlist(d))


def test_floating_island():
    from workbench.schema import PortRef, Wire
    d = rc_lowpass()
    d.components += [Component(id="cmp_a", kind="R", ref="R9", x=50, y=50, params={"resistance": "1k"}),
                     Component(id="cmp_b", kind="R", ref="R8", x=50, y=60, params={"resistance": "1k"})]
    d.wires += [Wire(id="w_a", a=PortRef(component="cmp_a", port="p"), b=PortRef(component="cmp_b", port="p")),
                Wire(id="w_b", a=PortRef(component="cmp_a", port="n"), b=PortRef(component="cmp_b", port="n"))]
    nl = build_netlist(d)
    assert "floating_net" in codes(nl)
