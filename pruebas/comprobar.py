#!/usr/bin/env python3
"""
Comprobaciones de la app, para pasar ANTES de cada subida.

    python3 pruebas/comprobar.py

Abre la app en un navegador de verdad, pulsa botones y mira que todo siga
en su sitio. Existe porque tres cosas (la tarjeta de dominadas, la leyenda
del calendario y la hora de actualización) llegaron rotas al móvil sin que
nadie se enterara: las tres eran efectos colaterales de cambios hechos en
otra pantalla, y las tres se habrían visto aquí.

Si algo sale FALLA, no se sube hasta arreglarlo.
"""

import asyncio
import sys
import time
from pathlib import Path

try:
    from playwright.async_api import async_playwright
except ImportError:
    print("Falta Playwright:  pip install playwright && playwright install chromium")
    sys.exit(2)

APP = "file://" + str(Path(__file__).resolve().parent.parent / "index.html")

fallos, pasadas = [], 0
grupo_actual = ""


def grupo(nombre):
    global grupo_actual
    grupo_actual = nombre
    print(f"\n{nombre}")


def ok(condicion, texto, detalle=""):
    global pasadas
    if condicion:
        pasadas += 1
        print(f"  ok    {texto}")
    else:
        fallos.append(f"{grupo_actual} · {texto}" + (f"  ({detalle})" if detalle else ""))
        print(f"  FALLA {texto}" + (f"   → {detalle}" if detalle else ""))


async def nueva_pagina(ctx):
    """Abre la app y espera a que termine de arrancar. Ya no hay que marcar
    ningún reinicio como hecho: desde el 30/12/2026 la app no borra nada
    sola."""
    pg = await ctx.new_page()
    errores = []
    pg.on("pageerror", lambda e: errores.append(str(e)))
    pg.on("console", lambda m: errores.append("consola: " + m.text) if m.type == "error" else None)
    await pg.goto(APP)
    # La marca appListo es la última línea del arranque: antes de eso el propio
    # arranque todavía puede pisar el día y la fecha de la sesión.
    await pg.wait_for_function("() => window.appListo === true", timeout=15000)
    return pg, errores


# ───────────────────────────────────────────────────────────────────
async def arranque(ctx):
    grupo("ARRANQUE")
    t0 = time.time()
    pg, errs = await nueva_pagina(ctx)
    ms = (time.time() - t0) * 1000
    ok(not errs, "arranca sin errores de JavaScript", str(errs[:2]))
    ok(ms < 5000, f"arranca en {ms:.0f} ms")
    for pantalla in ["entreno", "rutina", "progreso", "fisico", "ajustes"]:
        await pg.evaluate(f"showScreen('{pantalla}')")
        await pg.wait_for_timeout(250)
    ok(not errs, "las cinco pantallas abren sin errores", str(errs[:2]))
    await pg.close()


async def rutina(ctx):
    grupo("RUTINA")
    pg, errs = await nueva_pagina(ctx)
    dias = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado"]
    await pg.evaluate("showScreen('entreno')")
    for d in dias:
        await pg.evaluate(f"selectDay('{d}')")
        await pg.wait_for_timeout(300)
        n = await pg.evaluate("() => exsDelDia().length")
        ok(n > 0, f"{d} carga sus ejercicios ({n})")
    # 164 series es la cuenta de siempre y NO incluye el EMOM de dominadas
    # del miércoles, que en SERIES figura como 1.
    total = await pg.evaluate("""() => { let t=0; Object.keys(SERIES).forEach(d =>
        Object.keys(SERIES[d]).forEach(e => t += SERIES[d][e])); return t; }""")
    emom = await pg.evaluate("getSeries('miercoles','DOMINADAS')")
    ok(total - emom == 164, f"el volumen semanal sigue en 164 series (hay {total - emom})")
    por_dia = await pg.evaluate("""() => { const o={};
        ["lunes","martes","miercoles","jueves","viernes","sabado"].forEach(d => {
          o[d] = ROUTINE[d].reduce((a,e) => a + getSeries(d,e), 0); }); return o; }""")
    esperado = {"lunes": 35, "martes": 26, "miercoles": 21,
                "jueves": 25, "viernes": 32, "sabado": 26}
    ok(por_dia == esperado, "y el reparto por día no ha cambiado", str(por_dia))
    orden_v = await pg.evaluate("() => { selectDay('viernes'); return exsDelDia(); }")
    ok(orden_v[:3] == ["DOMINADAS", "EXTENSIÓN OVERHEAD", "REMO HAMMER"],
       "el viernes empieza por dominadas+overhead y luego remo", str(orden_v[:3]))
    orden_l = await pg.evaluate("() => { selectDay('lunes'); return exsDelDia(); }")
    ok(orden_l[2] == "ABS", "el lunes mete el abs entre press inclinado y pullover", str(orden_l[:4]))
    orden_j = await pg.evaluate("() => { selectDay('jueves'); return exsDelDia(); }")
    ok(orden_j[5:7] == ["ELEVACIONES LATERALES", "SÓLEO"],
       "el jueves separa elevaciones del press militar con el sóleo", str(orden_j[5:7]))
    ok(not errs, "sin errores al recorrer la semana", str(errs[:2]))
    await pg.close()


