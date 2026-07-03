#!/usr/bin/env python3
from __future__ import annotations

import importlib.util
import io
import math
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import unicodedata
from collections import Counter
from itertools import combinations
from pathlib import Path


def instalar_dependencias():
    paquetes = {
        "streamlit": "streamlit>=1.40",
        "pandas": "pandas>=2.1",
        "numpy": "numpy>=1.26",
        "matplotlib": "matplotlib>=3.8",
        "networkx": "networkx>=3.2",
        "openpyxl": "openpyxl>=3.1",
    }
    faltantes = [
        paquete
        for modulo, paquete in paquetes.items()
        if importlib.util.find_spec(modulo) is None
    ]
    if faltantes:
        subprocess.check_call([sys.executable, "-m", "pip", "install", *faltantes])


def iniciar_streamlit():
    try:
        from streamlit.runtime.scriptrunner import get_script_run_ctx
        contexto = get_script_run_ctx()
    except Exception:
        contexto = None
    if contexto is None and __name__ == "__main__":
        raise SystemExit(
            subprocess.call(
                [
                    sys.executable,
                    "-m",
                    "streamlit",
                    "run",
                    os.path.abspath(__file__),
                ]
            )
        )


if __name__ == "__main__":
    instalar_dependencias()
    iniciar_streamlit()

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import Wedge
from matplotlib.textpath import TextPath
import numpy as np
import pandas as pd
import networkx as nx
import streamlit as st
from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter


VACIOS = {"", "nan", "none", "null", "na", "n/a", "<na>", "no aplica"}
MESES = {
    "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
    "agosto", "septiembre", "setiembre", "octubre", "noviembre", "diciembre",
}
STOPWORDS = {
    "que", "como", "para", "pero", "porque", "esta", "este", "esto", "esa",
    "ese", "una", "uno", "unos", "unas", "del", "las", "los", "con", "sin",
    "por", "entre", "desde", "hasta", "sobre", "muy", "mas", "más", "tambien",
    "también", "cuando", "donde", "todo", "toda", "todos", "todas", "hay",
    "fue", "son", "era", "ser", "tiene", "tienen", "tener", "hace", "hacer",
    "aqui", "aquí", "ahi", "ahí", "voy", "vamos", "puede", "pueden", "pues",
    "solo", "cada", "mismo", "misma", "mira", "miren", "quiero", "vean",
    "casa", "arquitecto", "usuario", "video", "espacio", "metros", "metro",
    "hora", "horas", "dia", "dias", "día", "días",
} | MESES

SINGULARES = {
    "alertas": "alerta", "imágenes": "imagen", "imagenes": "imagen",
    "movimientos": "movimiento", "registros": "registro", "mapas": "mapa",
    "actividades": "actividad", "situaciones": "situacion",
    "ocasiones": "ocasion", "notificaciones": "notificacion",
    "habitaciones": "habitacion", "objetivos": "objetivo",
    "cualidades": "cualidad", "conceptos": "concepto",
    "comentarios": "comentario", "usuarios": "usuario",
    "materiales": "material", "colores": "color", "texturas": "textura",
    "ventanas": "ventana", "puertas": "puerta", "pisos": "piso",
    "muros": "muro", "plafones": "plafon", "datos": "dato",
    "crisis": "crisis", "analisis": "analisis",
}
POSITIVAS = {
    "bonito", "bella", "bello", "excelente", "encanta", "amplio", "comodo",
    "comodidad", "eficiente", "funcional", "agradable", "calidad", "bien",
    "mejor", "perfecto", "increible", "elegante", "tranquilo", "seguridad",
    "confort", "practico", "integrado", "iluminado", "fresco",
}
NEGATIVAS = {
    "problema", "malo", "dificil", "error", "falla", "riesgo", "ruido",
    "humedad", "pequeno", "limitado", "incomodo", "oscuro", "caro",
    "desperdicio", "conflicto", "aislamiento",
}


def vacio(valor):
    if valor is None:
        return True
    if isinstance(valor, float) and math.isnan(valor):
        return True
    return str(valor).strip().lower() in VACIOS


def limpiar(valor):
    if vacio(valor):
        return ""
    texto = unicodedata.normalize("NFC", str(valor)).lower()
    texto = texto.replace("\xa0", " ")
    texto = re.sub(r"\bwi[\s-]?fi\b", "wifi", texto)
    texto = re.sub(r"\bwhats[\s-]?app\b", "whatsapp", texto)
    texto = re.sub(r"\s+", " ", texto)
    return texto.strip()


def sin_acentos(texto):
    return "".join(
        caracter
        for caracter in unicodedata.normalize("NFKD", texto)
        if not unicodedata.combining(caracter)
    )


def singular(palabra):
    palabra = palabra.lower()
    if palabra in SINGULARES:
        return SINGULARES[palabra]
    if palabra.endswith(("sis", "xis", "us")):
        return palabra
    if len(palabra) > 6 and palabra.endswith("ces"):
        return palabra[:-3] + "z"
    if len(palabra) > 6 and palabra.endswith("iones"):
        return palabra[:-2]
    if len(palabra) > 5 and palabra.endswith("es"):
        base = palabra[:-2]
        if base.endswith(("d", "l", "n", "r", "s", "z", "j", "x", "ch")):
            return base
    if len(palabra) > 4 and palabra.endswith("s") and palabra[-2] in "aeiou":
        return palabra[:-1]
    return palabra


def tokenizar(valor, extras=None):
    texto = sin_acentos(limpiar(valor))
    texto = re.sub(r"[^a-zñ\s]", " ", texto)
    excluidas = STOPWORDS | set(extras or [])
    resultado = []
    for palabra in texto.split():
        canonica = singular(palabra)
        if len(canonica) >= 3 and canonica not in excluidas:
            resultado.append(canonica)
    return resultado


def sentimiento(texto):
    palabras = tokenizar(texto)
    positivos = sum(palabra in POSITIVAS for palabra in palabras)
    negativos = sum(palabra in NEGATIVAS for palabra in palabras)
    puntaje = (positivos - negativos) / max(1, positivos + negativos)
    etiqueta = "positivo" if puntaje > 0.15 else "negativo" if puntaje < -0.15 else "neutral"
    return etiqueta, puntaje


def abrir_excel(datos):
    return load_workbook(io.BytesIO(datos), read_only=True, data_only=True)


def separar(valor):
    return [
        elemento.strip()
        for elemento in re.split(r"[,;/|\n]+", limpiar(valor))
        if elemento.strip() and elemento.strip() not in VACIOS
    ]


