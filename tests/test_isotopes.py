"""Isótopos Mössbauer (core.isotopes): el ⁵⁷Fe da exactamente las constantes
de siempre, que es lo que garantiza que el núcleo no cambia."""
import numpy as np
import pytest

from core import constants
from core.isotopes import (FE57, FE57_NORMOS_SITE, ISOTOPES, SN119, get_isotope,
                           natural_width_mm_s, zeeman_lines_half_to_three_halves)


def test_fe57_da_las_constantes_de_siempre():
    assert constants.E_GAMMA == 14.4125e3 * 1.602176634e-19
    assert constants.G_GROUND == 0.09044 / 0.5
    assert constants.G_EXCITED == -0.1549 / 1.5
    assert constants.BHF_DEFAULT_T == 33.0
    assert constants.NATURAL_WIDTH == 0.097
    assert FE57.spin_structure == (0.5, 1.5)


def test_patron_normos_sale_de_la_formula_del_isotopo():
    pat = zeeman_lines_half_to_three_halves(**FE57_NORMOS_SITE, bhf_t=33.0)
    assert np.array_equal(pat, constants.SEXTET_PATTERNS["normos"])
    # Las posiciones documentadas en CLAUDE.md
    assert np.allclose(np.abs(pat[3:]), [0.8410, 3.0836, 5.3261], atol=1e-4)
    # Simétrico y escala con el campo
    assert np.allclose(pat, -pat[::-1])
    half = zeeman_lines_half_to_three_halves(**FE57_NORMOS_SITE, bhf_t=16.5)
    assert np.allclose(half, pat / 2)


def test_con_los_momentos_del_fe57_el_patron_es_casi_el_de_normos():
    """Con los datos nucleares de FE57 (no los de SITE) el patrón difiere un
    0,15-0,32 %: Eγ 14.4125 frente a 14.4 keV y μ_g 0.09044 frente a 0.090604.
    Misma fórmula; por eso la calibración usa el patrón, no los momentos."""
    pat = zeeman_lines_half_to_three_halves(
        e_gamma_kev=FE57.e_gamma_ev / 1e3, mu_ground=FE57.mu_ground,
        g_ratio=FE57.g_ratio, bhf_t=33.0)
    assert np.allclose(pat, constants.SEXTET_PATTERNS["normos"], rtol=4e-3)


def test_registro():
    assert get_isotope() is FE57 and get_isotope("Fe57") is FE57
    assert set(ISOTOPES) == {"Fe57", "Sn119"}
    assert get_isotope("Sn119") is SN119
    with pytest.raises(ValueError):
        get_isotope("Eu151")


# ── ¹¹⁹Sn ───────────────────────────────────────────────────────────────────

def test_datos_del_sn119():
    """ENSDF (A = 119, 2008), vía LiveChart del OIEA."""
    assert SN119.spin_structure == (0.5, 1.5)
    assert SN119.e_gamma_ev == 23.871e3
    assert (SN119.mu_ground, SN119.mu_excited) == (-1.0459, 0.633)
    assert SN119.g_ratio == pytest.approx(-0.2017, abs=1e-4)
    # Γ = ħ·ln2/T½ → 0.318 mm/s; con la misma fórmula, el Fe da su 0.097.
    assert SN119.natural_width == pytest.approx(0.3178, abs=1e-4)
    assert natural_width_mm_s(FE57.e_gamma_ev, FE57.half_life_s) == pytest.approx(0.097, abs=1e-3)


def _lineas_por_subniveles(iso, bhf_t):
    """Cálculo directo, independiente de la fórmula: E = −g_e·μN·B·m_e + g_g·μN·B·m_g
    para las seis transiciones M1 (Δm = 0, ±1), con su peso de Clebsch-Gordan."""
    bf = 3.152452e-11 * 2.99792458e11 / (iso.e_gamma_ev / 1e3)
    lineas = []
    for mg, me, peso in ((-.5, -1.5, 3), (-.5, -.5, 2), (-.5, .5, 1),
                         (.5, -.5, 1), (.5, .5, 2), (.5, 1.5, 3)):
        e = (-iso.g_excited * me + iso.g_ground * mg) * bhf_t * bf
        lineas.append((e, peso, abs(me)))
    return sorted(lineas)


