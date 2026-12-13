from evaluation.evaluation import evaluate_doc, prf


def g(t, s, e, label="X"):
    return {"type": t, "start": s, "end": e, "source_label": label}


def p(t, s, e):
    return {"type": t, "start": s, "end": e}


def test_exact_et_chevauchement():
    gold = [g("PERSON", 0, 10)]
    r = evaluate_doc(gold, [p("PERSON", 0, 8)])
    assert r["c"]["relaxed"]["PERSON"]["TP"] == 1
    assert r["c"]["strict"]["PERSON"]["FN"] == 1 and r["c"]["strict"]["PERSON"]["FP"] == 1


def test_mauvais_type_est_fn_et_fp():
    r = evaluate_doc([g("PERSON", 0, 10)], [p("ADDRESS", 0, 10)])
    assert r["c"]["relaxed"]["PERSON"]["FN"] == 1 and r["c"]["relaxed"]["ADDRESS"]["FP"] == 1
    assert r["any_cover"]["PERSON"] == 1


def test_hors_perimetre_ignore():
    r = evaluate_doc([g("OUT_OF_SCOPE", 0, 10, "AGE")], [p("PERSON", 0, 10)])
    assert not r["c"]["relaxed"]["PERSON"]["FP"]


def test_prf():
    m = prf(8, 2, 2)
    assert m["precision"] == 0.8 and m["recall"] == 0.8 and m["f1"] == 0.8


def test_preservation_et_forme():
    from evaluation.evaluation import preservation, shape
    text = "Jean a une fievre 38 aujourd'hui"
    gold = [g("PERSON", 0, 4)]
    total, wrong = preservation(text, gold, [p("PERSON", 0, 4), p("ADDRESS", 14, 19)])
    assert total == 5 and wrong == 1            # mots : a, une, fievre, aujourd, hui ; « fievre » masqué à tort
    assert shape("Ab-123x") == "Aa-999a"