@st.cache_data(show_spinner=False)
def extraer_crm(datos):
    libro = abrir_excel(datos)
    arquitecto, usuario, fuentes, objetivos, atributos, catalogos = [], [], [], [], [], []

    for nombre in ("CE", "CF", "CC"):
        if nombre not in libro.sheetnames:
            continue
        hoja = libro[nombre]
        seccion, encabezados = "", []
        for numero, fila in enumerate(hoja.iter_rows(values_only=True), 1):
            valores = [limpiar(valor) for valor in fila]
            no_vacios = [valor for valor in valores if valor]
            if not no_vacios:
                continue
            if len(no_vacios) == 1 and numero > 1:
                seccion, encabezados = no_vacios[0], []
                continue
            if not encabezados:
                encabezados = valores
                continue
            for indice, valor in enumerate(valores):
                if valor:
                    catalogos.append({
                        "catalogo": nombre, "seccion": seccion,
                        "campo": encabezados[indice] if indice < len(encabezados) else "",
                        "valor": valor, "fila_origen": numero,
                    })

    hoja = libro["CRM-Arquitecto"]
    bloques = [limpiar(celda.value) for celda in hoja[2]]
    encabezados = [limpiar(celda.value) for celda in hoja[3]]
    bloque_actual, definiciones = "datos_generales", []
    for indice, encabezado in enumerate(encabezados):
        if indice < len(bloques) and bloques[indice]:
            bloque_actual = bloques[indice]
        definiciones.append((indice, bloque_actual, encabezado or get_column_letter(indice + 1)))

    for numero, fila in enumerate(hoja.iter_rows(min_row=4, values_only=True), 4):
        v = [limpiar(valor) for valor in fila]
        if not any(v):
            continue
        base = {
            "fila_origen": numero, "registro": v[0], "id_video": v[1],
            "youtuber": v[2], "video": v[3], "tipo_vivienda": v[4],
            "planta": v[5], "duracion": v[6], "fecha_publicacion": v[7],
            "fecha_consulta": v[8], "url": v[9], "vistas": v[10],
            "likes": v[11], "comentarios": v[12], "espacio": v[13],
            "discurso": v[15],
        }
        arquitecto.append(base)
        if base["discurso"]:
            fuentes.append({
                "caso_id": base["id_video"], "actor": "arquitecto",
                "tipo_fuente": "discurso_arquitecto", "seccion": base["espacio"],
                "item": base["video"], "texto": base["discurso"],
                "referencia_origen": f"crm-arquitecto!p{numero}",
                "orden": numero, "youtuber": base["youtuber"], "usuario": "",
                "likes": base["likes"], "clasificacion_original": "",
            })
        for n, indice in enumerate(range(16, 20), 1):
            if indice < len(v) and v[indice]:
                objetivos.append({
                    "id_video": base["id_video"], "fila_origen": numero,
                    "espacio": base["espacio"], "dimension": f"objetivo_{n}",
                    "valor": v[indice],
                })
        for dimension, indice in (
            ("cualidad_espacio", 20), ("concepto_repetido", 21),
            ("lenguaje_1", 22), ("lenguaje_2", 23),
        ):
            if indice < len(v):
                for etiqueta in separar(v[indice]):
                    objetivos.append({
                        "id_video": base["id_video"], "fila_origen": numero,
                        "espacio": base["espacio"], "dimension": dimension,
                        "valor": etiqueta,
                    })
        for indice, bloque, encabezado in definiciones[24:]:
            if indice < len(v) and v[indice]:
                atributos.append({
                    "id_video": base["id_video"], "fila_origen": numero,
                    "espacio": base["espacio"], "bloque": bloque,
                    "atributo": encabezado, "valor": v[indice],
                    "columna_origen": get_column_letter(indice + 1),
                })

    hoja = libro["CRM-Usuario"]
    encabezados_usuario = [
        re.sub(r"[^a-z0-9]+", "_", sin_acentos(limpiar(celda.value))).strip("_")
        for celda in hoja[1]
    ]
    for numero, fila in enumerate(hoja.iter_rows(min_row=2, values_only=True), 2):
        v = [limpiar(valor) for valor in fila]
        if not any(v):
            continue
        registro = {
            (encabezados_usuario[i] or f"columna_{i + 1}"): valor
            for i, valor in enumerate(v)
            if i < len(encabezados_usuario)
        }
        registro["fila_origen"] = numero
        usuario.append(registro)
        comun = {
            "caso_id": v[0], "actor": "usuario", "youtuber": "",
            "usuario": v[2], "likes": v[5], "clasificacion_original": v[6],
            "orden": numero,
        }
        if v[4]:
            fuentes.append({
                **comun, "tipo_fuente": "comentario_usuario", "seccion": v[10],
                "item": v[8], "texto": v[4],
                "referencia_origen": f"crm-usuario!e{numero}",
            })
        if v[11]:
            fuentes.append({
                **comun, "tipo_fuente": "percepcion_codificada", "seccion": v[10],
                "item": v[9], "texto": v[11],
                "referencia_origen": f"crm-usuario!l{numero}",
            })

    return {
        "crm_arquitecto": pd.DataFrame(arquitecto),
        "crm_usuario": pd.DataFrame(usuario),
        "fuentes": pd.DataFrame(fuentes),
        "objetivos": pd.DataFrame(objetivos),
        "atributos": pd.DataFrame(atributos),
        "catalogos": pd.DataFrame(catalogos),
    }


def analizar_fuentes(fuentes, extras=None):
    datos = fuentes.copy()
    datos["texto_original"] = datos["texto"]
    datos["texto"] = datos["texto"].map(limpiar)
    datos = datos[datos["texto"] != ""].reset_index(drop=True)
    datos["tokens"] = datos["texto"].map(lambda texto: " ".join(tokenizar(texto, extras)))
    sentimientos = datos["texto"].map(sentimiento)
    datos["sentimiento"] = sentimientos.map(lambda valor: valor[0])
    datos["puntaje_sentimiento"] = sentimientos.map(lambda valor: valor[1])
    datos.insert(0, "segmento_id", [f"crm-seg-{i:05d}" for i in range(1, len(datos) + 1)])

    frecuencias, ngramas = [], []
    for (caso, actor, fuente), grupo in datos.groupby(["caso_id", "actor", "tipo_fuente"]):
        contador = Counter(" ".join(grupo["tokens"]).split())
        total = sum(contador.values())
        for rango, (termino, frecuencia) in enumerate(contador.most_common(), 1):
            frecuencias.append({
                "caso_id": caso, "actor": actor, "tipo_fuente": fuente,
                "termino": termino, "frecuencia": frecuencia,
                "porcentaje": frecuencia / total if total else 0, "rango": rango,
            })
        for n in (2, 3):
            contador_ngramas = Counter()
            for texto in grupo["tokens"]:
                palabras = texto.split()
                contador_ngramas.update(
                    " ".join(palabras[i:i+n]) for i in range(len(palabras) - n + 1)
                )
            for rango, (ngrama, frecuencia) in enumerate(contador_ngramas.most_common(100), 1):
                ngramas.append({
                    "caso_id": caso, "actor": actor, "tipo_fuente": fuente,
                    "n": n, "ngrama": ngrama, "frecuencia": frecuencia, "rango": rango,
                })
    frecuencias = pd.DataFrame(frecuencias)
    ngramas = pd.DataFrame(ngramas)

    globales = Counter(" ".join(datos["tokens"]).split())
    terminos = [termino for termino, _ in globales.most_common(60)]
    posicion = {termino: i for i, termino in enumerate(terminos)}
    matriz = np.zeros((len(terminos), len(terminos)), dtype=int)
    for texto in datos["tokens"]:
        presentes = sorted({posicion[p] for p in texto.split() if p in posicion})
        for i in presentes:
            matriz[i, i] += 1
            for j in presentes:
                if j > i:
                    matriz[i, j] += 1
                    matriz[j, i] += 1
    adyacencia = pd.DataFrame(matriz, columns=terminos)
    adyacencia.insert(0, "termino_fila", terminos)

    resumen = datos.groupby(["actor", "tipo_fuente"]).agg(
        segmentos=("texto", "count"),
        palabras=("tokens", lambda valores: sum(len(v.split()) for v in valores)),
        sentimiento_medio=("puntaje_sentimiento", "mean"),
        positivos=("sentimiento", lambda v: int((v == "positivo").sum())),
        neutrales=("sentimiento", lambda v: int((v == "neutral").sum())),
        negativos=("sentimiento", lambda v: int((v == "negativo").sum())),
    ).reset_index()
    return datos, frecuencias, ngramas, adyacencia, resumen