@pytest.mark.parametrize("iso", [FE57, SN119])
def test_patron_ordenado_conserva_intensidades_y_cuadrupolo(iso):
    """Con μ_g < 0 (Sn) los subniveles se invierten, pero ordenadas por velocidad
    las líneas siguen siendo 3:2:1:1:2:3 y |m_e| = 3/2 en las exteriores: el
    mismo LINE_QUAD_PATTERN y las mismas intensidades valen para los dos."""
    lineas = _lineas_por_subniveles(iso, 10.0)
    assert [w for _, w, _ in lineas] == [3, 2, 1, 1, 2, 3]
    signo_q = [1 if me == 1.5 else -1 for _, _, me in lineas]
    assert np.array_equal(np.sign(constants.LINE_QUAD_PATTERN), signo_q)
    assert np.allclose(iso.sextet_pattern(10.0), [e for e, _, _ in lineas])


def test_sextete_del_sn_es_mas_ancho_que_el_del_fe():
    """El momento del fundamental del Sn es ~11 veces el del Fe: a igual campo
    su sextete es ~4 veces más ancho (Sn en α-Fe, 8.1 T → líneas en ±5.4 mm/s)."""
    assert SN119.sextet_pattern(8.1)[-1] == pytest.approx(5.38, abs=0.02)
    assert SN119.sextet_pattern(10)[-1] / FE57.sextet_pattern(10)[-1] == pytest.approx(4.1, abs=0.1)


def test_isotopo_activo_cambia_el_patron_y_se_restaura():
    fe = constants.active_sextet_pattern().copy()
    assert constants.active_isotope_name() == "Fe57"
    with constants.isotope("Sn119"):
        assert constants.active_isotope() is SN119
        assert np.allclose(constants.active_sextet_pattern(), SN119.sextet_pattern(33.0))
        # El convenio del Fe no afecta a otro isótopo.
        with constants.sextet_pattern("legacy"):
            assert np.allclose(constants.active_sextet_pattern(), SN119.sextet_pattern(33.0))
    assert constants.active_isotope_name() == "Fe57"
    assert np.array_equal(constants.active_sextet_pattern(), fe)
    with pytest.raises(ValueError):
        constants.set_isotope("Xx1")
    assert constants.active_isotope_name() == "Fe57"


def test_hamiltoniano_completo_del_sn_coincide_con_el_primer_orden():
    """β = 0: Kündig exacto = primer orden (+ΔEQ/2 en las exteriores)."""
    from core import hamiltonian
    from core.physics import sextet_line_positions
    with constants.isotope("Sn119"):
        we, wg = hamiltonian._omegas_33t()
        assert we > 0 > wg
        k = hamiltonian.kundig_sextet_positions(5.0, 0.0, 0.3, 0.0)
        assert np.allclose(k, sextet_line_positions(0.0, 0.3, 5.0))


def test_relajacion_y_doppler_usan_el_isotopo_activo():
    from core import phase_id, physics
    fe_rate, fe_sod = physics._relax_rate_per_mm_s(), phase_id.second_order_doppler(300)
    with constants.isotope("Sn119"):
        assert physics._relax_rate_per_mm_s() / fe_rate == pytest.approx(23.871 / 14.4125)
        # Doppler de 2.º orden ∝ 1/M (misma θ).
        assert phase_id.second_order_doppler(300) / fe_sod == pytest.approx(
            56.935 / 118.903311, rel=1e-6)
    assert physics._relax_rate_per_mm_s() == fe_rate


def test_isotopo_en_la_sesion_y_en_el_ajuste():
    from core.session import ModelState
    ms = ModelState.defaults()
    assert ms.isotope == "Fe57"
    assert "isotope" not in ms.to_model_state_dict()     # las sesiones de Fe no cambian
    ms.apply_template({"isotope": "Sn119"})
    assert ms.to_model_state_dict()["isotope"] == "Sn119"
    with pytest.raises(ValueError):
        ms.apply_template({"isotope": "nada"})