async def bloques(ctx):
    grupo("BLOQUES DE ALTERNANCIA")
    pg, errs = await nueva_pagina(ctx)
    await pg.evaluate("showScreen('entreno')")

    # los bloques de la rutina se resuelven contra ROUTINE
    esperados = {
        "lunes": 2, "martes": 0, "miercoles": 1,
        "jueves": 2, "viernes": 2, "sabado": 0,
    }
    for d, n in esperados.items():
        hay = await pg.evaluate(f"() => bloquesEfectivos('{d}').length")
        ok(hay == n, f"{d} tiene {n} bloque(s) de rutina", f"encontrados {hay}")

    # agonistas fuera: ni mismo grupo ni los pares declarados a mano
    malos = await pg.evaluate("""() => {
      const out = [];
      ["lunes","martes","miercoles","jueves","viernes","sabado"].forEach(d => {
        ROUTINE[d].forEach(ex => candidatosPara(d, ex).forEach(o => {
          const mismoGrupo = MUSCLE[o] && MUSCLE[ex] && MUSCLE[o] === MUSCLE[ex];
          const deRutina = paresFijos(d).some(([x,y]) => (x===ex&&y===o)||(x===o&&y===ex));
          if ((mismoGrupo && !deRutina) || sonAgonistas(ex, o)) out.push(d+": "+ex+" + "+o);
        }));
      });
      return out;
    }""")
    ok(not malos, "no ofrece agonistas en ningún día", str(malos[:3]))

    emom = await pg.evaluate("() => candidatosPara('miercoles','DOMINADAS').length")
    ok(emom == 0, "el EMOM del miércoles no se empareja con nada")
    ajeno = await pg.evaluate(
        "() => candidatosPara('miercoles','EXTENSIÓN OVERHEAD').indexOf('DOMINADAS')")
    ok(ajeno == -1, "ni aparece como candidato de otros")

    # el par de antebrazo es antagonista: tiene que poder rehacerse
    ante = await pg.evaluate("() => candidatosPara('viernes','CURL INVERTIDO')")
    ok("CURL MUÑECA" in ante, "el par de antebrazo sigue disponible", str(ante))
    # el pullover carga cabeza larga: no se ofrece con ningún tríceps
    pv = await pg.evaluate("() => candidatosPara('viernes','PULLOVER')")
    ok("EXTENSIÓN OVERHEAD" not in pv and "PUSHDOWN" not in pv,
       "el pullover no se ofrece con overhead ni pushdown", str(pv))
    pl = await pg.evaluate("() => candidatosPara('lunes','PULLOVER')")
    ok("PRESS INCLINADO" not in pl, "ni con el press inclinado", str(pl))
    # el viernes las dominadas no son EMOM
    dv = await pg.evaluate("() => candidatosPara('viernes','DOMINADAS')")
    ok(len(dv) > 0, "el viernes las dominadas sí pueden alternar", str(dv))
    ok(not errs, "sin errores", str(errs[:2]))
    await pg.close()


async def emparejar(ctx):
    grupo("EMPAREJAR A MANO")
    pg, errs = await nueva_pagina(ctx)
    await pg.evaluate("showScreen('entreno'); selectDay('martes')")
    await pg.wait_for_timeout(700)

    ok(await pg.evaluate("descansoDe('martes','SÓLEO')") == 120,
       "el sóleo suelto descansa 120 s")

    await pg.evaluate("abrirPairPanel('SÓLEO')")
    await pg.wait_for_timeout(600)
    ok(await pg.evaluate("() => document.getElementById('pair-sheet').classList.contains('open')"),
       "la hoja de emparejar sube")
    n = await pg.evaluate("() => document.querySelectorAll('.pair-opt').length")
    ok(n > 0, f"con {n} opciones")

    # marcar dos: tiene que salir un trío
    await pg.evaluate("toggleSel('HIP THRUST')")
    await pg.wait_for_timeout(400)
    # hip thrust es de 150 s, así que el hueco sale 60, no 45
    ok(await pg.evaluate("descansoDe('martes','SÓLEO')") == 60,
       "al marcar uno, el hueco se ajusta al más exigente de los dos (60 s)")
    await pg.evaluate("toggleSel('PRENSA HORIZONTAL')")
    await pg.wait_for_timeout(400)
    comp = await pg.evaluate("() => companerosDe('martes','SÓLEO')")
    ok(len(comp) == 2, "marcando dos sale un trío", str(comp))

    # desmarcar aísla solo a ese
    await pg.evaluate("toggleSel('PRENSA HORIZONTAL')")
    await pg.wait_for_timeout(400)
    ok(await pg.evaluate("() => companerosDe('martes','SÓLEO').join()") == "HIP THRUST",
       "desmarcar uno deja el resto unido")

    # lo escrito no se pierde al reordenar
    await pg.evaluate("cerrarPairPanel()")
    await pg.wait_for_timeout(600)
    await pg.evaluate("""() => { const c=document.getElementById(safeId('SÓLEO'));
        const i=c.querySelector("input[data-field='peso']"); i.value='77'; i.dispatchEvent(new Event('input')); }""")
    await pg.wait_for_timeout(300)
    await pg.evaluate("abrirPairPanel('SÓLEO'); toggleSel('CURL FEMORAL')")
    await pg.wait_for_timeout(500)
    await pg.evaluate("cerrarPairPanel()")
    await pg.wait_for_timeout(600)
    ok(str(await pg.evaluate("() => sState['SÓLEO'] && sState['SÓLEO'].peso")) == "77",
       "un peso escrito sobrevive a emparejar y reordenar")

    # Persiste por fecha, no por día. Esto NO se comprueba recargando: en
    # file:// el navegador de pruebas pierde cualquier clave de localStorage
    # al recargar una de cada cuatro veces (comprobado con una clave tonta
    # ajena a la app), y la prueba fallaba sola sin que la app tuviera nada.
    # Lo que sí es la app: que deje el emparejamiento escrito en su clave por
    # fecha, y que al arrancar en frío lo lea de ahí (abajo, arranque_en_frio).
    guardado = await pg.evaluate(
        "() => localStorage.getItem('gt_links_' + currentDate)")
    ok(guardado is not None and "HIP THRUST" in guardado,
       "el emparejamiento queda guardado en la clave de esa fecha", str(guardado))
    await pg.evaluate("selectDay('sabado')")
    await pg.wait_for_timeout(600)
    ok(await pg.evaluate("() => companerosDe('sabado','SÓLEO').length") == 0,
       "y no se arrastra a otro día")

    # no se puede colar un agonista aunque se intente a la fuerza
    await pg.evaluate("selectDay('sabado')")
    await pg.wait_for_timeout(600)
    await pg.evaluate("abrirPairPanel('SÓLEO'); toggleSel('GEMELO')")
    await pg.wait_for_timeout(400)
    ok(await pg.evaluate("() => companerosDe('sabado','SÓLEO').length") == 0,
       "no acepta emparejar con un agonista ni forzándolo")
    await pg.evaluate("cerrarPairPanel()")
    await pg.wait_for_timeout(400)

    # romper un bloque de la rutina y restablecerlo
    await pg.evaluate("selectDay('lunes')")
    await pg.wait_for_timeout(600)
    await pg.evaluate("abrirPairPanel('EXTENSIÓN POSTERIOR'); toggleSel('CURL POLEA')")
    await pg.wait_for_timeout(500)
    ok(await pg.evaluate("descansoDe('lunes','CURL POLEA')") == 120,
       "se puede romper un bloque de la rutina")
    ok(await pg.evaluate("() => !!document.querySelector('.pair-reset')"),
       "aparece el botón de volver a la rutina")
    await pg.evaluate("restablecerRutina()")
    await pg.wait_for_timeout(500)
    ok(await pg.evaluate("() => bloquesEfectivos('lunes').length") == 2,
       "y lo devuelve entero")
    await pg.evaluate("cerrarPairPanel()")
    ok(not errs, "sin errores", str(errs[:2]))
    await pg.close()