def analizar_grafo(grafo, frecuencias_nodos=None, sentimientos=None, tipo="palabra"):
    """Calcula comunidades y centralidades sin descartar nodos ni aristas."""
    if grafo.number_of_nodes() == 0:
        vacios_nodos = pd.DataFrame(columns=[
            "nodo", "tipo", "comunidad", "frecuencia", "sentimiento_medio",
            "grado", "grado_ponderado", "centralidad_grado",
            "intermediacion", "pagerank",
        ])
        vacios_aristas = pd.DataFrame(columns=[
            "origen", "destino", "peso", "comunidad_origen", "comunidad_destino",
            "intra_comunidad",
        ])
        return vacios_nodos, vacios_aristas, pd.DataFrame()

    comunidades = list(nx.community.greedy_modularity_communities(grafo, weight="weight"))
    comunidad_por_nodo = {}
    for numero, comunidad in enumerate(
        sorted(comunidades, key=len, reverse=True), 1
    ):
        for nodo in comunidad:
            comunidad_por_nodo[nodo] = numero

    grado = dict(grafo.degree())
    grado_ponderado = dict(grafo.degree(weight="weight"))
    centralidad = nx.degree_centrality(grafo)
    for _, _, datos in grafo.edges(data=True):
        datos["distancia"] = 1 / max(1, datos.get("weight", 1))
    intermediacion = nx.betweenness_centrality(grafo, weight="distancia")
    pagerank = nx.pagerank(grafo, weight="weight")
    frecuencias_nodos = frecuencias_nodos or {}
    sentimientos = sentimientos or {}

    nodos = pd.DataFrame([
        {
            "nodo": nodo,
            "tipo": tipo,
            "comunidad": comunidad_por_nodo.get(nodo, 0),
            "frecuencia": int(frecuencias_nodos.get(nodo, 0)),
            "sentimiento_medio": float(sentimientos.get(nodo, 0)),
            "grado": grado.get(nodo, 0),
            "grado_ponderado": grado_ponderado.get(nodo, 0),
            "centralidad_grado": centralidad.get(nodo, 0),
            "intermediacion": intermediacion.get(nodo, 0),
            "pagerank": pagerank.get(nodo, 0),
        }
        for nodo in grafo.nodes
    ]).sort_values(["pagerank", "frecuencia"], ascending=False).reset_index(drop=True)

    aristas = pd.DataFrame([
        {
            "origen": origen,
            "destino": destino,
            "peso": datos.get("weight", 1),
            "comunidad_origen": comunidad_por_nodo.get(origen, 0),
            "comunidad_destino": comunidad_por_nodo.get(destino, 0),
            "intra_comunidad": comunidad_por_nodo.get(origen) == comunidad_por_nodo.get(destino),
        }
        for origen, destino, datos in grafo.edges(data=True)
    ]).sort_values("peso", ascending=False).reset_index(drop=True)

    resumen = (
        nodos.groupby("comunidad", as_index=False)
        .agg(
            nodos=("nodo", "count"),
            frecuencia_total=("frecuencia", "sum"),
            sentimiento_medio=("sentimiento_medio", "mean"),
            grado_ponderado=("grado_ponderado", "sum"),
        )
    )
    principales = (
        nodos.sort_values(["comunidad", "pagerank"], ascending=[True, False])
        .groupby("comunidad")["nodo"]
        .apply(lambda valores: ", ".join(valores.head(8)))
        .rename("terminos_principales")
        .reset_index()
    )
    resumen = resumen.merge(principales, on="comunidad", how="left")
    return nodos, aristas, resumen.sort_values("nodos", ascending=False)


def red_palabras(adyacencia, segmentos, max_nodos=60, max_aristas=300):
    terminos = list(adyacencia.columns[1:max_nodos + 1])
    grafo = nx.Graph()
    grafo.add_nodes_from(terminos)
    candidatas = []
    for i, origen in enumerate(terminos):
        for j in range(i + 1, len(terminos)):
            peso = int(adyacencia.iloc[i, j + 1])
            if peso > 0:
                candidatas.append((origen, terminos[j], peso))
    for origen, destino, peso in sorted(
        candidatas, key=lambda valor: valor[2], reverse=True
    )[:max_aristas]:
        grafo.add_edge(origen, destino, weight=peso)

    frecuencias = Counter(" ".join(segmentos["tokens"]).split())
    sentimientos = {}
    for termino in terminos:
        seleccion = segmentos[
            segmentos.tokens.str.contains(rf"\b{re.escape(termino)}\b", na=False)
        ]
        sentimientos[termino] = (
            seleccion.puntaje_sentimiento.mean() if not seleccion.empty else 0
        )
    return analizar_grafo(grafo, frecuencias, sentimientos, "palabra")


