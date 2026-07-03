#!/usr/bin/env python3
from __future__ import annotations

import io
import importlib.util
import math
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import unicodedata
import zipfile
from collections import Counter
from datetime import datetime
from hashlib import sha256
from itertools import combinations
from pathlib import Path
from xml.etree import ElementTree as ET


def instalar_dependencias():
    paquetes = {
        "streamlit": "streamlit>=1.40",
        "pandas": "pandas>=2.1",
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


def iniciar_streamlit_si_hace_falta():
    try:
        from streamlit.runtime.scriptrunner import get_script_run_ctx
        contexto = get_script_run_ctx()
    except Exception:
        contexto = None
    if contexto is None and __name__ == "__main__":
        raise SystemExit(
            subprocess.call([
                sys.executable,
                "-m",
                "streamlit",
                "run",
                os.path.abspath(__file__),
            ])
        )


if __name__ == "__main__":
    instalar_dependencias()
    iniciar_streamlit_si_hace_falta()

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import networkx as nx
import pandas as pd
import streamlit as st


NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
VACIOS = {"", "nan", "none", "null", "na", "n/a", "<na>"}
STOPWORDS = {
    "que", "como", "para", "pero", "porque", "esta", "este", "esto", "esa",
    "ese", "una", "uno", "unos", "unas", "del", "las", "los", "con", "sin",
    "por", "entre", "desde", "hasta", "sobre", "muy", "mas", "más", "tambien",
    "también", "cuando", "donde", "todo", "toda", "todos", "todas", "hay",
    "fue", "son", "era", "ser", "tiene", "tienen", "tener", "hace", "hacer",
    "aqui", "aquí", "ahi", "ahí", "puede", "pueden", "pues", "solo", "cada",
    "mismo", "misma", "esto", "estos", "estas", "de", "la", "el", "lo", "al",
    "se", "su", "sus", "mi", "mis", "tu", "tus", "en", "y", "o", "u", "e",
}
POSITIVAS = {
    "bueno", "buena", "mejor", "positivo", "claro", "util", "fuerte",
    "eficiente", "seguro", "segura", "adecuado", "adecuada", "importante",
    "necesario", "necesaria", "oportuno", "oportuna", "exitoso", "exitosa",
}
NEGATIVAS = {
    "malo", "mala", "problema", "riesgo", "violencia", "discriminacion",
    "discriminación", "dificil", "difícil", "error", "falla", "conflicto",
    "inseguridad", "miedo", "queja", "exclusion", "exclusión",
}
SINGULARES = {
    "mujeres": "mujer",
    "hombres": "hombre",
    "personas": "persona",
    "derechos": "derecho",
    "violencias": "violencia",
    "acciones": "accion",
    "medidas": "medida",
    "grupos": "grupo",
    "documentos": "documento",
    "archivos": "archivo",
    "datos": "dato",
    "temas": "tema",
    "conceptos": "concepto",
    "segmentos": "segmento",
    "tablas": "tabla",
    "carpetas": "carpeta",
    "delitos": "delito",
    "colonias": "colonia",
}


def limpiar(valor) -> str:
    if valor is None:
        return ""
    texto = unicodedata.normalize("NFC", str(valor)).replace("\xa0", " ")
    texto = re.sub(r"\s+", " ", texto)
    texto = texto.strip()
    return "" if texto.lower() in VACIOS else texto


def sin_acentos(texto: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", texto)
        if not unicodedata.combining(c)
    )


def singular(palabra: str) -> str:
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


def normalizar_termino(palabra: str) -> str:
    palabra = sin_acentos(limpiar(palabra).lower())
    palabra = re.sub(r"[^a-zñ]", "", palabra)
    return singular(palabra)


def tokenizar(texto: str, extras: set[str] | None = None) -> list[str]:
    extras = extras or set()
    bruto = sin_acentos(limpiar(texto).lower())
    bruto = re.sub(r"[^a-zñ\s]", " ", bruto)
    tokens = []
    for palabra in bruto.split():
        canonica = normalizar_termino(palabra)
        if len(canonica) >= 3 and canonica not in STOPWORDS and canonica not in extras:
            tokens.append(canonica)
    return tokens


def parsear_exclusiones(texto: str) -> set[str]:
    exclusiones = set()
    for item in re.split(r"[,;\n]+", texto or ""):
        termino = normalizar_termino(item)
        if termino:
            exclusiones.add(termino)
    return exclusiones


def sentimiento(texto: str) -> tuple[str, float]:
    tokens = tokenizar(texto)
    pos = sum(t in POSITIVAS for t in tokens)
    neg = sum(t in NEGATIVAS for t in tokens)
    score = (pos - neg) / max(1, pos + neg)
    if score > 0.15:
        return "positivo", score
    if score < -0.15:
        return "negativo", score
    return "neutral", score


def ngramas(tokens: list[str], n: int) -> list[str]:
    return [" ".join(tokens[i:i + n]) for i in range(max(0, len(tokens) - n + 1))]


def iter_texto_parrafo(parrafo) -> str:
    partes = []
    for nodo in parrafo.findall(".//w:t", NS):
        if nodo.text:
            partes.append(nodo.text)
    return limpiar("".join(partes))


def estilo_parrafo(parrafo) -> str:
    estilo = parrafo.find(".//w:pStyle", NS)
    if estilo is None:
        return ""
    return estilo.attrib.get(f"{{{NS['w']}}}val", "")


def extraer_docx(datos: bytes) -> dict[str, pd.DataFrame]:
    with zipfile.ZipFile(io.BytesIO(datos)) as zf:
        xml = zf.read("word/document.xml")
    raiz = ET.fromstring(xml)
    cuerpo = raiz.find("w:body", NS)

    parrafos, tablas, celdas = [], [], []
    seccion = "inicio"
    orden_parrafo = 0
    orden_tabla = 0

    for elemento in list(cuerpo):
        if elemento.tag == f"{{{NS['w']}}}p":
            texto = iter_texto_parrafo(elemento)
            if not texto:
                continue
            orden_parrafo += 1
            estilo = estilo_parrafo(elemento)
            es_titulo = bool(re.search(r"(heading|titulo|title|encabezado)", estilo, re.I))
            if es_titulo or (len(texto) <= 90 and texto.isupper()):
                seccion = texto
            parrafos.append({
                "paragraph_id": f"p{orden_parrafo:05d}",
                "orden": orden_parrafo,
                "seccion": seccion,
                "estilo": estilo,
                "texto": texto,
                "es_titulo": int(es_titulo),
                "caracteres": len(texto),
            })

        if elemento.tag == f"{{{NS['w']}}}tbl":
            orden_tabla += 1
            table_id = f"tbl{orden_tabla:04d}"
            tablas.append({"table_id": table_id, "orden": orden_tabla, "seccion": seccion})
            for r_idx, fila in enumerate(elemento.findall(".//w:tr", NS), 1):
                for c_idx, celda in enumerate(fila.findall("./w:tc", NS), 1):
                    texto = " ".join(
                        iter_texto_parrafo(p) for p in celda.findall(".//w:p", NS)
                    )
                    texto = limpiar(texto)
                    if texto:
                        celdas.append({
                            "table_id": table_id,
                            "fila": r_idx,
                            "columna": c_idx,
                            "seccion": seccion,
                            "texto": texto,
                        })

    return {
        "paragraphs": pd.DataFrame(parrafos),
        "tables": pd.DataFrame(tablas),
        "table_cells": pd.DataFrame(celdas),
    }


def crear_segmentos(parrafos: pd.DataFrame, celdas: pd.DataFrame, max_chars: int = 900) -> pd.DataFrame:
    registros = []

    def agregar(origen_id: str, origen_tipo: str, seccion: str, texto: str):
        texto = limpiar(texto)
        if not texto:
            return
        partes = re.split(r"(?<=[.!?])\s+", texto)
        buffer = ""
        parte = 1
        for frase in partes:
            if len(buffer) + len(frase) + 1 <= max_chars:
                buffer = limpiar(f"{buffer} {frase}")
            else:
                if buffer:
                    registros.append({
                        "segment_id": f"s{len(registros)+1:06d}",
                        "origen_id": origen_id,
                        "origen_tipo": origen_tipo,
                        "parte": parte,
                        "seccion": seccion,
                        "texto": buffer,
                    })
                    parte += 1
                buffer = frase
        if buffer:
            registros.append({
                "segment_id": f"s{len(registros)+1:06d}",
                "origen_id": origen_id,
                "origen_tipo": origen_tipo,
                "parte": parte,
                "seccion": seccion,
                "texto": buffer,
            })

    for fila in parrafos.itertuples(index=False):
        agregar(fila.paragraph_id, "parrafo", fila.seccion, fila.texto)

    for fila in celdas.itertuples(index=False):
        origen = f"{fila.table_id}:r{fila.fila}c{fila.columna}"
        agregar(origen, "celda_tabla", fila.seccion, fila.texto)

    return pd.DataFrame(registros)


def tabla_ngrams(datos: pd.DataFrame, n: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    registros = []
    for fila in datos.itertuples(index=False):
        lista = ngramas(str(fila.tokens).split(), n)
        for item, frecuencia in Counter(lista).items():
            registros.append({
                "segment_id": fila.segment_id,
                "seccion": fila.seccion,
                "n": n,
                "ngrama": item,
                "frecuencia": frecuencia,
                "sentimiento": fila.sentimiento,
                "puntaje_sentimiento": fila.puntaje_sentimiento,
            })
    detalle = pd.DataFrame(registros)
    if detalle.empty:
        resumen = pd.DataFrame(columns=[
            "n", "ngrama", "frecuencia", "segmentos", "secciones", "sentimiento_medio"
        ])
    else:
        resumen = (
            detalle.groupby(["n", "ngrama"], as_index=False)
            .agg(
                frecuencia=("frecuencia", "sum"),
                segmentos=("segment_id", "nunique"),
                secciones=("seccion", "nunique"),
                sentimiento_medio=("puntaje_sentimiento", "mean"),
            )
            .sort_values("frecuencia", ascending=False)
        )
    return detalle, resumen


def coocurrencias_items(datos: pd.DataFrame, columna_items: str, item_col: str = "item") -> pd.DataFrame:
    cooc = Counter()
    for items in datos[columna_items]:
        presentes = sorted(set(items))
        cooc.update(combinations(presentes, 2))
    if not cooc:
        return pd.DataFrame(columns=["origen", "destino", "peso"])
    return pd.DataFrame([
        {"origen": a, "destino": b, "peso": peso}
        for (a, b), peso in cooc.items()
    ]).sort_values("peso", ascending=False).reset_index(drop=True)


def analizar_red(aristas: pd.DataFrame, frecuencias: pd.DataFrame, etiqueta: str) -> dict[str, pd.DataFrame]:
    columnas_nodos = [
        "nodo", "tipo", "comunidad", "frecuencia", "segmentos",
        "sentimiento_medio", "grado", "grado_ponderado", "pagerank", "intermediacion",
    ]
    def vacia():
        return {
            f"network_{etiqueta}_nodes": pd.DataFrame(columns=columnas_nodos),
            f"network_{etiqueta}_edges": pd.DataFrame(columns=[
                "origen", "destino", "peso", "comunidad_origen",
                "comunidad_destino", "intra_comunidad",
            ]),
            f"network_{etiqueta}_communities": pd.DataFrame(columns=[
                "comunidad", "nodos", "frecuencia_total", "sentimiento_medio",
                "grado_ponderado", "terminos_principales",
            ]),
        }

    if aristas.empty:
        return vacia()

    g = nx.Graph()
    for fila in aristas.itertuples(index=False):
        if fila.peso > 0:
            g.add_edge(fila.origen, fila.destino, weight=int(fila.peso))
    if g.number_of_nodes() == 0:
        return vacia()

    comunidades = list(nx.community.greedy_modularity_communities(g, weight="weight"))
    comunidad_por_nodo = {}
    for numero, comunidad in enumerate(sorted(comunidades, key=len, reverse=True), 1):
        for nodo in comunidad:
            comunidad_por_nodo[nodo] = numero

    freq_col = "frecuencia" if "frecuencia" in frecuencias.columns else None
    item_col = "termino" if "termino" in frecuencias.columns else "ngrama"
    frecuencia_map = dict(zip(frecuencias[item_col], frecuencias[freq_col])) if freq_col and item_col in frecuencias.columns else {}
    segmentos_map = dict(zip(frecuencias[item_col], frecuencias.get("segmentos", pd.Series(dtype=int)))) if item_col in frecuencias.columns and "segmentos" in frecuencias.columns else {}
    sentimiento_map = dict(zip(frecuencias[item_col], frecuencias.get("sentimiento_medio", pd.Series(dtype=float)))) if item_col in frecuencias.columns and "sentimiento_medio" in frecuencias.columns else {}

    for _, _, data in g.edges(data=True):
        data["distancia"] = 1 / max(1, data.get("weight", 1))
    pagerank = calcular_pagerank_ponderado(g)
    intermediacion = nx.betweenness_centrality(g, weight="distancia")
    grado = dict(g.degree())
    grado_ponderado = dict(g.degree(weight="weight"))

    nodos = pd.DataFrame([
        {
            "nodo": nodo,
            "tipo": etiqueta,
            "comunidad": comunidad_por_nodo.get(nodo, 0),
            "frecuencia": int(frecuencia_map.get(nodo, 0)),
            "segmentos": int(segmentos_map.get(nodo, 0)),
            "sentimiento_medio": float(sentimiento_map.get(nodo, 0) or 0),
            "grado": grado.get(nodo, 0),
            "grado_ponderado": grado_ponderado.get(nodo, 0),
            "pagerank": pagerank.get(nodo, 0),
            "intermediacion": intermediacion.get(nodo, 0),
        }
        for nodo in g.nodes
    ]).sort_values(["pagerank", "frecuencia"], ascending=False).reset_index(drop=True)

    aristas_out = pd.DataFrame([
        {
            "origen": origen,
            "destino": destino,
            "peso": data.get("weight", 1),
            "comunidad_origen": comunidad_por_nodo.get(origen, 0),
            "comunidad_destino": comunidad_por_nodo.get(destino, 0),
            "intra_comunidad": comunidad_por_nodo.get(origen) == comunidad_por_nodo.get(destino),
        }
        for origen, destino, data in g.edges(data=True)
    ]).sort_values("peso", ascending=False).reset_index(drop=True)

    comunidades_df = (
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
        .apply(lambda valores: ", ".join(valores.head(10)))
        .rename("terminos_principales")
        .reset_index()
    )
    comunidades_df = (
        comunidades_df.merge(principales, on="comunidad", how="left")
        .sort_values(["nodos", "frecuencia_total"], ascending=False)
        .reset_index(drop=True)
    )

    return {
        f"network_{etiqueta}_nodes": nodos,
        f"network_{etiqueta}_edges": aristas_out,
        f"network_{etiqueta}_communities": comunidades_df,
    }


def calcular_pagerank_ponderado(
    g: nx.Graph,
    alpha: float = 0.85,
    max_iter: int = 100,
    tol: float = 1.0e-8,
) -> dict[str, float]:
    """PageRank ponderado sin SciPy para despliegues ligeros en Streamlit Cloud."""
    nodos = list(g.nodes)
    n = len(nodos)
    if n == 0:
        return {}
    if n == 1:
        return {nodos[0]: 1.0}

    pr = {nodo: 1.0 / n for nodo in nodos}
    pesos_salida = {
        nodo: sum(max(0.0, float(data.get("weight", 1))) for _, _, data in g.edges(nodo, data=True))
        for nodo in nodos
    }

    for _ in range(max_iter):
        anterior = pr
        base = (1.0 - alpha) / n
        pr = {nodo: base for nodo in nodos}
        masa_colgante = alpha * sum(
            anterior[nodo] for nodo in nodos if pesos_salida.get(nodo, 0.0) <= 0.0
        ) / n

        for origen in nodos:
            total = pesos_salida.get(origen, 0.0)
            if total <= 0.0:
                continue
            for destino, data in g[origen].items():
                peso = max(0.0, float(data.get("weight", 1)))
                pr[destino] += alpha * anterior[origen] * peso / total

        if masa_colgante:
            for nodo in nodos:
                pr[nodo] += masa_colgante

        if sum(abs(pr[nodo] - anterior[nodo]) for nodo in nodos) < tol:
            break

    total = sum(pr.values()) or 1.0
    return {nodo: valor / total for nodo, valor in pr.items()}


def analizar_segmentos(
    segmentos: pd.DataFrame,
    min_df: int,
    max_df_ratio: float,
    exclusiones_usuario: set[str] | None = None,
) -> dict[str, pd.DataFrame]:
    exclusiones_usuario = exclusiones_usuario or set()
    datos = segmentos.copy()
    datos["texto_limpio"] = datos["texto"].map(limpiar)
    datos = datos[datos["texto_limpio"] != ""].reset_index(drop=True)
    datos["tokens_lista"] = datos["texto_limpio"].map(
        lambda texto: tokenizar(texto, extras=exclusiones_usuario)
    )

    df_counter = Counter()
    for tokens in datos["tokens_lista"]:
        df_counter.update(set(tokens))
    total_docs = max(1, len(datos))
    vocabulario = pd.DataFrame([
        {
            "termino": termino,
            "document_frequency": df,
            "df_ratio": df / total_docs,
            "exclusion_manual": int(termino in exclusiones_usuario),
            "incluido": int(
                df >= min_df
                and df / total_docs <= max_df_ratio
                and termino not in exclusiones_usuario
            ),
        }
        for termino, df in df_counter.items()
    ]).sort_values(["incluido", "document_frequency"], ascending=[False, False])
    permitidos = set(vocabulario[vocabulario["incluido"] == 1]["termino"])

    datos["tokens"] = datos["tokens_lista"].map(
        lambda xs: " ".join(t for t in xs if t in permitidos)
    )
    sent = datos["texto_limpio"].map(sentimiento)
    datos["sentimiento"] = sent.map(lambda x: x[0])
    datos["puntaje_sentimiento"] = sent.map(lambda x: x[1])
    datos = datos.drop(columns=["tokens_lista"])

    terminos = []
    for fila in datos.itertuples(index=False):
        for termino, frecuencia in Counter(str(fila.tokens).split()).items():
            terminos.append({
                "segment_id": fila.segment_id,
                "seccion": fila.seccion,
                "termino": termino,
                "frecuencia": frecuencia,
                "sentimiento": fila.sentimiento,
                "puntaje_sentimiento": fila.puntaje_sentimiento,
            })
    terminos = pd.DataFrame(terminos)

    frec = (
        terminos.groupby("termino", as_index=False)
        .agg(
            frecuencia=("frecuencia", "sum"),
            segmentos=("segment_id", "nunique"),
            secciones=("seccion", "nunique"),
            sentimiento_medio=("puntaje_sentimiento", "mean"),
        )
        .sort_values("frecuencia", ascending=False)
        if not terminos.empty else pd.DataFrame()
    )

    datos["token_items"] = datos["tokens"].map(lambda texto: str(texto).split())
    datos["bigram_items"] = datos["token_items"].map(lambda xs: ngramas(xs, 2))
    datos["trigram_items"] = datos["token_items"].map(lambda xs: ngramas(xs, 3))

    bigram_detalle, bigramas = tabla_ngrams(datos, 2)
    trigram_detalle, trigramas = tabla_ngrams(datos, 3)
    segment_ngrams = pd.concat([bigram_detalle, trigram_detalle], ignore_index=True)
    ngram_frequencies = pd.concat([bigramas, trigramas], ignore_index=True)

    cooc_df = coocurrencias_items(datos, "token_items")
    bigram_cooc = coocurrencias_items(datos, "bigram_items")
    trigram_cooc = coocurrencias_items(datos, "trigram_items")

    term_network = analizar_red(cooc_df, frec, "terminos")
    bigram_network = analizar_red(bigram_cooc, bigramas, "bigramas")
    trigram_network = analizar_red(trigram_cooc, trigramas, "trigramas")

    datos = datos.drop(columns=["token_items", "bigram_items", "trigram_items"])

    return {
        "segments": datos,
        "vocabulary": vocabulario,
        "segment_terms": terminos,
        "term_frequencies": frec,
        "segment_ngrams": segment_ngrams,
        "bigrams": bigramas,
        "trigrams": trigramas,
        "ngram_frequencies": ngram_frequencies,
        "cooccurrences": cooc_df,
        "bigram_cooccurrences": bigram_cooc,
        "trigram_cooccurrences": trigram_cooc,
        **term_network,
        **bigram_network,
        **trigram_network,
    }


def construir_grafo_conocimiento(tablas: dict[str, pd.DataFrame], analisis: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    nodos, aristas = [], []

    def node(node_id: str, label: str, tipo: str, **attrs):
        if node_id and label:
            nodos.append({"id": node_id, "label": label, "tipo": tipo, **attrs})

    def edge(source: str, target: str, relacion: str, peso: int = 1):
        if source and target:
            aristas.append({"source": source, "target": target, "relacion": relacion, "peso": peso})

    node("documento:actual", "Documento cargado", "documento")

    for fila in tablas["paragraphs"].itertuples(index=False):
        p_id = f"parrafo:{fila.paragraph_id}"
        node(p_id, fila.paragraph_id, "parrafo", orden=fila.orden)
        edge("documento:actual", p_id, "contiene")
        if fila.seccion:
            s_id = f"seccion:{normalizar_termino(fila.seccion)[:80]}"
            node(s_id, fila.seccion, "seccion")
            edge(p_id, s_id, "pertenece_a")

    for fila in analisis["segments"].itertuples(index=False):
        seg_id = f"segmento:{fila.segment_id}"
        node(seg_id, fila.segment_id, "segmento", sentimiento=fila.sentimiento)
        edge(f"{fila.origen_tipo}:{fila.origen_id}", seg_id, "genera_segmento")
        sent_id = f"sentimiento:{fila.sentimiento}"
        node(sent_id, fila.sentimiento, "sentimiento")
        edge(seg_id, sent_id, "tiene_sentimiento")

        for termino in set(str(fila.tokens).split()):
            t_id = f"termino:{termino}"
            node(t_id, termino, "termino")
            edge(seg_id, t_id, "menciona")

    for fila in analisis["segment_ngrams"].itertuples(index=False):
        seg_id = f"segmento:{fila.segment_id}"
        tipo = "bigrama" if int(fila.n) == 2 else "trigrama"
        ng_id = f"{tipo}:{fila.ngrama}"
        node(ng_id, fila.ngrama, tipo)
        edge(seg_id, ng_id, f"menciona_{tipo}", int(fila.frecuencia))

    for fila in analisis["cooccurrences"].head(1000).itertuples(index=False):
        edge(f"termino:{fila.origen}", f"termino:{fila.destino}", "coocurre_con", int(fila.peso))
    for fila in analisis["bigram_cooccurrences"].head(1000).itertuples(index=False):
        edge(f"bigrama:{fila.origen}", f"bigrama:{fila.destino}", "coocurre_bigrama", int(fila.peso))
    for fila in analisis["trigram_cooccurrences"].head(1000).itertuples(index=False):
        edge(f"trigrama:{fila.origen}", f"trigrama:{fila.destino}", "coocurre_trigrama", int(fila.peso))

    nodos_df = pd.DataFrame(nodos).drop_duplicates("id") if nodos else pd.DataFrame()
    aristas_df = pd.DataFrame(aristas)
    if not aristas_df.empty:
        aristas_df = (
            aristas_df.groupby(["source", "target", "relacion"], as_index=False)
            .agg(peso=("peso", "sum"))
            .sort_values("peso", ascending=False)
        )

    metricas = calcular_metricas_grafo(nodos_df, aristas_df)
    return {"kg_nodes": nodos_df, "kg_edges": aristas_df, "kg_metrics": metricas}


def calcular_metricas_grafo(nodos: pd.DataFrame, aristas: pd.DataFrame) -> pd.DataFrame:
    if nodos.empty or aristas.empty:
        return pd.DataFrame()
    g = nx.Graph()
    for fila in nodos.itertuples(index=False):
        g.add_node(fila.id, label=fila.label, tipo=fila.tipo)
    for fila in aristas.itertuples(index=False):
        g.add_edge(fila.source, fila.target, weight=fila.peso, relacion=fila.relacion)
    pr = calcular_pagerank_ponderado(g) if g.number_of_nodes() else {}
    grado = dict(g.degree(weight="weight"))
    return pd.DataFrame([
        {
            "id": nodo,
            "label": g.nodes[nodo].get("label", nodo),
            "tipo": g.nodes[nodo].get("tipo", ""),
            "grado_ponderado": grado.get(nodo, 0),
            "pagerank": pr.get(nodo, 0),
        }
        for nodo in g.nodes
    ]).sort_values(["pagerank", "grado_ponderado"], ascending=False)


def guardar_sqlite(tablas: dict[str, pd.DataFrame]) -> bytes:
    salida = io.BytesIO()
    with tempfile.NamedTemporaryFile(suffix=".sqlite") as tmp:
        con = sqlite3.connect(tmp.name)
        try:
            for nombre, tabla in tablas.items():
                exportar = tabla.copy() if tabla is not None else pd.DataFrame()
                if exportar.empty and len(exportar.columns) == 0:
                    exportar = pd.DataFrame({"estado": pd.Series(dtype="string")})
                exportar.to_sql(nombre, con, index=False, if_exists="replace")
            con.execute("CREATE INDEX IF NOT EXISTS idx_segments_id ON segments(segment_id)")
            con.commit()
        finally:
            con.close()
        salida.write(Path(tmp.name).read_bytes())
    return salida.getvalue()


def fig_barras_frecuencia(frecuencias: pd.DataFrame, top: int = 25):
    fig, ax = plt.subplots(figsize=(10, 7))
    if frecuencias.empty:
        ax.text(.5, .5, "Sin términos después del filtro", ha="center", va="center")
        ax.axis("off")
        return fig
    datos = frecuencias.nlargest(top, "frecuencia").sort_values("frecuencia")
    ax.barh(datos["termino"], datos["frecuencia"], color="#2a9d8f")
    ax.set_title("Términos principales")
    ax.grid(axis="x", alpha=.2)
    ax.spines[["top", "right", "left"]].set_visible(False)
    fig.tight_layout()
    return fig


def fig_nube(datos: pd.DataFrame, etiqueta: str, frecuencia: str, titulo: str, top: int = 55):
    fig, ax = plt.subplots(figsize=(11, 7))
    ax.axis("off")
    if datos.empty or etiqueta not in datos.columns or frecuencia not in datos.columns:
        ax.text(.5, .5, "Sin datos para nube", ha="center", va="center")
        ax.set_title(titulo)
        return fig
    tabla = datos[[etiqueta, frecuencia]].dropna().copy()
    tabla[etiqueta] = tabla[etiqueta].astype(str)
    tabla = (
        tabla.groupby(etiqueta, as_index=False)[frecuencia].sum()
        .nlargest(top, frecuencia)
        .reset_index(drop=True)
    )
    if tabla.empty:
        ax.text(.5, .5, "Sin datos para nube", ha="center", va="center")
        return fig
    maximo = max(1, tabla[frecuencia].max())
    ocupados = []
    for indice, fila in tabla.iterrows():
        texto = str(fila[etiqueta])
        relativo = fila[frecuencia] / maximo
        tamano = 9 + 32 * relativo
        ancho = min(.82, max(.04, len(texto) * tamano / 900))
        alto = tamano / 280
        ubicacion = None
        for paso in range(1200):
            angulo = paso * .55
            radio = .018 * math.sqrt(paso)
            x = .5 + radio * math.cos(angulo)
            y = .5 + .68 * radio * math.sin(angulo)
            caja = (x - ancho / 2, y - alto / 2, x + ancho / 2, y + alto / 2)
            if caja[0] < .02 or caja[2] > .98 or caja[1] < .06 or caja[3] > .92:
                continue
            if not any(
                not (caja[2] < o[0] or caja[0] > o[2] or caja[3] < o[1] or caja[1] > o[3])
                for o in ocupados
            ):
                ubicacion = (x, y)
                ocupados.append(caja)
                break
        if ubicacion:
            ax.text(
                *ubicacion,
                texto,
                fontsize=tamano,
                ha="center",
                va="center",
                color=plt.cm.viridis(.15 + .75 * indice / max(1, len(tabla) - 1)),
                fontweight="bold" if relativo > .55 else "normal",
                transform=ax.transAxes,
            )
    ax.set_title(titulo)
    fig.tight_layout()
    return fig


def fig_sentimiento(segmentos: pd.DataFrame):
    fig, ax = plt.subplots(figsize=(8, 4.8))
    conteo = segmentos["sentimiento"].value_counts().reindex(
        ["positivo", "neutral", "negativo"], fill_value=0
    )
    ax.bar(conteo.index, conteo.values, color=["#2a9d8f", "#aab2bd", "#d95d5d"])
    ax.set_title("Segmentos por sentimiento")
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", alpha=.18)
    for i, valor in enumerate(conteo.values):
        ax.text(i, valor, str(valor), ha="center", va="bottom")
    fig.tight_layout()
    return fig


def fig_matriz_seccion_termino(segment_terms: pd.DataFrame, top: int = 25):
    fig, ax = plt.subplots(figsize=(11, 7))
    if segment_terms.empty:
        ax.text(.5, .5, "Sin datos", ha="center", va="center")
        ax.axis("off")
        return fig
    top_terms = (
        segment_terms.groupby("termino")["frecuencia"].sum()
        .nlargest(top)
        .index
    )
    matriz = (
        segment_terms[segment_terms["termino"].isin(top_terms)]
        .pivot_table(index="seccion", columns="termino", values="frecuencia", aggfunc="sum", fill_value=0)
    )
    if matriz.empty:
        ax.text(.5, .5, "Sin matriz", ha="center", va="center")
        ax.axis("off")
        return fig
    imagen = ax.imshow(matriz.values, aspect="auto", cmap="viridis")
    ax.set_xticks(range(len(matriz.columns)))
    ax.set_xticklabels(matriz.columns, rotation=55, ha="right", fontsize=8)
    ax.set_yticks(range(len(matriz.index)))
    ax.set_yticklabels([str(x)[:55] for x in matriz.index], fontsize=8)
    ax.set_title("Matriz sección-término")
    fig.colorbar(imagen, ax=ax, fraction=.025, pad=.02)
    fig.tight_layout()
    return fig


def fig_red(aristas: pd.DataFrame, metricas: pd.DataFrame, top_edges: int = 120):
    fig, ax = plt.subplots(figsize=(11, 8))
    ax.axis("off")
    if aristas.empty:
        ax.text(.5, .5, "Sin conexiones", ha="center", va="center")
        return fig
    subset = aristas[aristas["relacion"].isin(["coocurre_con", "menciona"])].head(top_edges)
    g = nx.Graph()
    for fila in subset.itertuples(index=False):
        g.add_edge(fila.source, fila.target, weight=fila.peso)
    if g.number_of_nodes() == 0:
        ax.text(.5, .5, "Sin red filtrada", ha="center", va="center")
        return fig
    labels = {}
    if not metricas.empty:
        label_map = dict(zip(metricas["id"], metricas["label"]))
        labels = {n: label_map.get(n, n).replace("termino:", "") for n in g.nodes}
    pos = nx.spring_layout(g, seed=42, weight="weight", iterations=180)
    pesos = [g.edges[e].get("weight", 1) for e in g.edges]
    max_peso = max(pesos) if pesos else 1
    nx.draw_networkx_edges(g, pos, ax=ax, width=[.3 + 3 * p / max_peso for p in pesos], alpha=.25)
    nx.draw_networkx_nodes(g, pos, ax=ax, node_size=110, node_color="#457b9d", alpha=.9)
    top_labels = sorted(g.degree(weight="weight"), key=lambda x: x[1], reverse=True)[:35]
    nx.draw_networkx_labels(
        g, pos, labels={n: labels.get(n, n) for n, _ in top_labels},
        ax=ax, font_size=8,
        bbox={"facecolor": "white", "edgecolor": "none", "alpha": .65, "pad": .2},
    )
    ax.set_title("Grafo de conocimiento / coocurrencias")
    fig.tight_layout()
    return fig


def fig_red_semantica(nodos: pd.DataFrame, aristas: pd.DataFrame, titulo: str, top_edges: int = 180):
    fig, ax = plt.subplots(figsize=(11, 8))
    ax.axis("off")
    if nodos.empty or aristas.empty:
        ax.text(.5, .5, "Sin conexiones suficientes", ha="center", va="center")
        ax.set_title(titulo)
        return fig
    aristas_visibles = aristas.head(top_edges)
    g = nx.Graph()
    comunidad = dict(zip(nodos["nodo"], nodos["comunidad"]))
    pagerank = dict(zip(nodos["nodo"], nodos["pagerank"]))
    for fila in aristas_visibles.itertuples(index=False):
        g.add_edge(fila.origen, fila.destino, weight=fila.peso)
    if g.number_of_nodes() == 0:
        ax.text(.5, .5, "Sin red", ha="center", va="center")
        return fig

    pos = nx.spring_layout(g, seed=42, weight="weight", k=1.7 / math.sqrt(max(1, len(g))), iterations=220)
    pesos = [g.edges[e].get("weight", 1) for e in g.edges]
    max_peso = max(pesos) if pesos else 1
    max_pr = max([pagerank.get(n, 0) for n in g.nodes] or [1])
    tamanos = [130 + 1800 * pagerank.get(n, 0) / max(max_pr, 1e-9) for n in g.nodes]
    colores = [plt.cm.tab20((comunidad.get(n, 0) - 1) % 20) for n in g.nodes]
    nx.draw_networkx_edges(
        g, pos, ax=ax, width=[.25 + 3.0 * p / max_peso for p in pesos],
        alpha=.22, edge_color="#536471",
    )
    nx.draw_networkx_nodes(
        g, pos, ax=ax, node_size=tamanos, node_color=colores,
        edgecolors="white", linewidths=.7, alpha=.94,
    )
    etiquetas = {
        n: n for n, _ in sorted(g.degree(weight="weight"), key=lambda x: x[1], reverse=True)[:35]
    }
    nx.draw_networkx_labels(
        g, pos, labels=etiquetas, ax=ax, font_size=8,
        bbox={"facecolor": "white", "edgecolor": "none", "alpha": .68, "pad": .2},
    )
    ax.set_title(f"{titulo}\nTamaño = PageRank | Color = comunidad | Grosor = coocurrencia")
    fig.tight_layout()
    return fig


def procesar_archivo(
    nombre: str,
    datos: bytes,
    min_df: int,
    max_df_ratio: float,
    exclusiones_usuario: set[str] | None = None,
) -> dict[str, pd.DataFrame]:
    if not nombre.lower().endswith(".docx"):
        raise ValueError("Esta versión procesa DOCX. Convierte otros formatos a .docx o agrega un extractor.")
    base = extraer_docx(datos)
    base["segments"] = crear_segmentos(base["paragraphs"], base["table_cells"])
    analisis = analizar_segmentos(
        base["segments"],
        min_df=min_df,
        max_df_ratio=max_df_ratio,
        exclusiones_usuario=exclusiones_usuario,
    )
    kg = construir_grafo_conocimiento(base, analisis)
    metadata = pd.DataFrame([{
        "filename": nombre,
        "sha256": sha256(datos).hexdigest(),
        "processed_at": datetime.now().isoformat(timespec="seconds"),
        "paragraphs": len(base["paragraphs"]),
        "tables": len(base["tables"]),
        "table_cells": len(base["table_cells"]),
        "segments": len(analisis["segments"]),
    }])
    return {"metadata": metadata, **base, **analisis, **kg}


st.set_page_config(page_title="Base y análisis de documentos", layout="wide")
st.title("Base de datos y análisis de documentos no estructurados")
st.caption("Flujo genérico: subir DOCX -> crear SQLite -> analizar texto -> construir grafo de conocimiento.")

with st.sidebar:
    st.header("Parámetros")
    min_df = st.slider("Quitar términos poco frecuentes: mínimo de segmentos", 1, 20, 2)
    max_df_ratio = st.slider("Quitar términos demasiado frecuentes: máximo % de segmentos", 0.10, 1.00, 0.75)
    top_n = st.slider("Términos visibles", 10, 80, 30)
    palabras_excluir = st.text_area(
        "Palabras a quitar del análisis",
        placeholder="Ejemplo: documento, persona, dato\nUna por línea o separadas por comas",
        help="Se normalizan sin acentos y singular/plural. Afecta frecuencias, n-gramas, redes, nubes y grafo.",
    )
    exclusiones_usuario = parsear_exclusiones(palabras_excluir)
    if exclusiones_usuario:
        st.caption("Excluidas: " + ", ".join(sorted(exclusiones_usuario)))

archivo = st.file_uploader("Sube un archivo DOCX no estructurado", type=["docx"])

if archivo is None:
    st.info("Sube un documento para crear la base de datos y activar el análisis.")
    st.stop()

datos = archivo.read()
with st.status("Procesando documento", expanded=True) as status:
    st.write("Extrayendo párrafos y tablas del DOCX")
    tablas = procesar_archivo(
        archivo.name,
        datos,
        min_df=min_df,
        max_df_ratio=max_df_ratio,
        exclusiones_usuario=exclusiones_usuario,
    )
    st.write("Creando tablas analíticas y grafo de conocimiento")
    sqlite_data = guardar_sqlite(tablas)
    status.update(label="Documento procesado", state="complete")

meta = tablas["metadata"].iloc[0]
c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Párrafos", int(meta["paragraphs"]))
c2.metric("Tablas", int(meta["tables"]))
c3.metric("Celdas", int(meta["table_cells"]))
c4.metric("Segmentos", int(meta["segments"]))
c5.metric("Nodos KG", len(tablas["kg_nodes"]))
st.caption(
    f"Comunidades: términos={len(tablas['network_terminos_communities'])}, "
    f"bigramas={len(tablas['network_bigramas_communities'])}, "
    f"trigramas={len(tablas['network_trigramas_communities'])}"
)

tabs = st.tabs([
    "Base de datos",
    "Calidad y vocabulario",
    "Análisis textual",
    "N-gramas",
    "Visualizaciones",
    "Redes y comunidades",
    "Grafo de conocimiento",
    "Evidencia",
    "Exportar",
])

with tabs[0]:
    st.subheader("Tablas creadas")
    seleccion = st.selectbox("Tabla", list(tablas.keys()))
    st.dataframe(tablas[seleccion], use_container_width=True, hide_index=True)

with tabs[1]:
    izquierda, derecha = st.columns(2)
    izquierda.subheader("Vocabulario filtrado")
    izquierda.dataframe(tablas["vocabulary"], use_container_width=True, hide_index=True)
    derecha.subheader("Términos excluidos")
    excluidos = tablas["vocabulary"][tablas["vocabulary"]["incluido"] == 0]
    derecha.dataframe(excluidos, use_container_width=True, hide_index=True)

with tabs[2]:
    col_a, col_b = st.columns([1.25, 1])
    with col_a:
        st.pyplot(fig_barras_frecuencia(tablas["term_frequencies"], top_n), use_container_width=True)
    with col_b:
        st.pyplot(fig_sentimiento(tablas["segments"]), use_container_width=True)
    st.subheader("Frecuencias")
    st.dataframe(tablas["term_frequencies"], use_container_width=True, hide_index=True)
    st.subheader("Coocurrencias")
    st.dataframe(tablas["cooccurrences"].head(300), use_container_width=True, hide_index=True)

with tabs[3]:
    ngram_tab = st.radio("Tipo de n-grama", ["Bigramas", "Trigramas"], horizontal=True)
    if ngram_tab == "Bigramas":
        st.subheader("Bigramas")
        st.dataframe(tablas["bigrams"].head(500), use_container_width=True, hide_index=True)
        st.subheader("Coocurrencias entre bigramas")
        st.dataframe(tablas["bigram_cooccurrences"].head(500), use_container_width=True, hide_index=True)
    else:
        st.subheader("Trigramas")
        st.dataframe(tablas["trigrams"].head(500), use_container_width=True, hide_index=True)
        st.subheader("Coocurrencias entre trigramas")
        st.dataframe(tablas["trigram_cooccurrences"].head(500), use_container_width=True, hide_index=True)
    st.subheader("N-gramas por segmento")
    st.dataframe(tablas["segment_ngrams"].head(800), use_container_width=True, hide_index=True)

with tabs[4]:
    vista = st.radio(
        "Visualización",
        ["Nube de palabras", "Nube de bigramas", "Nube de trigramas", "Matriz sección-término"],
        horizontal=True,
    )
    if vista == "Nube de palabras":
        st.pyplot(
            fig_nube(tablas["term_frequencies"], "termino", "frecuencia", "Nube de palabras", top_n),
            use_container_width=True,
        )
    elif vista == "Nube de bigramas":
        st.pyplot(
            fig_nube(tablas["bigrams"], "ngrama", "frecuencia", "Nube de bigramas", top_n),
            use_container_width=True,
        )
    elif vista == "Nube de trigramas":
        st.pyplot(
            fig_nube(tablas["trigrams"], "ngrama", "frecuencia", "Nube de trigramas", top_n),
            use_container_width=True,
        )
    else:
        st.pyplot(fig_matriz_seccion_termino(tablas["segment_terms"], top_n), use_container_width=True)

with tabs[5]:
    red_tipo = st.radio("Red", ["Términos", "Bigramas", "Trigramas"], horizontal=True)
    if red_tipo == "Términos":
        nodos_red = tablas["network_terminos_nodes"]
        aristas_red = tablas["network_terminos_edges"]
        comunidades = tablas["network_terminos_communities"]
        titulo = "Red compleja de términos"
    elif red_tipo == "Bigramas":
        nodos_red = tablas["network_bigramas_nodes"]
        aristas_red = tablas["network_bigramas_edges"]
        comunidades = tablas["network_bigramas_communities"]
        titulo = "Red compleja de bigramas"
    else:
        nodos_red = tablas["network_trigramas_nodes"]
        aristas_red = tablas["network_trigramas_edges"]
        comunidades = tablas["network_trigramas_communities"]
        titulo = "Red compleja de trigramas"

    r1, r2, r3, r4 = st.columns(4)
    r1.metric("Nodos", len(nodos_red))
    r2.metric("Conexiones", len(aristas_red))
    r3.metric("Comunidades", len(comunidades))
    densidad = 2 * len(aristas_red) / (len(nodos_red) * (len(nodos_red) - 1)) if len(nodos_red) > 1 else 0
    r4.metric("Densidad", f"{densidad:.3f}")
    st.pyplot(fig_red_semantica(nodos_red, aristas_red, titulo), use_container_width=True)
    izquierda, derecha = st.columns(2)
    izquierda.subheader("Comunidades detectadas")
    izquierda.dataframe(comunidades, use_container_width=True, hide_index=True)
    derecha.subheader("Nodos centrales")
    derecha.dataframe(nodos_red.head(100), use_container_width=True, hide_index=True)
    st.subheader("Conexiones principales")
    st.dataframe(aristas_red.head(500), use_container_width=True, hide_index=True)

with tabs[6]:
    tipos = sorted(tablas["kg_nodes"]["tipo"].dropna().unique()) if not tablas["kg_nodes"].empty else []
    tipo_sel = st.multiselect("Tipos de nodo", tipos, default=tipos[:8])
    relaciones = sorted(tablas["kg_edges"]["relacion"].dropna().unique()) if not tablas["kg_edges"].empty else []
    rel_sel = st.multiselect("Relaciones", relaciones, default=relaciones)
    peso_max = int(tablas["kg_edges"]["peso"].max()) if not tablas["kg_edges"].empty else 1
    peso_min = st.slider("Peso mínimo", 1, max(1, peso_max), 1)

    nodos = tablas["kg_nodes"]
    if tipo_sel:
        nodos = nodos[nodos["tipo"].isin(tipo_sel)]
    ids = set(nodos["id"])
    aristas = tablas["kg_edges"]
    if rel_sel:
        aristas = aristas[aristas["relacion"].isin(rel_sel)]
    aristas = aristas[
        aristas["source"].isin(ids)
        & aristas["target"].isin(ids)
        & (aristas["peso"] >= peso_min)
    ]

    st.pyplot(fig_red(aristas, tablas["kg_metrics"]), use_container_width=True)
    st.subheader("Nodos centrales")
    st.dataframe(tablas["kg_metrics"].head(100), use_container_width=True, hide_index=True)
    st.subheader("Aristas filtradas")
    st.dataframe(aristas.head(500), use_container_width=True, hide_index=True)

with tabs[7]:
    q = st.text_input("Buscar palabra o frase en segmentos originales")
    evidencia = tablas["segments"]
    if q:
        evidencia = evidencia[evidencia["texto"].str.contains(q, case=False, na=False)]
    st.dataframe(
        evidencia[["segment_id", "origen_tipo", "origen_id", "seccion", "sentimiento", "texto"]].head(300),
        use_container_width=True,
        hide_index=True,
    )

with tabs[8]:
    st.download_button(
        "Descargar base SQLite",
        sqlite_data,
        "documento_no_estructurado_analizado.sqlite",
        "application/x-sqlite3",
    )
    salida = io.BytesIO()
    with pd.ExcelWriter(salida, engine="openpyxl") as writer:
        for nombre, tabla in tablas.items():
            tabla.to_excel(writer, sheet_name=nombre[:31], index=False)
    st.download_button(
        "Descargar tablas en Excel",
        salida.getvalue(),
        "documento_no_estructurado_analizado.xlsx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