async def descansos(ctx):
    grupo("DESCANSOS")
    pg, errs = await nueva_pagina(ctx)
    await pg.evaluate("showScreen('entreno')")
    casos = [
        ("lunes", "REMO HAMMER", 180), ("lunes", "PEC DECK", 150),
        ("lunes", "ABS", 120), ("lunes", "PULLOVER", 45),
        ("viernes", "DOMINADAS", 75), ("martes", "HIP THRUST", 150),
        ("viernes", "REMO HAMMER", 180), ("jueves", "PRESS MILITAR", 75),
        ("viernes", "PULLOVER", 120), ("viernes", "PUSHDOWN", 120),
        ("miercoles", "PUSHDOWN", 120), ("viernes", "CURL MUÑECA", 45),
    ]
    for d, ex, seg in casos:
        v = await pg.evaluate(f"descansoDe('{d}','{ex}')")
        ok(v == seg, f"{ex} ({d}) descansa {seg} s", f"da {v}")
    # el EMOM no lleva dato de descanso
    await pg.evaluate("selectDay('miercoles')")
    await pg.wait_for_timeout(600)
    chip = await pg.evaluate("() => !!document.getElementById('rest-'+safeId('DOMINADAS'))")
    ok(not chip, "el EMOM del miércoles no enseña descanso")
    ok(not errs, "sin errores", str(errs[:2]))
    await pg.close()


async def dominadas_sueltas(ctx):
    grupo("DOMINADAS SUELTAS")
    pg, errs = await nueva_pagina(ctx)
    await pg.evaluate("showScreen('entreno')")
    await pg.wait_for_timeout(500)

    alto = lambda: pg.evaluate(
        "() => Math.round(document.querySelector('#dom-extra-card .sec-body')"
        ".firstElementChild.getBoundingClientRect().height)")
    ok(await alto() == 0, "arranca plegada")
    await pg.evaluate("toggleDomExtra()")
    await pg.wait_for_timeout(700)
    ok(await alto() > 60, "abre y deja ver el formulario entero")

    await pg.fill("#dom-extra-input", "8")
    await pg.click("#dom-extra-card .f-btn")
    await pg.wait_for_timeout(700)
    dentro = await pg.evaluate(
        "() => document.getElementById('dom-extra-week').textContent.replace(/\\s+/g,' ').trim()")
    cab = await pg.evaluate("() => document.getElementById('dom-extra-summary').textContent")
    ok("8" in dentro and dentro.lower().startswith("hoy"), f"el botón Añadir funciona ({dentro})")
    ok("semana" in cab, f"y la cabecera dice la semana ({cab})")
    ok(dentro.replace(" ", "") != cab.replace(" ", ""), "los dos números no dicen lo mismo")

    await pg.click("#dom-extra-card .sign-btn")
    await pg.wait_for_timeout(300)
    ok(await pg.input_value("#dom-extra-input") == "1", "el botón + suma")

    alturas = await pg.evaluate(
        """() => [...document.querySelectorAll('#dom-extra-card .f-row > *')]
           .filter(e=>!e.classList.contains('sr-only'))
           .map(e=>Math.round(e.getBoundingClientRect().height))""")
    ok(len(set(alturas)) == 1, f"campo y botones a la misma altura {alturas}")
    ok(not errs, "sin errores", str(errs[:2]))
    await pg.close()