def red_ngramas(segmentos, n=2, max_nodos=60, max_aristas=300):
    contador = Counter()
    ngramas_segmento = []
    for texto in segmentos["tokens"]:
        palabras = str(texto).split()
        lista = [" ".join(palabras[i:i+n]) for i in range(len(palabras) - n + 1)]
        contador.update(lista)
        ngramas_segmento.append(lista)
    seleccionados = {ngrama for ngrama, _ in contador.most_common(max_nodos)}
    pesos = Counter()
    sentimientos_acum = {ngrama: [] for ngrama in seleccionados}
    for lista, score in zip(ngramas_segmento, segmentos["puntaje_sentimiento"]):
        presentes = sorted(set(lista) & seleccionados)
        for ngrama in presentes:
            sentimientos_acum[ngrama].append(score)
        pesos.update(combinations(presentes, 2))

    grafo = nx.Graph()
    grafo.add_nodes_from(seleccionados)
    for (origen, destino), peso in pesos.most_common(max_aristas):
        grafo.add_edge(origen, destino, weight=peso)
    sentimientos = {
        ngrama: float(np.mean(valores)) if valores else 0
        for ngrama, valores in sentimientos_acum.items()
    }
    tipo = "bigrama" if n == 2 else "trigrama"
    return analizar_grafo(grafo, contador, sentimientos, tipo)


def figura_red(nodos, aristas, titulo, max_etiquetas=25):
    figura, eje = plt.subplots(figsize=(13, 9))
    eje.axis("off")
    if nodos.empty:
        eje.text(.5, .5, "Sin conexiones suficientes", ha="center", va="center")
        eje.set_title(titulo)
        return figura

    conectados = set(aristas["origen"]) | set(aristas["destino"])
    nodos_visibles = nodos[nodos["nodo"].isin(conectados)].nlargest(
        min(45, len(conectados)), "pagerank"
    )
    visibles = set(nodos_visibles["nodo"])
    aristas_visibles = aristas[
        aristas["origen"].isin(visibles) & aristas["destino"].isin(visibles)
    ]
    grafo = nx.Graph()
    for fila in nodos_visibles.itertuples(index=False):
        grafo.add_node(fila.nodo, comunidad=fila.comunidad, pagerank=fila.pagerank)
    for fila in aristas_visibles.itertuples(index=False):
        grafo.add_edge(fila.origen, fila.destino, weight=fila.peso)
    posicion = nx.spring_layout(
        grafo, seed=42, weight="weight",
        k=2.1 / math.sqrt(max(1, len(grafo))), iterations=250,
    )
    max_pagerank = max(nodos["pagerank"].max(), 1e-9)
    tamanos = [
        140 + 2100 * grafo.nodes[nodo]["pagerank"] / max_pagerank
        for nodo in grafo.nodes
    ]
    colores = [
        plt.cm.tab20((grafo.nodes[nodo]["comunidad"] - 1) % 20)
        for nodo in grafo.nodes
    ]
    max_peso = max((d["weight"] for _, _, d in grafo.edges(data=True)), default=1)
    anchos = [
        .25 + 3.3 * d["weight"] / max_peso
        for _, _, d in grafo.edges(data=True)
    ]
    nx.draw_networkx_edges(
        grafo, posicion, ax=eje, width=anchos, alpha=.22, edge_color="#536471"
    )
    nx.draw_networkx_nodes(
        grafo, posicion, ax=eje, node_size=tamanos, node_color=colores,
        edgecolors="white", linewidths=.8, alpha=.94,
    )
    etiquetas_nodos = set(
        nodos_visibles.nlargest(
            min(max_etiquetas, len(nodos_visibles)), "pagerank"
        )["nodo"]
    )
    nx.draw_networkx_labels(
        grafo, posicion,
        labels={nodo: nodo for nodo in etiquetas_nodos},
        ax=eje, font_size=7.5, font_color="#172B3A",
        bbox={"facecolor": "white", "edgecolor": "none", "alpha": .68, "pad": .15},
    )
    eje.set_title(
        f"{titulo}\nTamaño = PageRank | Color = comunidad | Grosor = coocurrencia",
        fontsize=14, color="#17365D",
    )
    figura.tight_layout()
    return figura


def nube_compacta(datos, etiqueta, frecuencia, titulo, top=40):
    figura, eje = plt.subplots(figsize=(12, 7))
    eje.axis("off")
    if datos.empty:
        eje.text(.5, .5, "sin datos", ha="center", va="center")
        return figura
    tabla = datos.groupby(etiqueta, as_index=False)[frecuencia].sum().nlargest(top, frecuencia)
    maximo = tabla[frecuencia].max()
    ocupados = []
    for indice, fila in tabla.reset_index(drop=True).iterrows():
        texto = str(fila[etiqueta])
        relativo = fila[frecuencia] / maximo
        tamano = (9 + 30 * relativo) if etiqueta == "termino" else (8 + 22 * relativo)
        limite = TextPath((0, 0), texto, size=tamano).get_extents()
        ancho = min(.72, limite.width / (12 * 72 * .88) + .012)
        alto = limite.height / (7 * 72 * .82) + .012
        ubicacion = None
        for paso in range(1000):
            angulo = paso * .52
            radio = .019 * math.sqrt(paso)
            x, y = .5 + radio * math.cos(angulo), .5 + .72 * radio * math.sin(angulo)
            caja = (x-ancho/2, y-alto/2, x+ancho/2, y+alto/2)
            if caja[0] < .02 or caja[2] > .98 or caja[1] < .04 or caja[3] > .94:
                continue
            if not any(not (caja[2] < o[0] or caja[0] > o[2] or caja[3] < o[1] or caja[1] > o[3]) for o in ocupados):
                ubicacion, ocupados = (x, y), ocupados + [caja]
                break
        if ubicacion:
            eje.text(*ubicacion, texto, fontsize=tamano, ha="center", va="center",
                     color=plt.cm.viridis(.18 + .74 * indice / max(1, len(tabla)-1)),
                     fontweight="bold" if relativo > .55 else "normal",
                     transform=eje.transAxes)
    eje.set_title(titulo)
    figura.tight_layout()
    return figura


def flor(frecuencias, datos, grupo="actor", top=20):
    terminos = frecuencias.groupby("termino").frecuencia.sum().nlargest(top).index
    grupos = sorted(datos[grupo].dropna().unique())
    figura, eje = plt.subplots(figsize=(11, 11), subplot_kw={"aspect": "equal"})
    paso = 360 / (len(terminos) + 1)
    maximo = max(1, frecuencias[frecuencias.termino.isin(terminos)].frecuencia.max())
    for radio in range(1, len(grupos) + 2):
        eje.add_artist(plt.Circle((0, 0), radio, fill=False, color="#dddddd"))
    for gi, nombre_grupo in enumerate(grupos, 1):
        subset = datos[datos[grupo] == nombre_grupo]
        contador = Counter(" ".join(subset.tokens).split())
        for ti, termino in enumerate(terminos):
            valor = contador[termino]
            if not valor:
                continue
            score = subset[subset.tokens.str.contains(rf"\b{re.escape(termino)}\b")].puntaje_sentimiento.mean()
            score = 0 if pd.isna(score) else score
            neutral = np.array([.72, .74, .76])
            objetivo = np.array([.13, .62, .32]) if score > 0 else np.array([.82, .18, .20])
            color = neutral*(1-min(1, abs(score))) + objetivo*min(1, abs(score))
            centro = 90 - ti * paso
            mitad = paso * .46 * valor / maximo
            eje.add_patch(Wedge((0, 0), gi, centro-mitad, centro+mitad, width=.82,
                                facecolor=color, edgecolor="white"))
    radio_texto = len(grupos) + .8
    for ti, termino in enumerate(terminos):
        angulo = math.radians(90 - ti * paso)
        eje.text(radio_texto*math.cos(angulo), radio_texto*math.sin(angulo),
                 termino, rotation=90-ti*paso, ha="center", va="center", fontsize=8)
    eje.set_title("Flor CRM: frecuencia y sentimiento")
    limite = radio_texto + 1.15
    eje.set_xlim(-limite, limite)
    eje.set_ylim(-limite, limite)
    eje.axis("off")
    return figura