def test_ajuste_de_un_sextete_de_sn_recupera_sus_parametros():
    """Sextete sintético de ¹¹⁹Sn (Sn en una matriz magnética, 8 T) ajustado
    con isotope="Sn119"; con el patrón del Fe el mismo ajuste no casa."""
    from core.fit_engine import Component, FitState, fit_discrete, model_from_values
    v = np.linspace(-9, 9, 400)
    comp = [Component(idx=1, enabled=True, kind="Sextete")]
    true = {"baseline": 1.0, "slope": 0.0, "s1_delta": 1.5, "s1_quad": 0.1,
            "s1_bhf": 8.0, "s1_gamma1": 0.8, "s1_gamma2": 0.8, "s1_gamma3": 0.8,
            "s1_depth": 0.04, "s1_int1": 3.0, "s1_int2": 2.0, "s1_int3": 1.0}
    with constants.isotope("Sn119"):
        y = model_from_values(v, true, comp, [])
    rng = np.random.default_rng(7)
    y = y + rng.normal(0, 0.001, v.size)
    start = dict(true, s1_delta=1.3, s1_bhf=7.5, s1_quad=0.0)
    fixed = {k: k.startswith("s1_int") or k in ("s1_gamma2", "s1_gamma3", "slope") for k in start}
    bounds = {"s1_delta": (-3, 5), "s1_quad": (-2, 2), "s1_bhf": (0, 20), "s1_gamma1": (0.3, 2),
              "s1_depth": (0, 0.2), "baseline": (0.9, 1.1)}

    def ajusta(iso):
        st = FitState(velocity=v, y_data=y, sigma_data=np.full_like(v, 0.001), values=dict(start),
                      fixed=fixed, bounds=bounds, components=comp, fit_strategy="local",
                      isotope=iso)
        return fit_discrete(st)

    res = ajusta("Sn119")
    assert constants.active_isotope_name() == "Fe57"      # el ajuste lo restaura
    assert res.values["s1_bhf"] == pytest.approx(8.0, abs=0.02)
    assert res.values["s1_delta"] == pytest.approx(1.5, abs=0.01)
    assert res.values["s1_quad"] == pytest.approx(0.1, abs=0.02)
    assert res.stats["red_chi2"] < 1.3
    assert ajusta(None).stats["red_chi2"] > 10


def test_fuera_del_ajuste_tambien_manda_el_isotopo_del_modelo():
    """Áreas y bootstrap evalúan el modelo fuera de ``fit_discrete``: dan lo
    mismo se llamen con el ⁵⁷Fe activo (lo normal) o con el ¹¹⁹Sn."""
    from core.batch_fit import component_areas
    from core.fit_engine import (Component, FitState, bootstrap_errors, fit_discrete,
                                 model_from_values)
    from core.session import ModelState
    # Ventana estrecha: el área dentro de ella depende de dónde caen las líneas.
    v = np.linspace(-4, 4, 200)
    vals = {"baseline": 1.0, "slope": 0.0, "s1_delta": 0.0, "s1_quad": 0.0, "s1_bhf": 5.0,
            "s1_gamma1": 0.8, "s1_gamma2": 0.8, "s1_gamma3": 0.8, "s1_depth": 0.05,
            "s1_int1": 3.0, "s1_int2": 2.0, "s1_int3": 1.0}
    ms = ModelState.defaults()
    ms.apply_template({"isotope": "Sn119"})
    ms.vars.update(vals)
    fuera = component_areas(ms, dict(ms.vars), v)
    with constants.isotope("Sn119"):
        dentro = component_areas(ms, dict(ms.vars), v)
    assert fuera and fuera == dentro

    comp = [Component(idx=1, enabled=True, kind="Sextete")]
    with constants.isotope("Sn119"):
        y = model_from_values(v, vals, comp, [])
    y = y + np.random.default_rng(3).normal(0, 0.001, v.size)
    st = FitState(velocity=v, y_data=y, sigma_data=np.full_like(v, 0.001), values=dict(vals),
                  fixed={k: k not in ("s1_bhf", "s1_depth") for k in vals},
                  bounds={"s1_bhf": (0, 20), "s1_depth": (0, 0.2)}, components=comp,
                  fit_strategy="local", isotope="Sn119")
    base = fit_discrete(st)
    bs = bootstrap_errors(st, n_rep=12, base=base)
    assert np.mean(bs.samples["s1_bhf"]) == pytest.approx(base.values["s1_bhf"], abs=0.05)
    assert constants.active_isotope_name() == "Fe57"


# ── Rangos, detección y fases por isótopo ───────────────────────────────────

def _base_sn(comps, *, vmax=8.0, ruido=0.0008, semilla=11):
    """``FitState`` de un espectro sintético de ¹¹⁹Sn, con el modelo de fábrica."""
    from core.fit_engine import Component, model_from_values
    from core.session import ModelState
    v = np.linspace(-vmax, vmax, 400)
    vals = {"baseline": 1.0, "slope": 0.0}
    cs = []
    for i, (kind, p) in enumerate(comps, start=1):
        base = {"delta": 0.0, "quad": 0.0, "bhf": 0.0, "gamma1": 0.85, "gamma2": 1.0,
                "gamma3": 1.0, "depth": 0.05, "int1": 3.0, "int2": 2.0, "int3": 1.0}
        if kind == "Doblete":
            base.update(int1=1.0, int2=1.0)
        vals.update({f"s{i}_{k}": float(x) for k, x in {**base, **p}.items()})
        cs.append(Component(idx=i, enabled=True, kind=kind))
    with constants.isotope("Sn119"):
        y = model_from_values(v, vals, cs, [])
    y = y + np.random.default_rng(semilla).normal(0, ruido, v.size)
    ms = ModelState.defaults()
    ms.set_isotope("Sn119")
    return ms.build_fit_state(velocity=v, y_data=y, sigma_data=np.full_like(v, ruido),
                              counts=None, norm_factor=None)