async def unidades(ctx):
    grupo("UNIDAD POR EJERCICIO")
    pg, errs = await nueva_pagina(ctx)
    await pg.evaluate("showScreen('entreno'); selectDay('viernes')")
    await pg.wait_for_timeout(700)
    en_libras = ["PULLOVER", "PUSHDOWN", "EXTENSIÓN OVERHEAD", "EXTENSIÓN POSTERIOR",
                 "CURL POLEA", "EXTENSIÓN CUÁDRICEPS", "CURL FEMORAL"]
    reales = await pg.evaluate(
        """() => Object.keys(MUSCLE).filter(e => unidadDe(e) === "lb")""")
    ok(sorted(reales) == sorted(en_libras), "los siete de libras y solo esos", str(sorted(reales)))
    # cada tarjeta sale en su unidad sin tocar nada
    for ex, esp in [("PULLOVER", "lb"), ("REMO HAMMER", "kg"), ("ABS", "kg")]:
        v = await pg.evaluate(f"""() => {{ const c = document.getElementById(safeId('{ex}'));
            const b = c && c.querySelector('.unit-toggle'); return b ? b.textContent.trim() : null; }}""")
        ok(v == esp, f"{ex} abre en {esp}", f"pone {v}")
    # cambiar uno no arrastra a los demás
    await pg.evaluate("toggleWeightUnit('PULLOVER')")
    await pg.wait_for_timeout(500)
    ok(await pg.evaluate("unidadDe('PULLOVER')") == "kg", "cambiar uno lo cambia")
    ok(await pg.evaluate("unidadDe('PUSHDOWN')") == "lb", "y no toca a los demás")
    # el dato sigue guardándose en kg
    await pg.evaluate("toggleWeightUnit('PULLOVER')")
    await pg.wait_for_timeout(500)
    await pg.evaluate("""() => { const c = document.getElementById(safeId('PULLOVER'));
        const i = c.querySelector("input[data-field='peso']");
        i.value = '100'; i.dispatchEvent(new Event('input')); }""")
    await pg.wait_for_timeout(400)
    kg = await pg.evaluate("() => parseFloat(sState['PULLOVER'].peso)")
    ok(abs(kg - 45.36) < 0.1, f"100 lb se guardan como {kg:.2f} kg")
    ok(not errs, "sin errores", str(errs[:2]))
    await pg.close()