def excel_bytes(tablas):
    salida = io.BytesIO()
    with pd.ExcelWriter(salida, engine="openpyxl") as escritor:
        for nombre, tabla in tablas.items():
            if tabla is None:
                continue
            if len(tabla.columns) == 0:
                tabla = pd.DataFrame({"estado": pd.Series(dtype="string")})
            tabla.to_excel(escritor, sheet_name=nombre[:31], index=False)
        for hoja in escritor.book.worksheets:
            hoja.freeze_panes = "A2"
            hoja.auto_filter.ref = hoja.dimensions
            hoja.sheet_view.showGridLines = False
            for celda in hoja[1]:
                celda.fill = PatternFill("solid", fgColor="17365D")
                celda.font = Font(color="FFFFFF", bold=True)
                celda.alignment = Alignment(horizontal="center")
            for columna in hoja.columns:
                letra = get_column_letter(columna[0].column)
                ancho = min(48, max(11, max(len(str(c.value or "")) for c in columna[:80]) + 2))
                hoja.column_dimensions[letra].width = ancho
                for celda in columna[1:]:
                    celda.alignment = Alignment(vertical="top", wrap_text=ancho > 30)
    return salida.getvalue()


def sqlite_bytes(tablas):
    with tempfile.TemporaryDirectory() as carpeta:
        ruta = Path(carpeta) / "crm_analizado.sqlite"
        conexion = sqlite3.connect(ruta)
        try:
            for nombre, tabla in tablas.items():
                if tabla is None:
                    continue
                exportar = tabla.copy()
                if len(exportar.columns) == 0:
                    exportar = pd.DataFrame({"estado": pd.Series(dtype="string")})
                exportar.to_sql(nombre or "tabla", conexion, index=False, if_exists="replace")
        finally:
            conexion.close()
        return ruta.read_bytes()


def tablas_analiticas_ngramas_matriz(ngramas, adyacencia, frecuencias, segmentos):
    """Convierte los resultados calculados en tablas listas para interpretación."""
    bigramas = ngramas[ngramas["n"] == 2].copy()
    trigramas = ngramas[ngramas["n"] == 3].copy()
    resumen_ngramas = (
        ngramas.groupby(["n", "ngrama"], as_index=False)
        .agg(
            frecuencia_total=("frecuencia", "sum"),
            casos=("caso_id", "nunique"),
            actores=("actor", "nunique"),
            fuentes=("tipo_fuente", "nunique"),
        )
        .sort_values(["n", "frecuencia_total"], ascending=[True, False])
    )
    ngramas_actor = (
        ngramas.groupby(["actor", "n", "ngrama"], as_index=False)
        .agg(frecuencia_total=("frecuencia", "sum"), casos=("caso_id", "nunique"))
        .sort_values(["actor", "n", "frecuencia_total"], ascending=[True, True, False])
    )
    ngramas_fuente = (
        ngramas.groupby(["tipo_fuente", "n", "ngrama"], as_index=False)
        .agg(frecuencia_total=("frecuencia", "sum"), casos=("caso_id", "nunique"))
        .sort_values(["tipo_fuente", "n", "frecuencia_total"],
                     ascending=[True, True, False])
    )

    terminos = list(adyacencia.columns[1:])
    aristas = []
    for i, origen in enumerate(terminos):
        for j in range(i + 1, len(terminos)):
            peso = int(adyacencia.iloc[i, j + 1])
            if peso > 0:
                aristas.append({
                    "origen": origen, "destino": terminos[j], "peso": peso,
                    "tipo": "coocurrencia", "dirigida": "no",
                })
    red_terminos = pd.DataFrame(aristas).sort_values(
        "peso", ascending=False
    ).reset_index(drop=True)

    tokens_sentimiento = []
    for fila in segmentos[["tokens", "puntaje_sentimiento", "actor", "tipo_fuente"]].itertuples(index=False):
        for termino in set(str(fila.tokens).split()):
            tokens_sentimiento.append({
                "termino": termino, "puntaje_sentimiento": fila.puntaje_sentimiento,
                "actor": fila.actor, "tipo_fuente": fila.tipo_fuente,
            })
    sentimiento_terminos = pd.DataFrame(tokens_sentimiento)
    if not sentimiento_terminos.empty:
        sentimiento_terminos = (
            sentimiento_terminos.groupby("termino", as_index=False)
            .agg(
                apariciones=("termino", "size"),
                sentimiento_medio=("puntaje_sentimiento", "mean"),
                actores=("actor", "nunique"),
                fuentes=("tipo_fuente", "nunique"),
            )
            .sort_values("apariciones", ascending=False)
        )

    return {
        "bigramas": bigramas.reset_index(drop=True),
        "trigramas": trigramas.reset_index(drop=True),
        "resumen_ngramas": resumen_ngramas.reset_index(drop=True),
        "ngramas_por_actor": ngramas_actor.reset_index(drop=True),
        "ngramas_por_fuente": ngramas_fuente.reset_index(drop=True),
        "red_conexiones": red_terminos,
        "matriz_adyacencia": adyacencia,
        "sentimiento_terminos": sentimiento_terminos.reset_index(drop=True),
        "frecuencias": frecuencias,
    }


