from cellenv_envelope import Layer, Policy, Pulse, CultureStore, evaluate, stack

DEVICE = Layer("device", "CL1 default", Policy(id="cl1", max_amplitude_ua=9.0, max_width_us=1000))
LAB = Layer("lab", "Lab A v3", Policy(id="lab", max_amplitude_ua=2.5, blocked_channels=frozenset({0, 7}),
                                      max_charge_per_culture_day_nc=1000))
TPL = Layer("template", "stim_response", Policy(id="tpl", max_amplitude_ua=3.0, max_width_us=400))


def sched(n=5, amp=2.0, width=200, ch=(10, 11), gap=1.0):
    return [(i * gap, list(ch), Pulse(width, amp)) for i in range(n)]


def test_stack_names_the_layer_that_sets_each_limit():
    rows = {r["item"]: r for r in stack([DEVICE, LAB, TPL])}
    assert rows["max_amplitude_ua"]["effective"] == 2.5 and rows["max_amplitude_ua"]["source"] == ["lab"]
    assert rows["max_width_us"]["effective"] == 400 and rows["max_width_us"]["source"] == ["lab", "template"]
    assert rows["blocked_channels"]["effective"] == [0, 7] and rows["blocked_channels"]["source"] == ["lab"]


def test_evaluate_reports_every_item_and_the_failing_one():
    r = evaluate([DEVICE, LAB, TPL], sched(amp=2.8), "C-07")
    assert not r["allowed"] and r["denied"] == ["AMPLITUDE"]
    amp = next(c for c in r["checks"] if c["code"] == "AMPLITUDE")
    assert amp["limit"] == 2.5 and amp["source"] == ["lab"]
    assert {c["code"] for c in r["checks"]} >= {"HEALTH", "CHANNELS", "AMPLITUDE", "WIDTH", "RATE", "RUN_BUDGET", "CULTURE_BUDGET"}


def test_evaluate_blocked_channel_and_budget():
    store = CultureStore()
    store.add("C-07", __import__("time").time(), 995)
    r = evaluate([DEVICE, LAB, TPL], sched(ch=(7, 8)), "C-07", store=store)
    assert set(r["denied"]) == {"CHANNELS", "CULTURE_BUDGET"}
    assert next(c for c in r["checks"] if c["code"] == "CHANNELS")["blocked"] == [7]
    assert r["budget"]["used_nc"] == 995


def test_evaluate_passes_and_has_no_side_effects():
    store = CultureStore()
    r = evaluate([DEVICE, LAB, TPL], sched(), "C-07", store=store)
    assert r["allowed"] and r["estimate"]["pulses"] == 5
    assert store.charge_on("C-07", __import__("time").time()) == 0


def test_health_scaling_is_named_as_source():
    lab = Layer("lab", "Lab", Policy(id="lab", max_amplitude_ua=2.0, health_tiers=((0.0, 0.0), (0.5, 0.5), (0.8, 1.0))))
    r = evaluate([lab], sched(amp=1.5), "C-1", health=0.6)
    amp = next(c for c in r["checks"] if c["code"] == "AMPLITUDE")
    assert not amp["ok"] and amp["limit"] == 1.0 and amp["source"] == ["health"]
    assert not evaluate([lab], sched(amp=0.5), "C-1", health=0.2)["allowed"]