async def carbos_hasta_completar(ctx):
    """Con kcal objetivo puestas, los carbos no tienen rango: son exactamente
    lo que falta para llegar a las kcal después de la proteína y la grasa que
    se han comido ESE DÍA. Así que el objetivo cambia de un día a otro, y eso
    es justo lo que se comprueba."""
    grupo("CARBOS HASTA COMPLETAR")
    pg, errs = await nueva_pagina(ctx)

    HOY = "2027-01-01"
    await pg.evaluate("""(hoy) => {
        const f = getFisico();
        f.pesos = { [hoy]: 76.8 };
        f.macroObj = { p: {min:1.6, max:2.2}, g: {min:0.8, max:1.0} };
        f.macros = { [hoy]: { p: 140, g: 70, c: 500 } };
        delete f.kcalObj;
        saveFisico(f);
    }""", HOY)
    await pg.evaluate("showScreen('ajustes'); renderMacroObjSettings()")
    await pg.wait_for_timeout(300)

    # Sin kcal objetivo nada cambia: los carbos se teclean como siempre
    # Se mira si se VE, no solo el atributo: display:flex le gana a hidden y
    # los campos seguían pintados con la prueba en verde.
    visible = "() => getComputedStyle(document.getElementById('macroobj-c-inputs')).display !== 'none'"
    ok(await pg.evaluate(visible), "sin kcal objetivo los carbos se teclean")
    ok(await pg.evaluate("() => document.getElementById('macroobj-c-auto').hidden"),
       "sin kcal objetivo no sale la etiqueta")

    # Con kcal objetivo: fuera los campos, fuera el rango
    await pg.evaluate("updateKcalObjInput('3200')")
    await pg.wait_for_timeout(300)
    ok(await pg.evaluate("() => getKcalObj() === 3200"), "las kcal objetivo se guardan")
    ok(not await pg.evaluate(visible), "con kcal desaparecen los dos campos de carbos")
    tag = await pg.evaluate("""() => { const e = document.getElementById('macroobj-c-auto');
        return e.hidden ? null : e.textContent.trim(); }""")
    ok(tag == "hasta completar", "y sale la etiqueta 'hasta completar'", str(tag))
    color = await pg.evaluate("""() => getComputedStyle(document.getElementById('macroobj-c-auto')).color""")
    ok(color.startswith("rgb(255, 255, 255") or color.startswith("rgba(255, 255, 255"),
       "la etiqueta va en blanco, no en verde", color)

    # El objetivo del día: (3200 − 140·4 − 70·9) / 4 = 502,5
    r = await pg.evaluate("(h) => carbObjetivo(3200, getFisico().macros[h])", HOY)
    ok(abs(r["g"] - 502.5) < 0.01, f"objetivo del día {r['g']:.1f} g", "esperado 502,5")
    ok("min" not in r and "max" not in r, "y no hay rango, solo un número")

    # Comer más proteína ese día deja menos carbos
    await pg.evaluate("""(h) => { const f = getFisico(); f.macros[h].p = 170; saveFisico(f); }""", HOY)
    r2 = await pg.evaluate("(h) => carbObjetivo(3200, getFisico().macros[h])", HOY)
    ok(abs(r2["g"] - 472.5) < 0.01, f"con 30 g más de proteína bajan a {r2['g']:.1f} g", "esperado 472,5")
    ok(r2["g"] < r["g"], "el objetivo se mueve con lo que comes")
    await pg.evaluate("""(h) => { const f = getFisico(); f.macros[h].p = 140; saveFisico(f); }""", HOY)

    # La fila de la tarjeta lo dice con esas palabras
    fila = await pg.evaluate("""(h) => {
        const row = computeMacroRowsData('hoy', h).find(r => r.key === 'c');
        return { txt: macroRangeRowHtml(row, 'Carbohidratos'), obj: row.range && row.range.objetivo };
    }""", HOY)
    ok(abs(fila["obj"] - 502.5) < 0.01, "la tarjeta usa el objetivo del día")
    ok("hasta completar" in fila["txt"], "y lo llama 'hasta completar'")
    ok("–" not in fila["txt"].split("hasta completar")[1][:20], "sin pintar ningún rango")

    # Sin la proteína y la grasa del día no hay nada que completar
    await pg.evaluate("""(h) => { const f = getFisico(); delete f.macros[h].g; saveFisico(f); }""", HOY)
    sin = await pg.evaluate("(h) => computeMacroRowsData('hoy', h).find(r => r.key === 'c').range", HOY)
    ok(sin is None, "sin la grasa del día no hay objetivo de carbos")
    await pg.evaluate("""(h) => { const f = getFisico(); f.macros[h].g = 70; saveFisico(f); }""", HOY)

    # Kcal que no dan ni para la proteína y la grasa
    mal = await pg.evaluate("() => carbObjetivo(900, { p: 140, g: 70 })")
    ok("motivo" in mal, "con kcal que no llegan no se inventa un número", str(mal))

    # Quitar las kcal devuelve los carbos a mano
    await pg.evaluate("updateKcalObjInput('')")
    await pg.wait_for_timeout(250)
    ok(await pg.evaluate("() => getKcalObj() === null"), "vaciar el campo quita las kcal")
    ok(await pg.evaluate(visible), "y los carbos vuelven a teclearse")

    ok(not errs, "sin errores", str(errs[:2]))
    await pg.close()


async def arranque_en_frio(ctx):
    """Lo que de verdad importa de guardar por fecha: que al abrir la app de
    cero se lea de localStorage. Se siembran las claves ANTES de cargar la
    página, que es lo mismo que se encontraría la app tras cerrarla y
    volverla a abrir, y sin depender de recargar (en file:// el navegador de
    pruebas pierde claves al recargar y hacía fallar la prueba sola)."""
    grupo("ARRANQUE EN FRÍO")
    await ctx.add_init_script("""try{
        localStorage.setItem('gt_dommode_2027-01-15','test');
        localStorage.setItem('gt_links_2027-01-19', JSON.stringify(
            {day:'martes', manual:[['SÓLEO','HIP THRUST']], rotas:[]}));
    }catch(e){}""")
    pg, errs = await nueva_pagina(ctx)
    await pg.evaluate("""() => {
        showScreen('entreno'); selectDay('viernes');
        document.getElementById('session-date').value = '2027-01-15';
        onDateChange();
    }""")
    await pg.wait_for_timeout(500)
    ok(await pg.evaluate("() => getDomMode(currentDay, currentDate)") == "test",
       "el modo test guardado se lee al abrir la app")
    await pg.evaluate("""() => {
        selectDay('martes');
        document.getElementById('session-date').value = '2027-01-19';
        onDateChange();
    }""")
    await pg.wait_for_timeout(500)
    comp = await pg.evaluate("() => companerosDe('martes','SÓLEO')")
    ok("HIP THRUST" in comp, "y el emparejamiento guardado también", str(comp))
    ok(not errs, "sin errores", str(errs[:2]))
    await pg.close()


