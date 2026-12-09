#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Carga datos FICTICIOS del demo TACA en Odoo (XML-RPC). Solo Python estandar.

Uso:
  python3 seed_taca_odoo.py --dry-run                 # genera y resume, no toca Odoo
  python3 seed_taca_odoo.py --selftest                # corre el cargador contra un Odoo simulado
  ODOO_URL=https://host ODOO_DB=taca_demo ODOO_USER=usuario ODOO_KEY=clave \
      python3 seed_taca_odoo.py                       # carga real (repetible: no duplica)
Opciones: --solo catalogo,contactos,...  --hoy AAAA-MM-DD  --json ruta.json

La clave se lee SOLO de la variable de entorno ODOO_KEY y nunca se imprime.
Todo es ficticio. Cualquier coincidencia con empresas o personas reales es casual.
"""
import argparse
import json
import math
import os
import random
import re
import sys
import unicodedata
import xmlrpc.client
from datetime import date, datetime, timedelta

MARCA = "TACA-DEMO"
FASES = ["catalogo", "contactos", "equipos", "empleados", "inventario",
         "compras", "ventas", "proyecto", "facturas", "mantenimiento", "lead"]


def fd(d):
    return d.strftime("%Y-%m-%d")


def fdt(d, h=9):
    return datetime(d.year, d.month, d.day, h, 0, 0).strftime("%Y-%m-%d %H:%M:%S")


def slug(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", ".", s).strip(".")


# ----------------------------------------------------------------------------
# 1. GENERACION DEL CONJUNTO DE DATOS (puro Python, determinista)
# ----------------------------------------------------------------------------
SECC = [  # codigo, nombre, precio base (60 HP), horas base
    ("MA-CB-01", "1 Limpieza del lado de fuego", 620, 10),
    ("MA-CB-02", "2 Inspección del lado de agua (incluye cambio de empacaduras)", 480, 8),
    ("MA-CB-03", "3 Válvulas y controles de seguridad (incluye calibración en banco)", 560, 10),
    ("MA-CB-04", "4 Sistema de combustión y quemador", 540, 8),
    ("MA-CB-05", "5 Instrumentación", 360, 6),
    ("MA-CB-06", "6 Inspección de componentes eléctricos", 300, 4),
    ("MA-CB-07", "7 Operación, pruebas finales y análisis de combustión", 420, 8),
    ("MA-CB-08", "8 Prueba de válvulas de seguridad e hidrostática", 380, 6),
    ("MA-CB-09", "9 Arranque y puesta en marcha", 240, 3),
    ("MA-CB-10", "10 Informe técnico", 150, 3),
]
OTROS = [  # codigo, nombre, tipo, precio, costo
    ("INSP-CAL", "Inspección de caldera (visual y pruebas básicas)", "servicio", 650, 400),
    ("COR-HORA-MEC", "Hora técnico mecánico", "servicio", 38, 18),
    ("COR-HORA-INS", "Hora técnico instrumentista", "servicio", 45, 22),
    ("COR-HORA-SOL", "Hora soldador", "servicio", 42, 20),
    ("PAR-PROG", "Parada programada (coordinación y supervisión)", "servicio", 1800, 1100),
    ("PREV-EQ", "Mantenimiento preventivo de equipo industrial", "servicio", 900, 540),
    ("SUM-MAT", "Suministro de materiales (según lista)", "servicio", 280, 200),
    ("EXT-ESP", "Prueba de espesores (extra)", "servicio", 350, 200),
    ("EXT-REF", "Reparación de refractario (extra)", "servicio", 900, 550),
    ("EXT-HORA", "Hora adicional de técnico (extra)", "servicio", 38, 18),
    ("MAT-EMP", "Kit de empacaduras de registros", "bien", 95, 60),
    ("MAT-FGAS", "Filtro de gas", "bien", 40, 25),
    ("MAT-LWC", "Kit de repuestos del control de nivel", "bien", 180, 120),
    ("MAT-FOTO", "Fotocelda", "bien", 150, 100),
    ("MAT-IGN", "Transformador de ignición", "bien", 210, 140),
    ("MAT-REF", "Ladrillo refractario", "bien", 12, 7),
    ("MAT-MAN", "Manómetro", "bien", 65, 40),
]
STOCK = {  # codigo: (existencia, minimo)  -> faltantes a proposito en EMP y LWC
    "MAT-EMP": (2, 6), "MAT-FGAS": (9, 4), "MAT-LWC": (1, 2), "MAT-FOTO": (3, 2),
    "MAT-IGN": (2, 1), "MAT-REF": (180, 100), "MAT-MAN": (7, 4),
}
CLIENTES = [
    ("C01", "Planta Farma Norte", "farmacéutico", "Valencia", 4),
    ("C02", "Laboratorios Meridian", "farmacéutico", "Maracay", 3),
    ("C03", "Alimentos Cumbre", "alimentos", "Barquisimeto", 3),
    ("C04", "Lácteos La Pradera", "lácteos", "Mérida", 3),
    ("C05", "Bebidas del Valle", "bebidas", "Valencia", 4),
    ("C06", "Agroindustrial Los Llanos", "agroindustria", "Guanare", 4),
    ("C07", "Molinos Santa Rita", "cereales", "Turmero", 3),
    ("C08", "Aceites del Sur", "aceites y grasas", "Maracaibo", 4),
    ("C09", "Cárnicos Delta", "cárnicos", "Maracay", 3),
    ("C10", "Textiles Horizonte", "textil", "Valencia", 3),
    ("C11", "Química Orinoco", "química", "Puerto Ordaz", 4),
    ("C12", "Conservas Caribe", "conservas", "Puerto Cabello", 2),
]
NOMBRES = ["Marta", "Héctor", "Gloria", "Andrés", "Beatriz", "Ramón", "Silvia", "Tomás",
           "Elena", "Gustavo", "Norma", "Iván", "Patricia", "Óscar", "Lorena", "Víctor"]
APELLIDOS = ["Quintero", "Salazar", "Mendoza", "Ferrer", "Castillo", "Lugo", "Arias",
             "Bravo", "Peña", "Colmenares", "Ibarra", "Zambrano", "Pacheco", "Rangel"]
CARGOS = ["Jefe de Mantenimiento", "Compras", "Gerente de Planta", "Ingeniero de Procesos",
          "Coordinador de Servicios Industriales"]
EMPLEADOS = [  # nombre, cargo, etiquetas
    ("Luis Paredes", "Jefe de Estimación y Cotización", ["Oficina"]),
    ("Daniel Mora", "Coordinador de Preparación", ["Oficina"]),
    ("Karina Salas", "Supervisora técnica", ["Supervisión", "Calderas"]),
    ("Sandra Vera", "Cobranzas", ["Oficina"]),
    ("Mariela Díaz", "Recepción de pedidos", ["Oficina"]),
    ("Ricardo Alvarado", "Gerente General", ["Oficina"]),
    ("Pedro Linares", "Técnico mecánico", ["Mecánico", "Calderas"]),
    ("Andrés Cabrera", "Técnico mecánico", ["Mecánico"]),
    ("Jesús Medina", "Técnico mecánico", ["Mecánico", "Calderas"]),
    ("Yolanda Sosa", "Técnico mecánico", ["Mecánico"]),
    ("Rafael Ortiz", "Técnico instrumentista", ["Instrumentista", "Calderas"]),
    ("Luisa Márquez", "Técnico instrumentista", ["Instrumentista"]),
    ("Carlos Pineda", "Soldador", ["Soldador"]),
    ("Eduardo Rivas", "Electricista", ["Eléctrico"]),
]
MEC = ["Pedro Linares", "Andrés Cabrera", "Jesús Medina", "Yolanda Sosa"]
INS = ["Rafael Ortiz", "Luisa Márquez"]
SOL = "Carlos Pineda"
PROVEEDORES = ["Repuestos Industriales Centro", "Empaques y Juntas del Caribe",
               "Instrumentación Técnica Aragua", "Suministros Térmicos Valencia",
               "Distribuidora de Válvulas Occidente"]
ACLARA = [
    "¿La cotización incluye la calibración en banco de las válvulas de seguridad?",
    "¿Incluye el análisis de combustión y el informe con los valores?",
    "¿Las empacaduras están incluidas o se cobran según inspección?",
    "¿Quién define los criterios de aceptación de las pruebas?",
    "¿Cuánto tiempo estará la caldera fuera de servicio?",
    "¿Se incluye la prueba hidrostática?",
    "¿La prueba de espesores está incluida o es un extra?",
    "¿Necesitan algún permiso o documento nuestro para ingresar a planta?",
]
MOTIVOS = ["Precio: el cliente adjudicó a un competidor",
           "El cliente pospuso el trabajo",
           "Contrató a otro proveedor con menor alcance",
           "Sin presupuesto este año"]
SOLICITUD_FARMA = (
    "Asunto: Cotización mantenimiento anual caldera\n\nBuenos días,\n\n"
    "Necesitamos que nos coticen el mantenimiento anual de nuestra caldera\n"
    "Cleaver-Brooks de 60 HP. Queremos limpieza, revisión de las válvulas y\n"
    "que nos entreguen un informe. Nos gustaría hacerlo en la primera\n"
    "quincena del próximo mes. ¿Cuánto tardan en enviarnos el precio?\n\n"
    "Saludos,\nMarcela Rojas\nCompras, Planta Farma Norte")
A_COT = "Luis Paredes · Cotizaciones"
A_COB = "Sandra Vera · Cobranzas"
A_SUP = "Karina Salas · Supervisión"


def build_dataset(hoy, seed=42):
    R = random.Random(seed)

    def D(n):
        return hoy - timedelta(days=n)

    ds = {"hoy": fd(hoy)}
    # catálogo
    cat = []
    for c, n, b, h in SECC:
        cat.append({"codigo": c, "nombre": "Mantenimiento anual · " + n, "tipo": "servicio",
                    "precio": b, "costo": round(b * 0.6)})
    for c, n, t, p, k in OTROS:
        cat.append({"codigo": c, "nombre": n, "tipo": t, "precio": p, "costo": k})
    ds["catalogo"] = cat
    ds["stock"] = STOCK
    ds["empleados"] = [{"nombre": n, "cargo": c, "etiquetas": t,
                        "email": slug(n) + "@taca-demo.example.com"} for n, c, t in EMPLEADOS]
    ds["proveedores"] = [{"id": "P%02d" % (i + 1), "nombre": n} for i, n in enumerate(PROVEEDORES)]

    # clientes y contactos
    clientes, nombre_cli = [], {}
    for cid, nom, sector, ciudad, _ in CLIENTES:
        dom = slug(nom) + ".example.com"
        cont = []
        if cid == "C01":
            cont = [("Marcela Rojas", "Compras"), ("Héctor Quintero", "Jefe de Mantenimiento")]
        else:
            for _k in range(2):
                cont.append(("%s %s" % (R.choice(NOMBRES), R.choice(APELLIDOS)), R.choice(CARGOS)))
        clientes.append({
            "id": cid, "nombre": nom, "sector": sector, "ciudad": ciudad,
            "email": "contacto@" + dom, "telefono": "+58 241 555-%04d" % R.randint(100, 9999),
            "contactos": [{"nombre": n, "cargo": c, "email": slug(n) + "@" + dom} for n, c in cont]})
        nombre_cli[cid] = nom
    ds["clientes"] = clientes
    cli = {c["id"]: c for c in clientes}

    # equipos
    equipos = []
    for cid, nom, sector, ciudad, n in CLIENTES:
        for i in range(n):
            if cid == "C01" and i == 0:
                tipo, hp = "caldera", 60
            elif cid == "C01" and i == 1:
                tipo, hp = "caldera", 100
            elif cid == "C05" and i == 0:
                tipo, hp = "caldera", 150
            elif cid in ("C03", "C09") and i == 0:
                tipo, hp = "caldera", 100
            elif R.random() < 0.62:
                tipo, hp = "caldera", R.choice([30, 60, 100, 150, 200, 250])
            else:
                tipo, hp = R.choice(["compresor de tornillo", "generador de vapor",
                                     "intercambiador de calor", "secador industrial"]), 0
            if tipo == "caldera":
                nombre = "Caldera Cleaver-Brooks %d HP" % hp
                serie = "CB%d-%s-%02d" % (hp, cid, i + 1)
                modelo, categoria = "Cleaver-Brooks CB", "Calderas"
            else:
                nombre = tipo.capitalize()
                serie = "EQ-%s-%02d" % (cid, i + 1)
                modelo, categoria = tipo, "Otros equipos industriales"
            equipos.append({
                "id": "E%02d" % (len(equipos) + 1), "cliente": cid, "tipo": tipo, "hp": hp,
                "nombre": nombre, "serie": serie, "modelo": modelo, "categoria": categoria,
                "instalacion": fd(D(R.randint(3, 15) * 365 + R.randint(0, 300))),
                "dias_ult": R.randint(40, 360)})
    eq_star = next(e for e in equipos if e["cliente"] == "C01" and e["hp"] == 60)
    eq_star["serie"] = "CB60-FARMA-001"
    eq_star["dias_ult"] = 330           # vence en ~35 dias
    eq_disp = next(e for e in equipos if e["cliente"] == "C09" and e["hp"] == 100)
    eq_disp["dias_ult"] = 70            # caso de disputa por extras
    ds["equipos"] = equipos
    eqd = {e["id"]: e for e in equipos}

    # eventos de servicio
    eventos = []

    def ev(e, f, tipo, **k):
        d = {"equipo": e["id"], "cliente": e["cliente"], "fecha": f, "tipo": tipo}
        d.update(k)
        eventos.append(d)

    for e in equipos:
        u = D(e["dias_ult"])
        fechas = [u]
        for k in (1, 2):
            f = u - timedelta(days=365 * k + R.randint(-12, 12))
            if f >= D(735):
                fechas.append(f)
        tipo = "anual" if e["tipo"] == "caldera" else "prev"
        for idx, f in enumerate(fechas):
            if e is eq_star or e is eq_disp or idx == 0 and R.random() < 0.8 or R.random() < 0.7:
                extra = {}
                if e is eq_star and idx == 0:
                    extra = {"estrella": True}
                if e is eq_disp and idx == 0:
                    extra = {"disputa": True}
                ev(e, f, tipo, **extra)
    calderas = [e for e in equipos if e["tipo"] == "caldera"]
    for _ in range(12):
        e = R.choice(equipos)
        ev(e, D(R.randint(25, 690)), "corr")
    for _ in range(4):
        ev(R.choice(calderas), D(R.randint(30, 650)), "insp")
    for e in R.sample([c for c in calderas if c["hp"] >= 100], 3):
        ev(e, D(R.randint(60, 600)), "parada")
    c5 = [e for e in equipos if e["cliente"] == "C05"]
    ev(c5[0], D(88), "corr", impago=True)
    ev(c5[1], D(58), "corr", impago=True)

    # cotizaciones ganadas (una por evento)
    SEC_H = {c: h for c, _, _, h in SECC}
    quotes = []

    def lineas_servicio(e, tipo, R):
        L, est = [], 0.0
        factor = 0.8 + 0.2 * (e["hp"] or 60) / 60.0
        horas_f = 0.7 + 0.3 * (e["hp"] or 60) / 60.0
        if tipo == "anual":
            for c, n, b, h in SECC:
                L.append({"codigo": c, "nombre": "Mantenimiento anual · " + n, "cantidad": 1,
                          "precio": round(b * factor)})
                est += h * horas_f
            L.append({"codigo": "SUM-MAT", "nombre": "Suministro de materiales (kit de empacaduras y filtros)",
                      "cantidad": 1 if e["hp"] <= 100 else 2, "precio": 280})
        elif tipo == "prev":
            L.append({"codigo": "PREV-EQ", "nombre": "Mantenimiento preventivo · " + e["nombre"],
                      "cantidad": 1, "precio": 900})
            est = 24 + R.randint(-4, 6)
        elif tipo == "insp":
            L.append({"codigo": "INSP-CAL", "nombre": "Inspección de " + e["nombre"], "cantidad": 1,
                      "precio": 650})
            est = 12
        elif tipo == "corr":
            m, i = R.randint(8, 24), R.randint(0, 8)
            L.append({"codigo": "COR-HORA-MEC", "nombre": "Hora técnico mecánico", "cantidad": m, "precio": 38})
            if i:
                L.append({"codigo": "COR-HORA-INS", "nombre": "Hora técnico instrumentista", "cantidad": i, "precio": 45})
            L.append({"codigo": "SUM-MAT", "nombre": "Suministro de materiales (según lista)", "cantidad": 1, "precio": 280})
            est = m + i
        else:  # parada
            m, i, s = R.randint(60, 100), 24, 16
            L.append({"codigo": "PAR-PROG", "nombre": "Parada programada (coordinación y supervisión)", "cantidad": 1, "precio": 1800})
            L.append({"codigo": "COR-HORA-MEC", "nombre": "Hora técnico mecánico", "cantidad": m, "precio": 38})
            L.append({"codigo": "COR-HORA-INS", "nombre": "Hora técnico instrumentista", "cantidad": i, "precio": 45})
            L.append({"codigo": "COR-HORA-SOL", "nombre": "Hora soldador", "cantidad": s, "precio": 42})
            est = m + i + s + 16
        return L, round(est)

    def pedido_original(e, tipo, R, estrella=False):
        if estrella:
            return "Necesitamos contratar el mantenimiento anual de la caldera."
        if tipo == "anual":
            return R.choice([
                "Buenos días, necesitamos el mantenimiento anual de la caldera. ¿Pueden cotizarnos?",
                "Hola, se nos vence el mantenimiento de la caldera, ¿cuánto sería?",
                "Favor cotizar mantenimiento preventivo anual de caldera %d HP." % e["hp"]])
        if tipo == "prev":
            return "Necesitamos mantenimiento del equipo (%s). ¿Me cotizan?" % e["nombre"].lower()
        if tipo == "corr":
            return "Urgente: el equipo (%s) está fallando, ¿pueden venir esta semana?" % e["nombre"].lower()
        if tipo == "insp":
            return "Solicitamos inspección de la caldera para renovación de permisos internos."
        return "Vamos a parar planta; necesitamos cotización de mantenimiento mayor de la caldera."

    def asignar(tipo, real, estrella=False):
        if estrella:
            team = ["Pedro Linares", "Rafael Ortiz"]
        else:
            team = [R.choice(MEC)]
            if tipo in ("anual", "insp", "prev", "parada") or R.random() < 0.4:
                team.append(R.choice(INS))
            if tipo in ("parada", "corr") and R.random() < 0.4:
                team.append(SOL)
            if tipo == "parada":
                team.append(R.choice([m for m in MEC if m not in team]))
        sh = [R.uniform(0.7, 1.3) for _ in team]
        tot = sum(sh)
        return [(t, max(1.0, round(real * s / tot * 2) / 2)) for t, s in zip(team, sh)]

    def cuerpo_quote(e, tipo, flags, R):
        L, est = lineas_servicio(e, tipo, R)
        return L, est

    for x in eventos:
        e = eqd[x["equipo"]]
        exec_d = x["fecha"]
        if exec_d > D(5):
            exec_d = D(5)
        cot = exec_d - timedelta(days=28 if x.get("estrella") else R.randint(14, 40))
        aprob = cot + timedelta(days=9 if x.get("estrella") else R.randint(3, min(14, (exec_d - cot).days - 3)))
        L, est = cuerpo_quote(e, x["tipo"], x, R)
        factor_real = (R.uniform(1.30, 1.45) if x["tipo"] == "parada" else
                       1.12 if x.get("estrella") else R.uniform(0.90, 1.12))
        team = asignar(x["tipo"], est * factor_real, x.get("estrella", False))
        real = sum(h for _, h in team)
        days = max(1, math.ceil(real / (8.0 * len(team))))
        ts = []
        for t, h in team:
            resto = h
            for d in range(days):
                parte = round(h / days * 2) / 2 if d < days - 1 else resto
                resto -= parte
                if parte > 0:
                    ts.append({"empleado": t, "fecha": fd(exec_d - timedelta(days=days - 1 - d)), "horas": parte})
        q = {"cliente": x["cliente"], "equipo": e["id"], "tipo": x["tipo"], "estado": "ganada",
             "fecha_cot": cot, "fecha_aprob": aprob, "fecha_exec": exec_d,
             "lineas": L, "horas_est": est, "horas_real": sum(t["horas"] for t in ts),
             "timesheets": ts, "extras": [], "disputa": bool(x.get("disputa")),
             "estrella": bool(x.get("estrella")), "impago": bool(x.get("impago")),
             "pedido": pedido_original(e, x["tipo"], R, bool(x.get("estrella"))), "nota": ""}
        quotes.append(q)

    # cotizaciones perdidas, abiertas y vencidas
    def quote_sin_ejecucion(cid, estado, cot, tipo="anual", motivo=None, nota=""):
        cands = [e for e in equipos if e["cliente"] == cid and (e["tipo"] == "caldera" or tipo != "anual")]
        e = cands[0] if cands else next(z for z in equipos if z["cliente"] == cid)
        L, est = lineas_servicio(e, tipo if e["tipo"] == "caldera" or tipo != "anual" else "prev", R)
        quotes.append({"cliente": cid, "equipo": e["id"], "tipo": tipo, "estado": estado,
                       "fecha_cot": cot, "lineas": L, "horas_est": est, "motivo": motivo,
                       "pedido": pedido_original(e, tipo, R), "nota": nota, "extras": [], "timesheets": []})

    quote_sin_ejecucion("C03", "perdida", D(205), motivo="Precio: el cliente adjudicó a un competidor",
                        nota="Competidor ofreció 18% menos, sin calibración de válvulas, sin análisis de combustión y sin informe final.")
    for _ in range(22):
        cid = R.choice([c[0] for c in CLIENTES])
        quote_sin_ejecucion(cid, "perdida", D(R.randint(30, 700)), tipo=R.choice(["anual", "anual", "prev", "corr"]),
                            motivo=R.choice(MOTIVOS))
    for cid, dias in (("C02", 2), ("C07", 8), ("C12", 14)):
        quote_sin_ejecucion(cid, "enviada", D(dias), tipo="anual" if cid != "C12" else "prev")
    for cid, dias in (("C04", 80), ("C10", 120)):
        quote_sin_ejecucion(cid, "vencida", D(dias), tipo="prev")

    # ids, vigencias, seguimientos, facturas
    quotes.sort(key=lambda z: z["fecha_cot"])
    n_os = 0
    won = sorted([z for z in quotes if z["estado"] == "ganada"], key=lambda z: z["fecha_exec"])
    for z in won:
        n_os += 1
        z["os"] = "OS-%03d" % n_os
    for i, z in enumerate(quotes):
        z["id"] = "Q%03d" % (i + 1)
        z["vence"] = z["fecha_cot"] + timedelta(days=15)
        e = eqd[z["equipo"]]
        c = cli[z["cliente"]]
        contacto = c["contactos"][0]
        z["contacto"] = contacto["nombre"]
        msgs = [(z["fecha_cot"], A_COT, "Cotización enviada a %s (%s)." % (contacto["nombre"], contacto["email"]))]
        n_acl = R.choice([0, 1, 1, 2, 2, 3, 4]) if z["tipo"] in ("anual", "insp") else R.choice([0, 0, 1])
        qs = R.sample(ACLARA, min(n_acl, len(ACLARA)))
        z["aclaraciones"] = len(qs)
        if z["estado"] == "ganada":
            for k, q in enumerate(qs):
                f = z["fecha_cot"] + timedelta(days=2 + 2 * k)
                if f < z["fecha_aprob"]:
                    msgs.append((f, A_COT, "Seguimiento: el cliente pregunta «%s» Se responde por correo." % q))
            msgs.append((z["fecha_aprob"], A_COT, "El cliente aprueba la cotización. Orden de compra recibida."))
        elif z["estado"] == "perdida":
            for k, txt in ((4, "Seguimiento por llamada: sin respuesta todavía."),
                           (10, "El cliente indica que está comparando ofertas."),
                           (18, "Último seguimiento por correo.")):
                msgs.append((z["fecha_cot"] + timedelta(days=k), A_COT, txt))
            msgs.append((z["fecha_cot"] + timedelta(days=25), A_COT,
                         "Cotización perdida. Motivo: %s. %s" % (z["motivo"], z["nota"])))
        elif z["estado"] == "enviada":
            if (hoy - z["fecha_cot"]).days >= 7:
                msgs.append((z["fecha_cot"] + timedelta(days=5), A_COT, "Seguimiento por llamada: el cliente la está revisando."))
        else:
            msgs.append((z["fecha_cot"] + timedelta(days=7), A_COT, "Seguimiento por correo: sin respuesta."))
            msgs.append((z["fecha_cot"] + timedelta(days=14), A_COT, "Segundo seguimiento por llamada: sin respuesta."))
        z["mensajes"] = [(f, a, t) for f, a, t in msgs if f <= hoy]
        z["total"] = sum(l["cantidad"] * l["precio"] for l in z["lineas"])

    for z in won:
        e = eqd[z["equipo"]]
        if z["disputa"]:
            z["extras"] = [{"codigo": "EXT-ESP", "nombre": "Prueba de espesores (extra)", "cantidad": 1, "precio": 350},
                           {"codigo": "EXT-HORA", "nombre": "Horas adicionales de técnico (extra)", "cantidad": 6, "precio": 38}]
        z["total_con_extras"] = z["total"] + sum(x["cantidad"] * x["precio"] for x in z["extras"])
        ff = min(z["fecha_exec"] + timedelta(days=R.randint(2, 9)), hoy - timedelta(days=1))
        fact = {"fecha": ff, "vence": ff + timedelta(days=30), "pago": None, "mensajes": []}
        fact["mensajes"].append((ff, A_COB, "Factura enviada al cliente por correo."))
        if z["impago"]:
            for k, txt in ((33, "Recordatorio de pago enviado por correo."),
                           (40, "Llamada a Cuentas por Pagar: prometen pago la próxima semana."),
                           (50, "Segundo recordatorio. Sin confirmación de pago.")):
                f = ff + timedelta(days=k)
                if f <= hoy:
                    fact["mensajes"].append((f, A_COB, txt))
        elif z["disputa"]:
            fp = ff + timedelta(days=35)
            fact["pago"] = {"fecha": fp, "extras": True}
            fact["mensajes"].append((fp, A_COB,
                                     "Pago parcial recibido por el alcance cotizado. El cliente objeta la partida de extras "
                                     "(prueba de espesores y 6 h adicionales): no hay respaldo firmado de su aprobación."))
        else:
            fp = ff + timedelta(days=R.randint(18, 28) if z["cliente"] == "C05" else R.randint(18, 52))
            if fp <= hoy:
                fact["pago"] = {"fecha": fp}
                fact["mensajes"].append((fp, A_COB, "Pago recibido. Factura conciliada."))
            elif fact["vence"] < hoy:
                fact["mensajes"].append((fact["vence"] + timedelta(days=3), A_COB, "Recordatorio de pago enviado por correo."))
        fact["mensajes"] = [m for m in fact["mensajes"] if m[0] <= hoy]
        z["factura"] = fact
        # notas de la tarea
        tm = []
        if z["estrella"]:
            tm = [(z["fecha_exec"], A_SUP,
                   "Hallazgo: indicios de corrosión en el fondo del cuerpo (lado de agua). La prueba de espesores no se "
                   "ejecutó porque el cliente no aprobó el extra a tiempo. Recomendación: incluirla en el próximo alcance."),
                  (z["fecha_exec"], A_SUP,
                   "Desviación de horas: +12%. Se esperó el kit de empacaduras (sin existencia en el almacén). "
                   "Recomendación: tener un kit de reserva antes de la parada."),
                  (z["fecha_exec"], A_SUP,
                   "Pendiente: el certificado de calibración de la válvula de seguridad B quedó sin adjuntar al informe.")]
        elif z["tipo"] == "parada":
            tm = [(z["fecha_exec"], A_SUP, "La parada superó las horas estimadas; se subestima la limpieza y la espera de repuestos.")]
        z["mensajes_tarea"] = [(f, a, t) for f, a, t in tm if f <= hoy]

    ds["cotizaciones"] = quotes
    ds["compras"] = [
        {"ref": "%s-PO01" % MARCA, "prov": "P02", "fecha": D(6), "lineas": [("MAT-EMP", 12, 55)]},
        {"ref": "%s-PO02" % MARCA, "prov": "P03", "fecha": D(5), "lineas": [("MAT-LWC", 4, 120), ("MAT-FOTO", 4, 100)]},
        {"ref": "%s-PO03" % MARCA, "prov": "P01", "fecha": D(3), "lineas": [("MAT-FGAS", 10, 24)]},
        {"ref": "%s-PO04" % MARCA, "prov": "P04", "fecha": D(2), "lineas": [("MAT-MAN", 6, 38), ("MAT-IGN", 2, 135)]},
    ]
    ds["lead_vivo"] = {"nombre": "%s · Planta Farma Norte · Mantenimiento anual caldera (nuevo pedido)" % MARCA,
                       "cliente": "C01", "contacto": "Marcela Rojas", "descripcion": SOLICITUD_FARMA, "fecha": fd(D(0))}
    return ds


def resumen(ds, hoy):
    qs = ds["cotizaciones"]
    est = {}
    for q in qs:
        est[q["estado"]] = est.get(q["estado"], 0) + 1
    ganadas = [q for q in qs if q["estado"] == "ganada"]
    facts = [q["factura"] for q in ganadas]
    abiertas = [(q, f) for q in ganadas for f in [q["factura"]] if f["pago"] is None or f["pago"].get("extras")]
    vencidas = [(q, f) for q, f in abiertas if f["vence"] < hoy]
    tot_f = sum(q["total_con_extras"] for q in ganadas)
    print("HOY:", ds["hoy"])
    print("Clientes %d | contactos %d | equipos %d | empleados %d | catalogo %d"
          % (len(ds["clientes"]), sum(len(c["contactos"]) for c in ds["clientes"]), len(ds["equipos"]),
             len(ds["empleados"]), len(ds["catalogo"])))
    print("Cotizaciones %d  %s" % (len(qs), est))
    print("Ordenes de servicio %d | facturas %d | facturado USD %.0f" % (len(ganadas), len(facts), tot_f))
    print("Facturas con saldo %d, vencidas %d" % (len(abiertas), len(vencidas)))
    por_cli = {}
    for q, f in vencidas:
        por_cli[q["cliente"]] = por_cli.get(q["cliente"], 0) + 1
    print("Vencidas por cliente:", por_cli)
    por_tipo = {}
    for q in ganadas:
        t = por_tipo.setdefault(q["tipo"], [0, 0.0, 0.0])
        t[0] += 1
        t[1] += q["horas_est"]
        t[2] += q["horas_real"]
    for k, (n, e, r) in sorted(por_tipo.items()):
        print("  %-7s n=%2d  horas est %.0f  real %.0f  (%+.0f%%)" % (k, n, e, r, (r / e - 1) * 100 if e else 0))
    star = [q for q in ganadas if q["estrella"]][0]
    print("Caso estrella: %s %s exec %s, proximo vencimiento ~%s"
          % (star["os"], star["cliente"], fd(star["fecha_exec"]), fd(star["fecha_exec"] + timedelta(days=365))))
    print("Aclaraciones por cotizacion (anual/insp): %.1f"
          % (sum(q["aclaraciones"] for q in qs if q["tipo"] in ("anual", "insp")) /
             max(1, len([q for q in qs if q["tipo"] in ("anual", "insp")]))))


# ----------------------------------------------------------------------------
# 2. CONEXION Y CARGA EN ODOO
# ----------------------------------------------------------------------------
class Odoo:
    def __init__(self, url, db, user, key):
        self.url, self.db, self.key = url.rstrip("/"), db, key
        com = xmlrpc.client.ServerProxy(self.url + "/xmlrpc/2/common", allow_none=True)
        self.version = com.version()
        self.uid = com.authenticate(db, user, key, {})
        if not self.uid:
            raise SystemExit("No se pudo autenticar: revisa base, usuario y clave de API.")
        self.m = xmlrpc.client.ServerProxy(self.url + "/xmlrpc/2/object", allow_none=True)

    def x(self, model, method, args=None, kw=None):
        return self.m.execute_kw(self.db, self.uid, self.key, model, method, args or [], kw or {})


class Cargador:
    def __init__(self, o, ds, hoy):
        self.o, self.ds, self.hoy = o, ds, hoy
        self.errores, self.cuenta, self.avisos = [], {}, []
        self._campos, self._cache = {}, {}
        self.mods = set()
        self.prod, self.cli, self.emp, self.eq, self.so = {}, {}, {}, {}, {}
        self.users = {}

    # --- utilidades
    def contar(self, clave, nuevo):
        c = self.cuenta.setdefault(clave, [0, 0])
        c[0 if nuevo else 1] += 1

    def seguro(self, etiqueta, fn, *a, **k):
        try:
            return fn(*a, **k)
        except xmlrpc.client.Fault as e:
            lineas = [l for l in str(e.faultString).strip().splitlines() if l.strip()]
            self.errores.append("%s: %s" % (etiqueta, (lineas[-1] if lineas else "error")[:220]))
        except Exception as e:  # noqa
            self.errores.append("%s: %s: %s" % (etiqueta, type(e).__name__, str(e)[:220]))
        return None

    def campos(self, modelo):
        if modelo not in self._campos:
            try:
                self._campos[modelo] = set(self.o.x(modelo, "fields_get", [], {"attributes": ["type"]}).keys())
            except Exception:  # noqa
                self._campos[modelo] = set()
        return self._campos[modelo]

    def tiene(self, modelo, campo):
        return campo in self.campos(modelo)

    def uno(self, modelo, dominio):
        r = self.o.x(modelo, "search", [dominio], {"limit": 1})
        return r[0] if r else None

    def crear(self, modelo, vals, ctx=None):
        return self.o.x(modelo, "create", [vals], {"context": ctx} if ctx else {})

    def asegurar(self, modelo, dominio, vals, ctx=None):
        i = self.uno(modelo, dominio)
        if i:
            return i, False
        return self.crear(modelo, vals, ctx), True

    def llamar(self, modelo, metodo, ids, ctx=None, **kw):
        k = dict(kw)
        if ctx:
            k["context"] = ctx
        return self.o.x(modelo, metodo, [ids], k)

    def escribir(self, modelo, ids, vals):
        return self.o.x(modelo, "write", [ids, vals])

    def nota(self, modelo, rid, fecha, autor, texto):
        mid = self.o.x(modelo, "message_post", [[rid]],
                       {"body": "<p><b>%s</b> — %s</p>" % (autor, texto), "message_type": "comment",
                        "subtype_xmlid": "mail.mt_note"})
        if isinstance(mid, int):
            try:
                self.escribir("mail.message", [mid], {"date": fdt(fecha, 10)})
            except Exception:  # noqa
                pass

    def aviso(self, t):
        self.avisos.append(t)

    def prod_id(self, codigo):
        if codigo not in self.prod:
            self.prod[codigo] = self.uno("product.product", [("default_code", "=", codigo)])
        return self.prod[codigo]

    def cli_id(self, cid):
        if cid not in self.cli:
            self.cli[cid] = self.uno("res.partner", [("ref", "=", "%s-%s" % (MARCA, cid))])
        return self.cli[cid]

    def emp_id(self, nombre):
        if nombre not in self.emp:
            self.emp[nombre] = self.uno("hr.employee", [("name", "=", nombre)])
        return self.emp[nombre]

    def user_id(self, nombre):
        if nombre not in self.users:
            self.users[nombre] = self.uno("res.users", [("name", "=", nombre)])
        return self.users[nombre]

    def so_id(self, q):
        if q["id"] not in self.so:
            self.so[q["id"]] = self.uno("sale.order", [("client_order_ref", "=", "%s-%s" % (MARCA, q["id"]))])
        return self.so[q["id"]]

    # --- preparación
    def preparar(self):
        r = self.o.x("ir.module.module", "search_read", [[("state", "=", "installed")]], {"fields": ["name"]})
        self.mods = {m["name"] for m in r}
        v = (getattr(self.o, "version", {}) or {}).get("server_version_info") or ["?"]
        print("Odoo versión:", ".".join(str(p) for p in v[:2]), "| módulos instalados:", len(self.mods))
        necesarios = {"contactos": "contacts", "ventas": "sale", "compras": "purchase", "inventario": "stock",
                      "proyecto": "project", "facturas": "account", "mantenimiento": "maintenance",
                      "empleados": "hr", "crm": "crm", "horas": "hr_timesheet"}
        for etiqueta, mod in necesarios.items():
            if mod not in self.mods and not (mod == "contacts"):
                self.aviso("Módulo '%s' no instalado: se omite lo que dependa de él (%s)." % (mod, etiqueta))
        for modelo in ("res.partner", "sale.order", "account.move", "project.task", "purchase.order",
                       "stock.quant", "maintenance.equipment", "crm.lead", "hr.employee"):
            ok = None
            for metodo, kw in (("check_access_rights", {"raise_exception": False}), ("has_access", {})):
                try:
                    ok = self.o.x(modelo, metodo, ["create"], kw)
                    break
                except Exception:  # noqa
                    continue
            if ok is False:
                self.aviso("El usuario NO puede crear en %s: esa parte fallará." % modelo)

    # --- fases
    def f_catalogo(self):
        f = self.campos("product.template")
        for p in self.ds["catalogo"]:
            def go(p=p):
                vals = {"name": p["nombre"], "default_code": p["codigo"], "list_price": p["precio"],
                        "standard_price": p["costo"], "sale_ok": True, "purchase_ok": p["tipo"] == "bien"}
                if p["tipo"] == "servicio":
                    if "detailed_type" in f:
                        vals["detailed_type"] = "service"
                    else:
                        vals["type"] = "service"
                elif "is_storable" in f:
                    vals.update(type="consu", is_storable=True)
                elif "detailed_type" in f:
                    vals["detailed_type"] = "product"
                else:
                    vals["type"] = "product"
                i, n = self.asegurar("product.product", [("default_code", "=", p["codigo"])], vals)
                self.prod[p["codigo"]] = i
                self.contar("productos", n)
            self.seguro("producto " + p["codigo"], go)

    def f_contactos(self):
        ve = self.uno("res.country", [("code", "=", "VE")])
        for c in self.ds["clientes"]:
            def go(c=c):
                vals = {"name": c["nombre"], "ref": "%s-%s" % (MARCA, c["id"]), "is_company": True,
                        "company_type": "company", "city": c["ciudad"], "email": c["email"], "phone": c["telefono"],
                        "comment": "Sector: %s. Cliente ficticio del demo TACA." % c["sector"]}
                if ve:
                    vals["country_id"] = ve
                i, n = self.asegurar("res.partner", [("ref", "=", vals["ref"])], vals)
                self.cli[c["id"]] = i
                self.contar("clientes", n)
                for k in c["contactos"]:
                    _, nn = self.asegurar("res.partner", [("name", "=", k["nombre"]), ("parent_id", "=", i)],
                                          {"name": k["nombre"], "function": k["cargo"], "email": k["email"],
                                           "parent_id": i, "type": "contact"})
                    self.contar("contactos", nn)
            self.seguro("cliente " + c["id"], go)
        for p in self.ds["proveedores"]:
            def gop(p=p):
                vals = {"name": p["nombre"], "ref": "%s-%s" % (MARCA, p["id"]), "is_company": True,
                        "comment": "Proveedor ficticio del demo TACA."}
                if self.tiene("res.partner", "supplier_rank"):
                    vals["supplier_rank"] = 1
                i, n = self.asegurar("res.partner", [("ref", "=", vals["ref"])], vals)
                self.cli[p["id"]] = i
                self.contar("proveedores", n)
            self.seguro("proveedor " + p["id"], gop)

    def f_equipos(self):
        if "maintenance" not in self.mods:
            return
        cats = {}
        for nombre in sorted({e["categoria"] for e in self.ds["equipos"]}):
            self.seguro("categoría " + nombre, lambda nombre=nombre: cats.__setitem__(
                nombre, self.asegurar("maintenance.equipment.category", [("name", "=", nombre)], {"name": nombre})[0]))
        nom = {c["id"]: c for c in self.ds["clientes"]}
        for e in self.ds["equipos"]:
            def go(e=e):
                c = nom[e["cliente"]]
                vals = {"name": "%s · %s" % (e["nombre"], c["nombre"]), "serial_no": e["serie"], "model": e["modelo"],
                        "location": "%s — %s" % (c["nombre"], c["ciudad"]), "period": 365,
                        "effective_date": e["instalacion"],
                        "note": "Equipo ficticio del demo TACA. Cliente: %s." % c["nombre"]}
                if e["categoria"] in cats:
                    vals["category_id"] = cats[e["categoria"]]
                i, n = self.asegurar("maintenance.equipment", [("serial_no", "=", e["serie"])], vals)
                self.eq[e["id"]] = i
                self.contar("equipos", n)
            self.seguro("equipo " + e["id"], go)

    def f_empleados(self):
        if "hr" not in self.mods:
            return
        for p in self.ds["empleados"]:
            def go(p=p):
                tags = [self.asegurar("hr.employee.category", [("name", "=", t)], {"name": t})[0] for t in p["etiquetas"]]
                i, n = self.asegurar("hr.employee", [("name", "=", p["nombre"])],
                                     {"name": p["nombre"], "job_title": p["cargo"], "work_email": p["email"],
                                      "category_ids": [(6, 0, tags)]})
                self.emp[p["nombre"]] = i
                self.contar("empleados", n)
            self.seguro("empleado " + p["nombre"], go)

    def f_inventario(self):
        if "stock" not in self.mods:
            return
        wh = self.o.x("stock.warehouse", "search_read", [[]], {"fields": ["lot_stock_id"], "limit": 1})
        if not wh:
            self.aviso("No hay almacén: se omite el inventario.")
            return
        loc = wh[0]["lot_stock_id"][0]
        for codigo, (cant, minimo) in self.ds["stock"].items():
            def go(codigo=codigo, cant=cant, minimo=minimo):
                pid = self.prod_id(codigo)
                if not pid:
                    return
                if self.uno("stock.quant", [("product_id", "=", pid), ("location_id", "=", loc)]):
                    self.contar("existencias", False)
                    return
                q = self.crear("stock.quant", {"product_id": pid, "location_id": loc, "inventory_quantity": cant},
                               {"inventory_mode": True})
                self.llamar("stock.quant", "action_apply_inventory", [q])
                self.contar("existencias", True)
                self.asegurar("stock.warehouse.orderpoint", [("product_id", "=", pid)],
                              {"product_id": pid, "location_id": loc, "product_min_qty": minimo,
                               "product_max_qty": minimo * 3, "trigger": "manual"})
            self.seguro("inventario " + codigo, go)

    def f_compras(self):
        if "purchase" not in self.mods:
            return
        for po in self.ds["compras"]:
            def go(po=po):
                prov = self.cli_id(po["prov"])
                lineas = [(0, 0, {"product_id": self.prod_id(c), "name": c, "product_qty": q, "price_unit": p,
                                  "date_planned": fdt(po["fecha"] + timedelta(days=7))}) for c, q, p in po["lineas"]]
                vals = {"partner_id": prov, "partner_ref": po["ref"], "date_order": fdt(po["fecha"]), "order_line": lineas}
                _, n = self.asegurar("purchase.order", [("partner_ref", "=", po["ref"])], vals,
                                     {"tracking_disable": True})
                self.contar("solicitudes de compra", n)
            self.seguro("compra " + po["ref"], go)

    def f_ventas(self):
        if "sale" not in self.mods:
            return
        ctx = {"tracking_disable": True, "mail_create_nolog": True}
        tipo_act = self.seguro("tipo actividad", lambda: (self.o.x(
            "ir.model.data", "search_read", [[("module", "=", "mail"), ("name", "=", "mail_activity_data_call")]],
            {"fields": ["res_id"], "limit": 1}) or [{}])[0].get("res_id"))
        for q in self.ds["cotizaciones"]:
            def go(q=q):
                ref = "%s-%s" % (MARCA, q["id"])
                existente = self.uno("sale.order", [("client_order_ref", "=", ref)])
                if existente:
                    self.so[q["id"]] = existente
                    self.contar("cotizaciones", False)
                    return
                partner = self.cli_id(q["cliente"])
                lineas = [(0, 0, {"product_id": self.prod_id(l["codigo"]), "name": l["nombre"],
                                  "product_uom_qty": l["cantidad"], "price_unit": l["precio"]}) for l in q["lineas"]]
                vals = {"partner_id": partner, "date_order": fdt(q["fecha_cot"]), "validity_date": fd(q["vence"]),
                        "client_order_ref": ref, "order_line": lineas,
                        "note": "Cotización ficticia del demo TACA. %s" % q.get("nota", "")}
                u = self.user_id("Luis Paredes")
                if u:
                    vals["user_id"] = u
                sid = self.crear("sale.order", vals, ctx)
                self.so[q["id"]] = sid
                self.contar("cotizaciones", True)
                self.seguro("enviar " + q["id"], self.llamar, "sale.order", "action_quotation_sent", [sid])
                if q["estado"] == "ganada":
                    self.llamar("sale.order", "action_confirm", [sid])
                    self.escribir("sale.order", [sid], {"date_order": fdt(q["fecha_aprob"])})
                    if q["extras"]:
                        self.escribir("sale.order", [sid], {"order_line": [(0, 0, {
                            "product_id": self.prod_id(x["codigo"]), "name": x["nombre"],
                            "product_uom_qty": x["cantidad"], "price_unit": x["precio"]}) for x in q["extras"]]})
                elif q["estado"] == "perdida":
                    self.seguro("cancelar " + q["id"], self.llamar, "sale.order", "action_cancel", [sid],
                                {"disable_cancel_warning": True})
                for f, a, t in q["mensajes"]:
                    self.seguro("nota " + q["id"], self.nota, "sale.order", sid, f, a, t)
                if q["estado"] == "enviada" and tipo_act:
                    self.seguro("actividad " + q["id"], self.actividad, sid, tipo_act, q)
                if "crm" in self.mods:
                    self.seguro("oportunidad " + q["id"], self.oportunidad, q, sid, partner)
            self.seguro("cotización " + q["id"], go)

    def actividad(self, sid, tipo, q):
        modelo = self.uno("ir.model", [("model", "=", "sale.order")])
        self.crear("mail.activity", {"res_model_id": modelo, "res_id": sid, "activity_type_id": tipo,
                                     "summary": "Seguimiento de cotización %s" % q["id"],
                                     "date_deadline": fd(self.hoy + timedelta(days=1)), "user_id": self.o.uid})

    def oportunidad(self, q, sid, partner):
        nombre = "%s-%s · %s" % (MARCA, q["id"], q["tipo"])
        vals = {"name": nombre, "partner_id": partner, "type": "opportunity", "description": q["pedido"],
                "expected_revenue": q["total"]}
        lid, n = self.asegurar("crm.lead", [("name", "=", nombre)], vals, {"tracking_disable": True})
        if n:
            if self.tiene("sale.order", "opportunity_id"):
                self.escribir("sale.order", [sid], {"opportunity_id": lid})
            if q["estado"] == "ganada":
                self.seguro("ganada", self.llamar, "crm.lead", "action_set_won", [lid])
            elif q["estado"] == "perdida":
                self.seguro("perdida", self.llamar, "crm.lead", "action_set_lost", [lid])
            self.contar("oportunidades", True)

    def f_proyecto(self):
        if "project" not in self.mods:
            return
        pv = {"name": "Órdenes de servicio TACA"}
        if self.tiene("project.project", "allow_timesheets"):
            pv["allow_timesheets"] = "hr_timesheet" in self.mods
        pid, _ = self.asegurar("project.project", [("name", "=", pv["name"])], pv)
        etapas = {}
        for k, n in enumerate(["Programada", "En ejecución", "Ejecutada", "Cerrada"]):
            etapas[n] = self.asegurar("project.task.type", [("name", "=", n), ("project_ids", "in", [pid])],
                                      {"name": n, "sequence": 10 + k, "project_ids": [(4, pid)]})[0]
        campo_h = "allocated_hours" if self.tiene("project.task", "allocated_hours") else "planned_hours"
        for q in sorted([z for z in self.ds["cotizaciones"] if z["estado"] == "ganada"], key=lambda z: z["fecha_exec"]):
            def go(q=q):
                eq = next(e for e in self.ds["equipos"] if e["id"] == q["equipo"])
                nombre = "%s · %s · %s · %s" % (q["os"], next(c["nombre"] for c in self.ds["clientes"] if c["id"] == q["cliente"]),
                                                {"anual": "Mantenimiento anual", "prev": "Mantenimiento preventivo",
                                                 "corr": "Correctivo", "insp": "Inspección", "parada": "Parada programada"}[q["tipo"]],
                                                eq["serie"])
                if self.uno("project.task", [("name", "=", nombre), ("project_id", "=", pid)]):
                    self.contar("órdenes de servicio", False)
                    return
                desc = "<p>Cotización %s-%s.</p><ul>%s</ul>" % (MARCA, q["id"], "".join(
                    "<li>%s × %s</li>" % (l["cantidad"], l["nombre"]) for l in q["lineas"]))
                vals = {"name": nombre, "project_id": pid, "partner_id": self.cli_id(q["cliente"]), "description": desc,
                        "stage_id": etapas["Cerrada"], campo_h: q["horas_est"], "date_deadline": fd(q["fecha_exec"])}
                tid = self.crear("project.task", vals, {"tracking_disable": True, "mail_create_nolog": True})
                self.contar("órdenes de servicio", True)
                if self.tiene("project.task", "state"):
                    self.seguro("estado tarea", self.escribir, "project.task", [tid], {"state": "1_done"})
                sid = self.so_id(q)
                if sid and self.tiene("project.task", "sale_order_id"):
                    self.seguro("vincular orden", self.escribir, "project.task", [tid], {"sale_order_id": sid})
                if "hr_timesheet" in self.mods:
                    for t in q["timesheets"]:
                        e = self.emp_id(t["empleado"])
                        if e:
                            self.seguro("parte de horas", self.crear, "account.analytic.line",
                                        {"name": "Trabajo en sitio %s" % q["os"], "project_id": pid, "task_id": tid,
                                         "employee_id": e, "unit_amount": t["horas"], "date": t["fecha"]})
                for f, a, tx in q["mensajes_tarea"]:
                    self.seguro("nota tarea", self.nota, "project.task", tid, f, a, tx)
            self.seguro("tarea " + q["os"], go)

    def f_facturas(self):
        if "sale" not in self.mods or "account" not in self.mods:
            return
        for q in [z for z in self.ds["cotizaciones"] if z["estado"] == "ganada"]:
            def go(q=q):
                sid = self.so_id(q)
                if not sid:
                    return
                lee = lambda: self.o.x("sale.order", "read", [[sid]], {"fields": ["invoice_ids"]})[0]["invoice_ids"]
                if lee():
                    self.contar("facturas", False)
                    return
                ctx = {"active_model": "sale.order", "active_ids": [sid], "active_id": sid}
                w = self.crear("sale.advance.payment.inv", {"advance_payment_method": "delivered"}, ctx)
                self.llamar("sale.advance.payment.inv", "create_invoices", [w], ctx)
                inv = (lee() or [None])[-1]
                if not inv:
                    self.errores.append("factura %s: no se generó (revisa la política de facturación del servicio)" % q["id"])
                    return
                fa = q["factura"]
                self.escribir("account.move", [inv], {"invoice_date": fd(fa["fecha"]), "invoice_date_due": fd(fa["vence"])})
                self.llamar("account.move", "action_post", [inv])
                self.contar("facturas", True)
                if fa["pago"]:
                    ctxp = {"active_model": "account.move", "active_ids": [inv], "active_id": inv}
                    vals = {"payment_date": fd(fa["pago"]["fecha"])}
                    if fa["pago"].get("extras"):
                        d = self.o.x("account.move", "read", [[inv]], {"fields": ["amount_total", "amount_untaxed"]})[0]
                        extras = sum(x["cantidad"] * x["precio"] for x in q["extras"])
                        ratio = d["amount_total"] / d["amount_untaxed"] if d["amount_untaxed"] else 1.0
                        vals["amount"] = round(d["amount_total"] - extras * ratio, 2)
                    pw = self.crear("account.payment.register", vals, ctxp)
                    self.llamar("account.payment.register", "action_create_payments", [pw], ctxp)
                    self.contar("pagos", True)
                for f, a, t in fa["mensajes"]:
                    self.seguro("nota factura", self.nota, "account.move", inv, f, a, t)
            self.seguro("factura " + q["id"], go)

    def f_mantenimiento(self):
        if "maintenance" not in self.mods:
            return
        hecho = self.uno("maintenance.stage", [("done", "=", True)])
        for q in [z for z in self.ds["cotizaciones"] if z["estado"] == "ganada"]:
            def go(q=q):
                eq = self.eq.get(q["equipo"]) or self.uno("maintenance.equipment", [("serial_no", "=", next(
                    e["serie"] for e in self.ds["equipos"] if e["id"] == q["equipo"]))])
                if not eq:
                    return
                nombre = "%s · %s" % (q["os"], {"anual": "Mantenimiento anual", "prev": "Mantenimiento preventivo",
                                                 "corr": "Correctivo", "insp": "Inspección", "parada": "Parada programada"}[q["tipo"]])
                vals = {"name": nombre, "equipment_id": eq, "request_date": fd(q["fecha_exec"]),
                        "schedule_date": fdt(q["fecha_exec"]), "close_date": fd(q["fecha_exec"]),
                        "maintenance_type": "corrective" if q["tipo"] == "corr" else "preventive",
                        "description": "Servicio ficticio del demo TACA (cotización %s-%s)." % (MARCA, q["id"])}
                if hecho:
                    vals["stage_id"] = hecho
                _, n = self.asegurar("maintenance.request", [("name", "=", nombre), ("equipment_id", "=", eq)], vals,
                                     {"tracking_disable": True})
                self.contar("solicitudes de mantenimiento", n)
            self.seguro("mantenimiento " + q["id"], go)

    def f_lead(self):
        if "crm" not in self.mods:
            return
        l = self.ds["lead_vivo"]
        def go():
            partner = self.cli_id(l["cliente"])
            _, n = self.asegurar("crm.lead", [("name", "=", l["nombre"])],
                                 {"name": l["nombre"], "partner_id": partner, "type": "opportunity",
                                  "contact_name": l["contacto"], "description": l["descripcion"]},
                                 {"tracking_disable": True})
            self.contar("pedido nuevo (para el Acto 1)", n)
        self.seguro("pedido nuevo", go)

    def ejecutar(self, fases):
        self.preparar()
        for f in FASES:
            if f in fases:
                print("→ fase:", f)
                getattr(self, "f_" + f)()
        print("\nRESULTADO (nuevos / ya existían):")
        for k, (n, e) in sorted(self.cuenta.items()):
            print("  %-34s %4d / %d" % (k, n, e))
        for a in self.avisos:
            print("AVISO:", a)
        if self.errores:
            vistos = []
            for e in self.errores:
                if e not in vistos:
                    vistos.append(e)
            print("\nERRORES (%d, %d distintos). Muestra de los primeros:" % (len(self.errores), len(vistos)))
            for e in vistos[:25]:
                print("  -", e)
        else:
            print("\nSin errores.")


# ----------------------------------------------------------------------------
# 3. ODOO SIMULADO (solo para --selftest: valida la lógica Python, no a Odoo)
# ----------------------------------------------------------------------------
class Falso:
    uid = 7
    version = {"server_version_info": [19, 0, 0, "final", 0, ""]}

    def __init__(self):
        self.n = 1000
        self.llamadas = 0

    def x(self, model, method, args=None, kw=None):
        self.llamadas += 1
        kw = kw or {}
        if model == "ir.module.module":
            return [{"name": m} for m in ("sale", "purchase", "stock", "project", "account", "maintenance", "hr",
                                          "crm", "hr_timesheet", "contacts")]
        if method == "fields_get":
            return {k: {} for k in ("is_storable", "allocated_hours", "state", "sale_order_id", "opportunity_id",
                                     "supplier_rank", "allow_timesheets")}
        if method == "search":
            return []
        if method == "search_read":
            if model == "stock.warehouse":
                return [{"id": 1, "lot_stock_id": [8, "WH/Stock"]}]
            return []
        if method == "read":
            clave = (model, tuple(args[0]) if args else ())
            vistos = self.__dict__.setdefault("vistos", {})
            vistos[clave] = vistos.get(clave, 0) + 1
            facturas = [] if (model == "sale.order" and vistos[clave] == 1) else [self.n + 5]
            return [{"id": 1, "invoice_ids": facturas, "amount_total": 1000.0, "amount_untaxed": 1000.0}]
        if method in ("check_access_rights", "has_access"):
            return True
        if method == "message_post":
            self.n += 1
            return self.n
        self.n += 1
        return self.n


# ----------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="Datos ficticios del demo TACA en Odoo")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--solo", default=",".join(FASES))
    ap.add_argument("--hoy", default=None)
    ap.add_argument("--json", default=None)
    a = ap.parse_args()
    hoy = datetime.strptime(a.hoy, "%Y-%m-%d").date() if a.hoy else date.today()
    ds = build_dataset(hoy)
    fases = [f.strip() for f in a.solo.split(",") if f.strip()]
    malas = [f for f in fases if f not in FASES]
    if malas:
        sys.exit("Fases desconocidas: %s. Válidas: %s" % (malas, ",".join(FASES)))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump(ds, fh, ensure_ascii=False, indent=1, default=lambda o: fd(o) if isinstance(o, date) else str(o))
        print("JSON escrito en", a.json)
    if a.dry_run:
        resumen(ds, hoy)
        return
    if a.selftest:
        resumen(ds, hoy)
        f = Falso()
        c = Cargador(f, ds, hoy)
        c.ejecutar(fases)
        print("\n(selftest) llamadas simuladas:", f.llamadas)
        return
    faltan = [v for v in ("ODOO_URL", "ODOO_DB", "ODOO_USER", "ODOO_KEY") if not os.environ.get(v)]
    if faltan:
        sys.exit("Faltan variables de entorno: " + ", ".join(faltan))
    o = Odoo(os.environ["ODOO_URL"], os.environ["ODOO_DB"], os.environ["ODOO_USER"], os.environ["ODOO_KEY"])
    Cargador(o, ds, hoy).ejecutar(fases)


if __name__ == "__main__":
    main()