def test_rangos_del_isotopo_y_los_del_fe_intactos(monkeypatch):
    from core import param_overrides as po
    from core.params import COMPONENT_FIT_BOUNDS, COMPONENT_PARAM_SPECS, component_fit_bounds
    assert component_fit_bounds() is COMPONENT_FIT_BOUNDS
    assert component_fit_bounds("Sn119")["delta"] == (-3.0, 6.0)
    # Un límite cambiado por el usuario es de ⁵⁷Fe: no pisa al del Sn.
    monkeypatch.setattr(po, "load_raw", lambda: {"component": {"delta": {"hi": 2.0}}})
    assert po.effective_component_specs()["delta"].hi == 2.0
    assert po.component_fit_bound_overrides() == {"delta": (None, 2.0)}
    with constants.isotope("Sn119"):
        assert po.effective_component_specs()["delta"].hi == 6.0
        assert po.component_fit_bound_overrides() == {}
        # Lo que el Sn no redefine es lo de siempre.
        assert po.effective_component_specs()["int1"] == COMPONENT_PARAM_SPECS["int1"]


def test_la_anchura_de_la_fuente_sigue_al_isotopo():
    from core.session import ModelState
    ms = ModelState.defaults()
    ms.set_isotope("Sn119")
    assert ms.vars["src_fwhm"] == SN119.natural_width
    ms.set_isotope("Fe57")
    assert ms.vars["src_fwhm"] == FE57.natural_width
    ms.vars["src_fwhm"] = 0.2              # elegida a mano: se respeta
    ms.set_isotope("Sn119")
    assert ms.vars["src_fwhm"] == 0.2
    ms = ModelState.defaults()
    ms.apply_template({"isotope": "Sn119", "vars": {"src_fwhm": 0.097}})
    assert ms.vars["src_fwhm"] == 0.097    # la plantilla manda


@pytest.mark.parametrize("comps,esperado", [
    ([("Sextete", {"delta": 1.8, "bhf": 8.0})], {"bhf": 8.0, "delta": 1.8}),
    # SnS-like: Sn(II), δ = 3.3: fuera del rango de δ del ⁵⁷Fe (≤ 3, inicio ≤ 2.5).
    ([("Doblete", {"delta": 3.3, "quad": 1.6})], {"quad": 1.6, "delta": 3.3}),
])
def test_deteccion_automatica_en_sn(comps, esperado):
    """Detectar y proponer sin decir nada: tipo y parámetros, llamando con el
    ⁵⁷Fe activo (manda el isótopo del ``FitState``)."""
    from core.component_detection import evaluate_detection
    rep = evaluate_detection(_base_sn(comps))
    assert [k for _i, k, _g in rep.final.components] == [comps[0][0]]
    for k, x in esperado.items():
        assert abs(rep.final.values[f"s1_{k}"]) == pytest.approx(x, abs=0.05)
    assert rep.final.red_chi2 < 1.4


def test_las_fases_son_las_del_isotopo():
    from core.compound_library import CompoundEntry
    from core.phase_id import suggest_phases
    assert suggest_phases(0.37, quad=-0.2, bhf=51.5, kind="Sextete")      # hematita
    sn = {"sample": "SnO₂", "IS_mm_s": 0.0, "QS_mm_s": 0.5, "isotope": "Sn119"}
    assert not suggest_phases(0.0, quad=0.5, kind="Doblete", db=(sn,))
    with constants.isotope("Sn119"):
        assert suggest_phases(0.37, quad=-0.2, bhf=51.5, kind="Sextete") == []
        assert suggest_phases(0.0, quad=0.5, kind="Doblete", db=(sn,))[0].sample == "SnO₂"
        e = CompoundEntry(kind="Doblete", params={"delta": 0.0})
    assert e.to_dict()["isotope"] == "Sn119"
    assert CompoundEntry.from_dict(e.to_dict()).isotope == "Sn119"
    assert "isotope" not in CompoundEntry(kind="Doblete", params={}).to_dict()