async def modo_dominadas(ctx):
    grupo("INTERRUPTOR TEST / SERIES")
    pg, errs = await nueva_pagina(ctx)
    ir = lambda f: pg.evaluate("""(f) => {
        showScreen('entreno'); selectDay('viernes');
        document.getElementById('session-date').value = f;
        onDateChange();
    }""", f)
    modo = lambda: pg.evaluate("() => getDomMode(currentDay, currentDate)")
    kind = lambda: pg.evaluate(
        "() => (document.getElementById(safeId('DOMINADAS'))||{dataset:{}}).dataset.kind || 'sin tarjeta'")
    chip = lambda: pg.evaluate(
        "() => { const b = document.querySelector('.dom-mode-chip'); return b ? b.textContent.trim() : null; }")

    # 2027-01-01 es viernes y primer viernes del mes; 2027-01-15 no lo es.
    await ir("2027-01-01"); await pg.wait_for_timeout(500)
    ok(await modo() == "test", "el primer viernes arranca en test")
    ok(await kind() == "test", "y pinta la tarjeta del test")
    ok(await chip() == "Series", "el chip ofrece pasar a series", str(await chip()))

    await pg.evaluate("toggleDomMode()"); await pg.wait_for_timeout(500)
    ok(await modo() == "normal", "el chip lo cambia a series lastradas")
    ok(await kind() == "normal", "y pinta la tarjeta con lastre")
    campos = await pg.evaluate(
        """() => document.querySelectorAll('#'+CSS.escape(safeId('DOMINADAS'))+' [data-field="lastre"]').length""")
    ok(campos > 0, f"con sus campos de lastre ({campos})")

    await ir("2027-01-15"); await pg.wait_for_timeout(500)
    ok(await modo() == "normal", "un viernes normal sigue en series")
    ok(await chip() == "Test", "y el chip ofrece pasar a test", str(await chip()))
    await pg.evaluate("toggleDomMode()"); await pg.wait_for_timeout(500)
    ok(await modo() == "test", "que se puede activar sin tocar la fecha")

    # El modo es de esa fecha: no se contagia al otro viernes.
    await ir("2027-01-22"); await pg.wait_for_timeout(500)
    ok(await modo() == "normal", "el cambio no se contagia a otro viernes")
    await ir("2027-01-15"); await pg.wait_for_timeout(500)
    ok(await modo() == "test", "y el que se cambió aguanta al volver")

    # Que quede escrito en su clave por fecha. La lectura en frío va aparte
    # (arranque_en_frio): recargar aquí no vale, porque en file:// el
    # navegador de pruebas pierde claves de localStorage al recargar.
    g = await pg.evaluate("() => localStorage.getItem('gt_dommode_2027-01-15')")
    ok(g == "test", "queda guardado en la clave de esa fecha", str(g))
    await pg.evaluate("toggleDomMode()"); await pg.wait_for_timeout(400)
    g = await pg.evaluate("() => localStorage.getItem('gt_dommode_2027-01-15')")
    ok(g is None, "y al volver al modo que tocaba se borra la clave", str(g))
    await pg.evaluate("toggleDomMode()"); await pg.wait_for_timeout(400)

    # El miércoles no lleva interruptor: ahí las dominadas son siempre EMOM.
    await pg.evaluate("selectDay('miercoles')"); await pg.wait_for_timeout(500)
    ok(await kind() == "emom", "el miércoles sigue siendo EMOM")
    ok(await chip() is None, "y no enseña el interruptor", str(await chip()))
    ok(not errs, "sin errores", str(errs[:2]))
    await pg.close()


async def lastre_dominadas(ctx):
    grupo("LASTRE DE DOMINADAS")
    pg, errs = await nueva_pagina(ctx)
    # El primer viernes de cada mes la tarjeta de DOMINADAS es el test de reps
    # máximas y no tiene lastre, así que la prueba se planta en un viernes que
    # no sea el primero. Sin esto fallaba sola según la semana en que se
    # ejecutara (el 1 de enero de 2027, por ejemplo, es primer viernes).
    await pg.evaluate("""() => {
        showScreen('entreno'); selectDay('viernes');
        document.getElementById('session-date').value = '2027-01-15';
        onDateChange();
    }""")
    await pg.wait_for_timeout(700)
    campos = lambda: pg.evaluate(
        """() => document.querySelectorAll('#'+CSS.escape(safeId('DOMINADAS'))+' [data-field="lastre"]').length""")
    ok(await campos() == 4, "arranca con un campo por serie")
    await pg.evaluate("toggleLastreModo('DOMINADAS')")
    await pg.wait_for_timeout(600)
    ok(await campos() == 1, "el toque largo deja un solo campo")
    await pg.evaluate("""() => { const i = document.querySelector('#'+CSS.escape(safeId('DOMINADAS'))+' [data-field="lastre"]');
        i.value = '15'; i.dispatchEvent(new Event('input')); }""")
    await pg.wait_for_timeout(400)
    la = await pg.evaluate("() => sState['DOMINADAS'].lastre")
    ok(la == ["15"] * 4, "lo escrito vale para las cuatro series", str(la))
    await pg.evaluate("toggleLastreModo('DOMINADAS')")
    await pg.wait_for_timeout(600)
    ok(await campos() == 4, "y vuelve a las cuatro casillas")
    vals = await pg.evaluate(
        """() => [...document.querySelectorAll('#'+CSS.escape(safeId('DOMINADAS'))+' [data-field="lastre"]')].map(i=>i.value)""")
    ok(vals == ["15"] * 4, "conservando el valor", str(vals))
    ok(not errs, "sin errores", str(errs[:2]))
    await pg.close()


async def bloqueo(ctx):
    grupo("BLOQUEO DE EJERCICIO")
    pg, errs = await nueva_pagina(ctx)
    await pg.evaluate("showScreen('entreno'); selectDay('lunes')")
    await pg.wait_for_timeout(700)
    await pg.evaluate("toggleLock('REMO HAMMER')")
    await pg.wait_for_timeout(500)
    ok(await pg.evaluate("() => document.querySelectorAll('#ex-index-track .ex-index-seg.locked').length") == 1,
       "cerrar un ejercicio pinta su segmento de rojo")
    ok(await pg.evaluate("""() => { const c=document.getElementById(safeId('REMO HAMMER'));
        return [...c.querySelectorAll('.ex-input')].every(i => i.disabled); }"""),
       "y bloquea sus campos")
    await pg.evaluate("toggleLock('REMO HAMMER')")
    await pg.wait_for_timeout(500)
    ok(await pg.evaluate("""() => { const c=document.getElementById(safeId('REMO HAMMER'));
        return [...c.querySelectorAll('.ex-input')].every(i => !i.disabled); }"""),
       "el punto vuelve a abrirlos")
    ok(not errs, "sin errores", str(errs[:2]))
    await pg.close()