def reporte_pdf_bytes(tablas, segmentos, frecuencias, ngramas, resumen, fuente):
    """Genera un informe ejecutivo multipágina listo para descargar."""
    salida = io.BytesIO()
    azul, turquesa, gris = "#17365D", "#2A9D8F", "#5B6573"

    def encabezado(figura, titulo, subtitulo=""):
        figura.text(.07, .955, titulo, fontsize=20, fontweight="bold", color=azul)
        if subtitulo:
            figura.text(.07, .925, subtitulo, fontsize=9, color=gris)
        figura.text(.93, .035, "Analizador CRM Arquitectura", ha="right",
                    fontsize=8, color="#7A8491")

    with PdfPages(salida) as pdf:
        # Portada y cifras principales
        fig = plt.figure(figsize=(8.27, 11.69), facecolor="white")
        fig.text(.08, .83, "REPORTE DE ANÁLISIS\nCUALITATIVO CRM",
                 fontsize=30, fontweight="bold", color=azul, linespacing=1.15)
        fig.text(.08, .77, "Arquitectura, discurso y percepción del usuario",
                 fontsize=14, color=turquesa)
        fig.text(.08, .72, f"Fuente: {Path(str(fuente)).name}", fontsize=9, color=gris)
        metricas = [
            ("Videos", segmentos.caso_id.nunique()),
            ("Registros de arquitecto", len(tablas.get("crm_arquitecto", []))),
            ("Registros de usuario", len(tablas.get("crm_usuario", []))),
            ("Segmentos analizados", len(segmentos)),
            ("Atributos codificados", len(tablas.get("atributos", []))),
            ("Objetivos codificados", len(tablas.get("objetivos", []))),
        ]
        for i, (nombre, valor) in enumerate(metricas):
            x = .08 + (i % 2) * .44
            y = .60 - (i // 2) * .14
            fig.text(x, y, f"{valor:,}", fontsize=26, fontweight="bold", color=azul)
            fig.text(x, y-.035, nombre, fontsize=10, color=gris)
        fig.text(.08, .12,
                 "El informe integra limpieza textual, normalización a minúsculas, "
                 "singularización, frecuencias, n-gramas, sentimiento, coocurrencias "
                 "y lectura comparativa por fuente.",
                 fontsize=10, color=gris, wrap=True)
        fig.text(.92, .04, "1", ha="right", fontsize=8, color=gris)
        pdf.savefig(fig); plt.close(fig)

        # Sentimiento y fuentes
        fig, ejes = plt.subplots(2, 1, figsize=(8.27, 11.69),
                                 gridspec_kw={"height_ratios": [1, 1.25]})
        encabezado(fig, "Sentimiento y composición de las fuentes",
                   "Distribución de segmentos y balance emocional del corpus")
        conteo = segmentos.sentimiento.value_counts().reindex(
            ["positivo", "neutral", "negativo"], fill_value=0
        )
        ejes[0].bar(conteo.index, conteo.values,
                    color=["#2A9D8F", "#AAB2BD", "#D95D5D"])
        ejes[0].set_title("Segmentos por sentimiento", loc="left", color=azul)
        ejes[0].spines[["top", "right"]].set_visible(False)
        for i, valor in enumerate(conteo.values):
            ejes[0].text(i, valor, f"{valor:,}", ha="center", va="bottom", fontsize=9)

        tabla_resumen = resumen.copy()
        tabla_resumen["sentimiento_medio"] = tabla_resumen["sentimiento_medio"].round(3)
        columnas = ["actor", "tipo_fuente", "segmentos", "palabras",
                    "positivos", "neutrales", "negativos"]
        ejes[1].axis("off")
        ejes[1].set_title("Resumen por actor y fuente", loc="left", color=azul, pad=14)
        tabla = ejes[1].table(
            cellText=tabla_resumen[columnas].astype(str).values,
            colLabels=["Actor", "Fuente", "Segmentos", "Palabras", "+", "0", "-"],
            loc="upper center", cellLoc="center",
            colWidths=[.12, .28, .12, .12, .08, .08, .08],
        )
        tabla.auto_set_font_size(False); tabla.set_fontsize(7); tabla.scale(1, 1.45)
        for (fila, _), celda in tabla.get_celld().items():
            if fila == 0:
                celda.set_facecolor(azul); celda.set_text_props(color="white", weight="bold")
            elif fila % 2 == 0:
                celda.set_facecolor("#EEF3F7")
            celda.set_edgecolor("white")
        fig.tight_layout(rect=[.06, .06, .94, .90])
        pdf.savefig(fig); plt.close(fig)

        # Frecuencias y n-gramas
        fig, ejes = plt.subplots(3, 1, figsize=(8.27, 11.69))
        encabezado(fig, "Patrones léxicos principales",
                   "Términos y expresiones normalizados después de la limpieza")
        conjuntos = [
            (frecuencias.groupby("termino").frecuencia.sum().nlargest(15),
             "Palabras más frecuentes", turquesa),
            (ngramas[ngramas.n == 2].groupby("ngrama").frecuencia.sum().nlargest(12),
             "Bigramas más frecuentes", "#457B9D"),
            (ngramas[ngramas.n == 3].groupby("ngrama").frecuencia.sum().nlargest(12),
             "Trigramas más frecuentes", "#8E6C9F"),
        ]
        for eje, (serie, titulo, color) in zip(ejes, conjuntos):
            serie = serie.sort_values()
            eje.barh(serie.index, serie.values, color=color)
            eje.set_title(titulo, loc="left", color=azul, fontsize=11)
            eje.tick_params(axis="y", labelsize=7)
            eje.tick_params(axis="x", labelsize=7)
            eje.spines[["top", "right", "left"]].set_visible(False)
            eje.grid(axis="x", alpha=.18)
        fig.tight_layout(rect=[.08, .06, .95, .90], h_pad=1.8)
        pdf.savefig(fig); plt.close(fig)

        # Objetivos y atributos
        fig, ejes = plt.subplots(2, 1, figsize=(8.27, 11.69))
        encabezado(fig, "Codificación arquitectónica",
                   "Objetivos discursivos y atributos físicos con mayor presencia")
        objetivos = tablas.get("objetivos", pd.DataFrame())
        atributos = tablas.get("atributos", pd.DataFrame())
        candidatos_obj = [c for c in objetivos.columns if "objetivo" in str(c).lower()
                          or "valor" in str(c).lower()]
        candidatos_atr = [c for c in atributos.columns if "valor" in str(c).lower()
                          or "atributo" in str(c).lower()]
        series = []
        for datos, candidatos, titulo, color in [
            (objetivos, candidatos_obj, "Objetivos más registrados", turquesa),
            (atributos, candidatos_atr, "Atributos más registrados", "#E09F3E"),
        ]:
            columna = candidatos[-1] if candidatos else (datos.columns[-1] if len(datos.columns) else None)
            if columna is None:
                serie = pd.Series(dtype=int)
            else:
                serie = datos[columna].dropna().astype(str)
                serie = serie[~serie.str.lower().isin(VACIOS)].value_counts().nlargest(15).sort_values()
            series.append((serie, titulo, color))
        for eje, (serie, titulo, color) in zip(ejes, series):
            if serie.empty:
                eje.text(.5, .5, "Sin datos disponibles", ha="center", va="center")
                eje.axis("off")
            else:
                eje.barh(serie.index, serie.values, color=color)
                eje.tick_params(axis="y", labelsize=7)
                eje.spines[["top", "right", "left"]].set_visible(False)
                eje.grid(axis="x", alpha=.18)
            eje.set_title(titulo, loc="left", color=azul, fontsize=11)
        fig.tight_layout(rect=[.08, .06, .95, .90], h_pad=2)
        pdf.savefig(fig); plt.close(fig)

        # Redes semánticas y comunidades
        for nombre, prefijo in [
            ("palabras", "red_palabras"),
            ("bigramas", "red_bigramas"),
            ("trigramas", "red_trigramas"),
        ]:
            nodos_red = tablas.get(f"{prefijo}_nodos", pd.DataFrame())
            aristas_red = tablas.get(f"{prefijo}_aristas", pd.DataFrame())
            fig = figura_red(
                nodos_red, aristas_red,
                f"Red de {nombre}: estructura y comunidades",
                max_etiquetas=22,
            )
            fig.set_size_inches(11.69, 8.27)
            pdf.savefig(fig); plt.close(fig)

        # Síntesis de comunidades
        fig, ejes = plt.subplots(3, 1, figsize=(8.27, 11.69))
        encabezado(
            fig, "Comunidades semánticas identificadas",
            "Los términos principales describen los núcleos temáticos de cada red",
        )
        for eje, (titulo, clave) in zip(ejes, [
            ("Comunidades de palabras", "comunidades_palabras"),
            ("Comunidades de bigramas", "comunidades_bigramas"),
            ("Comunidades de trigramas", "comunidades_trigramas"),
        ]):
            comunidad = tablas.get(clave, pd.DataFrame()).head(8)
            eje.axis("off")
            eje.set_title(titulo, loc="left", color=azul, fontsize=11)
            if comunidad.empty:
                eje.text(.5, .5, "Sin comunidades", ha="center", va="center")
                continue
            mostrar = comunidad[[
                "comunidad", "nodos", "frecuencia_total",
                "sentimiento_medio", "terminos_principales",
            ]].copy()
            mostrar["sentimiento_medio"] = mostrar["sentimiento_medio"].round(3)
            tabla_com = eje.table(
                cellText=mostrar.astype(str).values,
                colLabels=["Com.", "Nodos", "Frecuencia", "Sent.", "Núcleo temático"],
                loc="upper center", cellLoc="left",
                colWidths=[.07, .08, .12, .09, .58],
            )
            tabla_com.auto_set_font_size(False)
            tabla_com.set_fontsize(6.5)
            tabla_com.scale(1, 1.25)
            for (fila, _), celda in tabla_com.get_celld().items():
                if fila == 0:
                    celda.set_facecolor(azul)
                    celda.set_text_props(color="white", weight="bold")
                elif fila % 2 == 0:
                    celda.set_facecolor("#EEF3F7")
                celda.set_edgecolor("white")
        fig.tight_layout(rect=[.06, .06, .94, .90], h_pad=1.7)
        pdf.savefig(fig); plt.close(fig)

        # Flor analítica
        fig = flor(frecuencias, segmentos, "actor", 20)
        fig.set_size_inches(8.27, 11.0)
        fig.text(.06, .97, "Flor de frecuencia y sentimiento",
                 fontsize=18, fontweight="bold", color=azul)
        fig.text(.06, .94,
                 "El ancho representa frecuencia; el color transita entre carga "
                 "negativa, neutral y positiva.", fontsize=9, color=gris)
        fig.text(.94, .025, "5", ha="right", fontsize=8, color=gris)
        pdf.savefig(fig); plt.close(fig)

        # Metodología
        fig = plt.figure(figsize=(8.27, 11.69), facecolor="white")
        encabezado(fig, "Metodología y alcance")
        pasos = [
            ("1. Integración", "Unificación de CRM-Arquitecto, CRM-Usuario y catálogos CE, CF y CC."),
            ("2. Limpieza", "Eliminación de vacíos, NaN, meses, palabras funcionales y ruido textual."),
            ("3. Normalización", "Conversión a minúsculas, unificación de variantes y reducción de plurales."),
            ("4. Redes", "Construcción de redes de palabras, bigramas y trigramas mediante coocurrencias."),
            ("5. Comunidades", "Detección modular de núcleos temáticos y cálculo de PageRank, intermediación y grado."),
            ("6. Interpretación", "Comparación por actor, fuente, sentimiento, objetivos y atributos arquitectónicos."),
        ]
        y = .82
        for titulo, texto in pasos:
            fig.text(.09, y, titulo, fontsize=14, fontweight="bold", color=turquesa)
            fig.text(.09, y-.04, texto, fontsize=10, color=gris, wrap=True)
            y -= .115
        fig.text(.09, .075,
                 "Nota: el sentimiento se calcula mediante un léxico contextual "
                 "en español. Sus resultados apoyan la interpretación cualitativa "
                 "y no sustituyen la revisión experta del discurso.",
                 fontsize=9, color=gris, wrap=True)
        fig.text(.92, .04, "6", ha="right", fontsize=8, color=gris)
        pdf.savefig(fig, bbox_inches="tight"); plt.close(fig)

    salida.seek(0)
    return salida.getvalue()


st.set_page_config(page_title="Analizador CRM Arquitectura", page_icon="🏛️", layout="wide")
st.title("🏛️ Analizador CRM Arquitectura")
st.caption("Integra discurso del arquitecto, percepción del usuario, objetivos, atributos y catálogos.")

ruta_default = Path.home() / "Downloads" / "CRM ( 280526).xlsx"
with st.sidebar:
    st.header("Archivo CRM")
    modo = st.radio("Origen", ["Usar CRM de Descargas", "Cargar otro Excel"])
    archivo = None
    if modo == "Usar CRM de Descargas":
        ruta = Path(st.text_input("Ruta", str(ruta_default))).expanduser()
        if ruta.exists():
            st.success(ruta.name)
        else:
            st.error("No se encontró el archivo.")
    else:
        archivo = st.file_uploader("Excel CRM", type=["xlsx"])
        ruta = None
    extras = {
        singular(p.strip().lower())
        for p in st.text_area("Palabras adicionales a excluir", "").replace("\n", ",").split(",")
        if p.strip()
    }
    top = st.slider("Elementos en nubes", 10, 60, 35)

if ruta is not None and ruta.exists():
    bytes_excel, fuente = ruta.read_bytes(), str(ruta)
elif archivo is not None:
    bytes_excel, fuente = archivo.getvalue(), archivo.name
else:
    st.stop()

with st.spinner("Organizando y analizando la base CRM..."):
    tablas = extraer_crm(bytes_excel)
    segmentos, frecuencias, ngramas, adyacencia, resumen = analizar_fuentes(tablas["fuentes"], extras)
    red_pal_nodos, red_pal_aristas, red_pal_comunidades = red_palabras(
        adyacencia, segmentos
    )
    red_bi_nodos, red_bi_aristas, red_bi_comunidades = red_ngramas(
        segmentos, n=2
    )
    red_tri_nodos, red_tri_aristas, red_tri_comunidades = red_ngramas(
        segmentos, n=3
    )
    tablas.update({
        "segmentos_analizados": segmentos, "frecuencias": frecuencias,
        "ngramas": ngramas, "adyacencia_terminos": adyacencia,
        "resumen_fuentes": resumen,
        "red_palabras_nodos": red_pal_nodos,
        "red_palabras_aristas": red_pal_aristas,
        "comunidades_palabras": red_pal_comunidades,
        "red_bigramas_nodos": red_bi_nodos,
        "red_bigramas_aristas": red_bi_aristas,
        "comunidades_bigramas": red_bi_comunidades,
        "red_trigramas_nodos": red_tri_nodos,
        "red_trigramas_aristas": red_tri_aristas,
        "comunidades_trigramas": red_tri_comunidades,
    })

st.success(f"Fuente: {fuente}")
c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Videos", segmentos.caso_id.nunique())
c2.metric("Registros arquitecto", len(tablas["crm_arquitecto"]))
c3.metric("Usuarios", len(tablas["crm_usuario"]))
c4.metric("Segmentos", len(segmentos))
c5.metric("Atributos", len(tablas["atributos"]))

pestanas = st.tabs([
    "Base unificada", "Arquitecto", "Usuario", "Objetivos y atributos",
    "Palabras y n-gramas", "Sentimiento", "Matriz", "Redes y comunidades",
    "Flor", "Descargas",
])
with pestanas[0]:
    st.dataframe(segmentos, use_container_width=True, hide_index=True)
with pestanas[1]:
    st.dataframe(tablas["crm_arquitecto"], use_container_width=True, hide_index=True)
with pestanas[2]:
    st.dataframe(tablas["crm_usuario"], use_container_width=True, hide_index=True)
with pestanas[3]:
    izquierda, derecha = st.columns(2)
    izquierda.dataframe(tablas["objetivos"], use_container_width=True, hide_index=True)
    derecha.dataframe(tablas["atributos"], use_container_width=True, hide_index=True)
with pestanas[4]:
    a, b = st.columns(2)
    with a:
        fig = nube_compacta(frecuencias, "termino", "frecuencia", "Nube de palabras", top)
        st.pyplot(fig); plt.close(fig)
    with b:
        fig = nube_compacta(ngramas[ngramas.n == 2], "ngrama", "frecuencia", "Nube de bigramas", top)
        st.pyplot(fig); plt.close(fig)
    fig = nube_compacta(ngramas[ngramas.n == 3], "ngrama", "frecuencia", "Nube de trigramas", top)
    st.pyplot(fig); plt.close(fig)
    st.dataframe(ngramas, use_container_width=True, hide_index=True)
with pestanas[5]:
    st.dataframe(resumen, use_container_width=True, hide_index=True)
    st.bar_chart(segmentos.sentimiento.value_counts())
with pestanas[6]:
    st.dataframe(adyacencia, use_container_width=True, hide_index=True)
with pestanas[7]:
    tipo_red = st.radio(
        "Red que se desea explorar",
        ["Palabras", "Bigramas", "Trigramas"],
        horizontal=True,
    )
    redes = {
        "Palabras": (red_pal_nodos, red_pal_aristas, red_pal_comunidades),
        "Bigramas": (red_bi_nodos, red_bi_aristas, red_bi_comunidades),
        "Trigramas": (red_tri_nodos, red_tri_aristas, red_tri_comunidades),
    }
    nodos_red, aristas_red, comunidades_red = redes[tipo_red]
    r1, r2, r3, r4 = st.columns(4)
    r1.metric("Nodos", len(nodos_red))
    r2.metric("Conexiones", len(aristas_red))
    r3.metric("Comunidades", nodos_red["comunidad"].nunique())
    r4.metric(
        "Densidad",
        f"{2*len(aristas_red)/(len(nodos_red)*(len(nodos_red)-1)):.3f}"
        if len(nodos_red) > 1 else "0",
    )
    fig = figura_red(
        nodos_red, aristas_red, f"Red de {tipo_red.lower()} y comunidades"
    )
    st.pyplot(fig, use_container_width=True)
    plt.close(fig)
    izquierda, derecha = st.columns(2)
    izquierda.subheader("Comunidades identificadas")
    izquierda.dataframe(comunidades_red, use_container_width=True, hide_index=True)
    derecha.subheader("Nodos centrales")
    derecha.dataframe(
        nodos_red.head(30), use_container_width=True, hide_index=True
    )
    st.subheader("Conexiones principales")
    st.dataframe(aristas_red.head(200), use_container_width=True, hide_index=True)
with pestanas[8]:
    agrupacion = st.radio("Anillos", ["actor", "tipo_fuente"], horizontal=True)
    fig = flor(frecuencias, segmentos, agrupacion, min(24, top))
    st.pyplot(fig)
    buffer = io.BytesIO()
    fig.savefig(buffer, format="pdf", bbox_inches="tight")
    st.download_button("Descargar flor PDF", buffer.getvalue(), "flor_crm.pdf", "application/pdf")
    plt.close(fig)
with pestanas[9]:
    pdf_reporte = reporte_pdf_bytes(
        tablas, segmentos, frecuencias, ngramas, resumen, fuente
    )
    st.download_button(
        "Descargar reporte completo en PDF",
        pdf_reporte,
        "reporte_analisis_cualitativo_crm.pdf",
        "application/pdf",
    )
    tablas_ngramas_matriz = tablas_analiticas_ngramas_matriz(
        ngramas, adyacencia, frecuencias, segmentos
    )
    tablas_ngramas_matriz.update({
        "red_pal_nodos": red_pal_nodos,
        "red_pal_aristas": red_pal_aristas,
        "comunidades_pal": red_pal_comunidades,
        "red_bigr_nodos": red_bi_nodos,
        "red_bigr_aristas": red_bi_aristas,
        "comunidades_bigr": red_bi_comunidades,
        "red_trigr_nodos": red_tri_nodos,
        "red_trigr_aristas": red_tri_aristas,
        "comunidades_trigr": red_tri_comunidades,
    })
    st.download_button(
        "Descargar n-gramas, matriz, redes y comunidades en Excel",
        excel_bytes(tablas_ngramas_matriz),
        "ngramas_y_matriz_adyacencia_crm.xlsx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    st.download_button(
        "Descargar Excel CRM organizado",
        excel_bytes(tablas),
        "crm_organizado_analizado.xlsx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    st.download_button(
        "Descargar SQLite CRM",
        sqlite_bytes(tablas),
        "crm_organizado_analizado.sqlite",
        "application/x-sqlite3",
    )