def test_normos_solo_con_fe57():
    from core.normos_job import model_state_to_job
    from core.session import ModelState
    ms = ModelState.defaults()
    ms.set_isotope("Sn119")
    with pytest.raises(ValueError):
        model_state_to_job(ms.to_model_state_dict())


# ── Validación ──────────────────────────────────────────────────────────────

def _ocho_transiciones(iso, b, deq, theta):
    """Cálculo aparte, sin nada de ``core.hamiltonian``: H_e = −g_e·μN·B·I_z +
    (ΔEQ/6)(3·I_z'² − 15/4), con z' a ``theta`` del campo, menos ±g_g·μN·B/2."""
    k = 3.152452e-11 * 2.99792458e11 / (iso.e_gamma_ev / 1e3) * b
    m = np.array([1.5, 0.5, -0.5, -1.5])
    iz = np.diag(m)
    up = np.diag(np.sqrt(15 / 4 - m[1:] * (m[1:] + 1)), 1)
    ix = (up + up.T) / 2
    izp = np.cos(theta) * iz + np.sin(theta) * ix
    he = -iso.g_excited * k * iz + deq / 6 * (3 * izp @ izp - 15 / 4 * np.eye(4))
    e = np.linalg.eigvalsh(he)
    return np.sort([x - s * iso.g_ground * k / 2 for x in e for s in (-1, 1)])


@pytest.mark.parametrize("theta", [0.0, 0.6, 1.2, np.pi / 2])
@pytest.mark.parametrize("b,deq", [(8.1, 0.5), (3.0, -2.5), (15.0, 1.5)])
def test_hamiltoniano_del_sn_contra_un_calculo_aparte(b, deq, theta):
    from core.hamiltonian import full_hamiltonian_lines
    with constants.isotope("Sn119"):
        pos, *_ = full_hamiltonian_lines(b, 0.0, deq, theta=theta)
    assert np.allclose(np.sort(pos), _ocho_transiciones(SN119, b, deq, theta), atol=2e-4)


@pytest.mark.parametrize("kind,real", [
    ("Singlete", {"delta": 1.48}),
    ("Doblete", {"delta": 2.7, "quad": 1.4}),
    ("Doblete", {"delta": 0.0, "quad": 0.5}),       # SnO₂: sin resolver
    ("Sextete", {"delta": 1.5, "bhf": 8.1}),
])
def test_banco_sintetico_de_sn_sin_sesgo_y_con_errores_correctos(kind, real):
    """Los tirones (ajustado − real)/σ tienen media 0 y desviación 1."""
    from core.fit_engine import fit_discrete
    n = 24
    tirones = {k: [] for k in real}
    for seed in range(n):
        st = _base_sn([(kind, real)], semilla=seed)
        c = st.components[0]
        c.kind = kind
        for k, x in real.items():
            st.values[f"s1_{k}"] = x + {"delta": 0.1, "quad": 0.15, "bhf": 0.6}[k]
        st.values["s1_gamma1"] = 1.0
        if kind == "Doblete":               # fijas: las dos líneas iguales
            st.values.update(s1_int1=1.0, s1_int2=1.0)
        st.multistart_n = 0
        libres = {"baseline", "slope", "s1_gamma1", "s1_depth", *(f"s1_{k}" for k in real)}
        st.fixed.update({k: k not in libres for k in st.fixed})
        res = fit_discrete(st)
        for k, x in real.items():
            tirones[k].append((res.values[f"s1_{k}"] - x) / res.errors[f"s1_{k}"])
    for k, t in tirones.items():
        assert abs(np.mean(t)) < 4 / np.sqrt(n), (k, np.mean(t))
        assert 0.5 < np.std(t) < 1.6, (k, np.std(t))


def test_fases_de_sn_del_programa():
    from core.phase_id import load_reference_db, suggest_phases
    sn = [e for e in load_reference_db() if e.get("isotope") == "Sn119"]
    assert sn and all(e["reference_url"].startswith("https://") for e in sn)
    with constants.isotope("Sn119"):
        assert "SnO₂" in suggest_phases(0.0, quad=0.52, kind="Doblete")[0].sample
        assert suggest_phases(3.9, quad=0.15, kind="Doblete")[0].sample == "CsSnBr₃"
    assert all("Sn" not in m.sample for m in suggest_phases(0.0, quad=0.52, kind="Doblete"))