async def interfaz(ctx):
    grupo("INTERFAZ")
    pg, errs = await nueva_pagina(ctx)

    # la leyenda del calendario tiene que decir lo mismo que las casillas
    await pg.evaluate("showScreen('progreso')")
    await pg.wait_for_timeout(800)
    leg = await pg.evaluate("""() => [...document.querySelectorAll('span')]
        .filter(s => /^(Entreno|Descanso)$/.test(s.textContent.trim()) && s.querySelector('span'))
        .map(s => ({ t: s.textContent.trim(), c: getComputedStyle(s.querySelector('span')).backgroundColor }))""")
    ok(any(x["t"] == "Entreno" and "69, 58" in x["c"] for x in leg), "Entreno en rojo en la leyenda", str(leg))
    ok(any(x["t"] == "Descanso" and "255, 255, 255" in x["c"] for x in leg), "Descanso en blanco", str(leg))

    # nada cortado en las tarjetas de ejercicio
    await pg.evaluate("showScreen('entreno'); selectDay('lunes')")
    await pg.wait_for_timeout(700)
    cortados = await pg.evaluate("""() => [...document.querySelectorAll('.ex-card *, .pair-sheet *')]
        .filter(e => e.children.length===0 && !e.classList.contains('sr-only')
                     && e.scrollWidth > e.clientWidth+1 && e.textContent.trim())
        .map(e => e.textContent.trim().slice(0,30))""")
    ok(not cortados, "ningún texto cortado en las tarjetas", str(cortados[:3]))

    # el signo + es un dibujo, no una letra: así no depende de la tipografía
    svg = await pg.evaluate("() => !!document.querySelector('#dom-extra-card .sign-btn svg')")
    ok(svg, "el signo + es un SVG y no un carácter")

    # la página no se desplaza en horizontal a lo ancho del móvil
    ancho = await pg.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth + 1")
    ok(ancho, "la página no se va de ancho")
    ok(not errs, "sin errores", str(errs[:2]))
    await pg.close()


async def nada_se_borra_solo(ctx_factory):
    """Los reinicios programados salieron del código el 30/12/2026: Jose deja
    la app a cero él mismo borrando y volviendo a añadir el icono. Así que lo
    que hay que comprobar es justo lo contrario que antes — que al arrancar,
    sea la fecha que sea, la app NO toca los datos — y que el borrado a mano
    sigue funcionando y guardando copia."""
    grupo("NADA SE BORRA SOLO")
    ctx = await ctx_factory()
    pg, errs = await nueva_pagina(ctx)

    sembrar = """() => {
      const d=[]; for(let i=1;i<=12;i++) d.push({date:'2026-12-'+String(i).padStart(2,'0'),
        day:'lunes', exercises:[{name:'REMO HAMMER',peso:60,reps:[10,10,9,8]}], ts:Date.now()});
      localStorage.setItem('gymtracker_v2', JSON.stringify(d));
      localStorage.setItem('gymtracker_fisico', JSON.stringify({'2026-12-15':{peso:74.2}}));
    }"""
    cuenta = """() => ({
      sesiones: JSON.parse(localStorage.gymtracker_v2||'[]').length,
      fisico: Object.keys(JSON.parse(localStorage.gymtracker_fisico||'{}')).length })"""
    await pg.evaluate(sembrar)

    # Arranque con la fecha falseada al 1 de enero de 2027, que es cuando
    # antes se disparaba el borrado.
    await ctx.add_init_script("""
      const R = Date; const T = new R('2027-01-01T09:00:00+01:00').getTime();
      class F extends R { constructor(...a){ a.length ? super(...a) : super(T); } static now(){ return T; } }
      Date = F;
    """)
    # Los datos se vuelven a sembrar tras recargar porque en file:// el
    # navegador de pruebas pierde claves de localStorage al recargar.
    await pg.reload()
    await pg.wait_for_function("() => window.appListo === true", timeout=15000)
    await pg.evaluate(sembrar)
    await pg.wait_for_timeout(2500)
    tras = await pg.evaluate(cuenta)
    ok(tras["sesiones"] == 12 and tras["fisico"] == 1,
       "el 1 de enero de 2027 arranca sin borrar nada", str(tras))
    ok(await pg.evaluate("() => typeof runProgrammedResets === 'undefined'"),
       "y no queda ningún reinicio programado en el código")

    # El borrado a mano sí funciona, y guarda copia antes.
    await pg.evaluate("() => wipeLocalData()")
    tras = await pg.evaluate(cuenta)
    ok(tras["sesiones"] == 0 and tras["fisico"] == 0, "el borrado a mano sí vacía", str(tras))

    await pg.evaluate(sembrar)
    guardada = await pg.evaluate("() => writeBackupSnapshotStrict('prueba')")
    ok(guardada is True, "y la copia a IndexedDB se guarda bien", str(guardada))
    copia = await pg.evaluate("""async () => {
      try { const db = await openBackupDB();
        return await new Promise(res => {
          const q = db.transaction(IDB_STORE,'readonly').objectStore(IDB_STORE).getAll();
          q.onsuccess = () => res(q.result.map(r => r.data && r.data.gymtracker_v2
            ? JSON.parse(r.data.gymtracker_v2).length : 0));
          q.onerror = () => res('error'); });
      } catch(e) { return 'sin db'; } }""")
    ok(isinstance(copia, list) and 12 in copia,
       "con los entrenos dentro", str(copia))

    # wipeLocalData deja currentDay a null a propósito (quien la llama
    # recarga); al elegir día otra vez la app tiene que seguir entera.
    await pg.evaluate("showScreen('entreno'); selectDay('lunes')")
    await pg.wait_for_timeout(600)
    ok(await pg.evaluate("() => exsDelDia().length") > 0, "la app queda usable y con la rutina")
    ok(not errs, "sin errores", str(errs[:2]))
    await pg.close()
    await ctx.close()


async def salud(ctx):
    grupo("MEMORIA Y RENDIMIENTO")
    pg, errs = await nueva_pagina(ctx)
    cdp = await pg.context.new_cdp_session(pg)
    await cdp.send("Performance.enable")
    await cdp.send("HeapProfiler.enable")

    async def una_lectura():
        # Hay que forzar el recolector: sin esto se cuentan los nodos viejos
        # que aún no se han recogido y parece una fuga donde no la hay.
        await cdp.send("HeapProfiler.collectGarbage")
        await pg.wait_for_timeout(300)
        r = await cdp.send("Performance.getMetrics")
        d = {x["name"]: x["value"] for x in r["metrics"]}
        return int(d.get("JSEventListeners", 0)), int(d.get("Nodes", 0))

    async def medir():
        # Una sola lectura no vale: forzar el recolector no garantiza que
        # recoja todo, así que el número salta entre rondas (se han visto
        # 277 → 437 → 277 sin ninguna fuga, y hacía fallar la prueba sola).
        # La basura sin recoger solo puede SUMAR, nunca restar, así que el
        # mínimo de varias lecturas es lo que de verdad queda retenido: si hay
        # fuga, ese suelo sube.
        lecturas = [await una_lectura() for _ in range(3)]
        return min(l[0] for l in lecturas), min(n[1] for n in lecturas)

    async def usar():
        for _ in range(10):
            for d in ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado"]:
                await pg.evaluate(f"selectDay('{d}')")
            await pg.evaluate("showScreen('progreso'); showScreen('fisico'); showScreen('entreno')")

    await pg.evaluate("showScreen('entreno')")
    await pg.wait_for_timeout(600)
    # Las dos primeras rondas suben: cada pantalla monta lo suyo la primera
    # vez que se abre. Lo que dice si hay fuga es que de la 2.ª a la 3.ª ya
    # no crezca.
    await usar(); await medir()
    await usar(); l2, n2 = await medir()
    await usar(); l3, n3 = await medir()

    ok(l3 <= l2 * 1.2 + 20, f"los listeners se estabilizan ({l2} → {l3})")
    ok(n3 <= n2 * 1.2 + 200, f"los nodos del DOM se estabilizan ({n2} → {n3})")
    # Y el DOM vivo, que es el que de verdad importa y no depende del
    # recolector: tiene que quedarse clavado.
    vivos = await pg.evaluate("document.querySelectorAll('*').length")
    await usar()
    vivos2 = await pg.evaluate("document.querySelectorAll('*').length")
    ok(vivos2 <= vivos + 5, f"los elementos vivos no crecen ({vivos} → {vivos2})")

    ms = await pg.evaluate(
        "() => { const t=performance.now(); for(let i=0;i<20;i++) renderExercises(); return (performance.now()-t)/20; }")
    ok(ms < 60, f"repintar la pantalla de entreno tarda {ms:.1f} ms")
    ok(not errs, "sin errores tras el uso intensivo", str(errs[:2]))
    await pg.close()


# ───────────────────────────────────────────────────────────────────
async def main():
    async with async_playwright() as p:
        navegador = await p.chromium.launch()

        async def ctx_nuevo():
            return await navegador.new_context(
                viewport={"width": 390, "height": 844},
                locale="es-ES", timezone_id="Europe/Madrid")

        for prueba in (arranque, rutina, bloques, emparejar, descansos,
                       dominadas_sueltas, unidades, lastre_dominadas, modo_dominadas,
                       carbos_hasta_completar, arranque_en_frio,
                       bloqueo, interfaz, salud):
            ctx = await ctx_nuevo()
            try:
                await prueba(ctx)
            except Exception as e:
                fallos.append(f"{prueba.__name__}: se rompió la prueba · {e}")
                print(f"  FALLA la prueba se rompió → {e}")
            await ctx.close()

        try:
            await nada_se_borra_solo(ctx_nuevo)
        except Exception as e:
            fallos.append(f"nada_se_borra_solo: se rompió la prueba · {e}")
            print(f"  FALLA la prueba se rompió → {e}")

        await navegador.close()

    print("\n" + "─" * 58)
    if fallos:
        print(f"{len(fallos)} FALLO(S) · {pasadas} comprobaciones pasadas\n")
        for f in fallos:
            print("  ·", f)
        print("\nNo subir hasta arreglarlo.")
        sys.exit(1)
    print(f"Todo correcto · {pasadas} comprobaciones pasadas")


if __name__ == "__main__":
    asyncio.run(main())
