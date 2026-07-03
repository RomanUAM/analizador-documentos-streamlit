# Mejoras para la app Streamlit: grafo de conocimiento y análisis semántico

## Idea central

La app no debe quedarse solo en frecuencias, n-gramas y redes de coocurrencia. Hay que agregar una capa de **grafo de conocimiento** que conecte:

- videos
- youtubers
- usuarios
- espacios
- objetivos
- atributos
- conceptos
- cualidades
- sentimientos
- términos normalizados
- temas o comunidades semánticas

Así el sistema no solo cuenta palabras: muestra relaciones interpretables.

## Mejoras necesarias

### 1. Quitar términos demasiado frecuentes y demasiado raros

Ahora el análisis puede quedar dominado por palabras muy generales o por términos que aparecen una sola vez. Conviene agregar filtros:

```python
def filtrar_vocabulario(segmentos, min_df=2, max_df_ratio=0.75):
    documentos = segmentos["tokens"].fillna("").map(lambda x: set(str(x).split()))
    total_docs = len(documentos)
    df = Counter()
    for doc in documentos:
        df.update(doc)

    permitidos = {
        termino
        for termino, freq_doc in df.items()
        if freq_doc >= min_df and freq_doc / max(1, total_docs) <= max_df_ratio
    }

    filtrados = segmentos.copy()
    filtrados["tokens_filtrados"] = filtrados["tokens"].map(
        lambda texto: " ".join(
            t for t in str(texto).split()
            if t in permitidos
        )
    )
    return filtrados, pd.DataFrame(
        [{"termino": k, "document_frequency": v, "df_ratio": v / max(1, total_docs)}
         for k, v in df.items()]
    ).sort_values("document_frequency", ascending=False)
```

En Streamlit:

```python
min_df = st.sidebar.slider("Frecuencia documental mínima", 1, 20, 2)
max_df = st.sidebar.slider("Frecuencia documental máxima", 0.10, 1.0, 0.75)
segmentos_filtrados, vocabulario = filtrar_vocabulario(segmentos, min_df, max_df)
```

Esto permite quitar ruido sin borrar información de origen.

### 2. Tratar singular y plural como el mismo concepto

El script ya tiene una función `singular()`, pero conviene convertirla en una normalización más explícita:

```python
def normalizar_termino(palabra):
    palabra = sin_acentos(limpiar(palabra))
    palabra = re.sub(r"[^a-zñ]", "", palabra)
    palabra = singular(palabra)
    equivalencias = {
        "imagenes": "imagen",
        "imágenes": "imagen",
        "espacios": "espacio",
        "usuarios": "usuario",
        "comentarios": "comentario",
        "objetivos": "objetivo",
        "atributos": "atributo",
        "cualidades": "cualidad",
        "materiales": "material",
        "colores": "color",
        "habitaciones": "habitacion",
    }
    return equivalencias.get(palabra, palabra)
```

Y en `tokenizar()`:

```python
canonica = normalizar_termino(palabra)
```

La tabla `vocabulario` debe guardar ambas cosas:

- `termino_original`
- `termino_normalizado`

Así se puede auditar qué palabras fueron agrupadas.

### 3. Agregar grafo de conocimiento

La red actual conecta palabras entre sí. El grafo de conocimiento debe conectar entidades heterogéneas.

Ejemplo de nodos:

```text
video:ID
youtuber:NOMBRE
usuario:NOMBRE
espacio:COCINA
objetivo:AMPLITUD
atributo:ILUMINACION
concepto:CONFORT
sentimiento:POSITIVO
termino:LUZ
tema:COMUNIDAD_1
```

Ejemplo de relaciones:

```text
VIDEO -> pertenece_a -> YOUTUBER
VIDEO -> contiene -> ESPACIO
VIDEO -> expresa -> OBJETIVO
ESPACIO -> tiene_atributo -> ATRIBUTO
COMENTARIO -> menciona -> TERMINO
TERMINO -> pertenece_a -> TEMA
USUARIO -> comenta -> VIDEO
SEGMENTO -> tiene_sentimiento -> SENTIMIENTO
```

Función base:

```python
def construir_grafo_conocimiento(tablas, segmentos, comunidades=None):
    nodos = []
    aristas = []

    def add_node(node_id, label, tipo, **attrs):
        nodos.append({"id": node_id, "label": label, "tipo": tipo, **attrs})

    def add_edge(source, target, relacion, peso=1, **attrs):
        aristas.append({
            "source": source,
            "target": target,
            "relacion": relacion,
            "peso": peso,
            **attrs,
        })

    arquitecto = tablas.get("crm_arquitecto", pd.DataFrame())
    objetivos = tablas.get("objetivos", pd.DataFrame())
    atributos = tablas.get("atributos", pd.DataFrame())

    for fila in arquitecto.itertuples(index=False):
        video_id = f"video:{getattr(fila, 'id_video', '')}"
        if video_id == "video:":
            continue
        add_node(video_id, getattr(fila, "video", ""), "video")

        youtuber = limpiar(getattr(fila, "youtuber", ""))
        if youtuber:
            y_id = f"youtuber:{youtuber}"
            add_node(y_id, youtuber, "youtuber")
            add_edge(video_id, y_id, "publicado_por")

        espacio = limpiar(getattr(fila, "espacio", ""))
        if espacio:
            e_id = f"espacio:{espacio}"
            add_node(e_id, espacio, "espacio")
            add_edge(video_id, e_id, "analiza_espacio")

    for fila in objetivos.itertuples(index=False):
        video_id = f"video:{getattr(fila, 'id_video', '')}"
        valor = limpiar(getattr(fila, "valor", ""))
        dimension = limpiar(getattr(fila, "dimension", "objetivo"))
        if valor:
            o_id = f"{dimension}:{valor}"
            add_node(o_id, valor, dimension or "objetivo")
            add_edge(video_id, o_id, "expresa")

    for fila in atributos.itertuples(index=False):
        video_id = f"video:{getattr(fila, 'id_video', '')}"
        atributo = limpiar(getattr(fila, "atributo", ""))
        valor = limpiar(getattr(fila, "valor", ""))
        if atributo and valor:
            a_id = f"atributo:{atributo}"
            v_id = f"valor_atributo:{valor}"
            add_node(a_id, atributo, "atributo")
            add_node(v_id, valor, "valor_atributo")
            add_edge(video_id, a_id, "tiene_atributo")
            add_edge(a_id, v_id, "tiene_valor")

    for fila in segmentos.itertuples(index=False):
        segmento_id = f"segmento:{getattr(fila, 'segmento_id', '')}"
        caso_id = f"video:{getattr(fila, 'caso_id', '')}"
        actor = limpiar(getattr(fila, "actor", ""))
        sentimiento = limpiar(getattr(fila, "sentimiento", ""))

        add_node(segmento_id, getattr(fila, "segmento_id", ""), "segmento")
        add_edge(segmento_id, caso_id, "pertenece_a")

        if actor:
            actor_id = f"actor:{actor}"
            add_node(actor_id, actor, "actor")
            add_edge(segmento_id, actor_id, "emitido_por")

        if sentimiento:
            s_id = f"sentimiento:{sentimiento}"
            add_node(s_id, sentimiento, "sentimiento")
            add_edge(segmento_id, s_id, "tiene_sentimiento")

        for termino in set(str(getattr(fila, "tokens_filtrados", getattr(fila, "tokens", ""))).split()):
            t_id = f"termino:{termino}"
            add_node(t_id, termino, "termino")
            add_edge(segmento_id, t_id, "menciona")

    nodos_df = pd.DataFrame(nodos).drop_duplicates("id")
    aristas_df = pd.DataFrame(aristas)
    if not aristas_df.empty:
        aristas_df = (
            aristas_df.groupby(["source", "target", "relacion"], as_index=False)
            .agg(peso=("peso", "sum"))
            .sort_values("peso", ascending=False)
        )
    return nodos_df, aristas_df
```

### 4. Guardar el grafo en la base de datos

Agregar tablas:

```text
kg_nodos
kg_aristas
kg_metricas_nodos
kg_comunidades
vocabulario_normalizado
```

Esto permite analizar y exportar el conocimiento construido, no solo verlo en pantalla.

### 5. Visualizaciones nuevas

Además de nubes, barras y redes, conviene agregar:

1. **Grafo de conocimiento filtrable**
   - filtro por tipo de nodo
   - filtro por relación
   - filtro por peso mínimo
   - búsqueda por término/video/espacio

2. **Sankey**
   - `actor -> tema -> sentimiento`
   - `youtuber -> espacio -> atributo`
   - `video -> objetivo -> concepto`

3. **Heatmap**
   - espacios vs atributos
   - actores vs términos
   - fuentes vs sentimiento

4. **Treemap**
   - temas principales
   - atributos por bloque
   - objetivos por espacio

5. **Radar**
   - comparar videos o youtubers por dimensiones:
     - amplitud
     - iluminación
     - materialidad
     - confort
     - funcionalidad
     - estética

6. **Timeline**
   - evolución por fecha de publicación o consulta
   - cambios en sentimiento
   - aparición de conceptos

7. **Matriz concepto-espacio**
   - filas: conceptos
   - columnas: espacios
   - valor: frecuencia o sentimiento medio

8. **Explorador de evidencia**
   - clic en un término o nodo
   - mostrar segmentos originales donde aparece
   - mostrar video, usuario, fuente y fila de origen

### 6. Visualizaciones con Plotly

Para Streamlit conviene usar Plotly en las visualizaciones interactivas:

```python
import plotly.express as px
import plotly.graph_objects as go

def heatmap_espacio_atributo(atributos):
    tabla = (
        atributos.groupby(["espacio", "atributo"])
        .size()
        .reset_index(name="frecuencia")
    )
    matriz = tabla.pivot_table(
        index="espacio",
        columns="atributo",
        values="frecuencia",
        fill_value=0,
    )
    fig = px.imshow(
        matriz,
        text_auto=True,
        aspect="auto",
        color_continuous_scale="Viridis",
    )
    fig.update_layout(height=650, margin=dict(l=10, r=10, t=40, b=10))
    return fig
```

Sankey:

```python
def sankey_actor_tema_sentimiento(segmentos, comunidades_nodos):
    # Se arma desde actor -> comunidad/tema -> sentimiento.
    datos = segmentos.copy()
    datos["tema"] = datos.get("tema", "sin_tema")

    enlaces = (
        datos.groupby(["actor", "tema", "sentimiento"])
        .size()
        .reset_index(name="valor")
    )

    etiquetas = pd.Index(
        pd.concat([
            enlaces["actor"],
            enlaces["tema"],
            enlaces["sentimiento"],
        ]).dropna().unique()
    )
    idx = {label: i for i, label in enumerate(etiquetas)}

    source = []
    target = []
    value = []
    for fila in enlaces.itertuples(index=False):
        source.append(idx[fila.actor])
        target.append(idx[fila.tema])
        value.append(fila.valor)
        source.append(idx[fila.tema])
        target.append(idx[fila.sentimiento])
        value.append(fila.valor)

    return go.Figure(data=[go.Sankey(
        node=dict(label=list(etiquetas), pad=15, thickness=16),
        link=dict(source=source, target=target, value=value),
    )])
```

### 7. Estructura de pestañas Streamlit

```python
tabs = st.tabs([
    "Subir archivo",
    "Base de datos",
    "Calidad de datos",
    "Análisis textual",
    "Grafo de conocimiento",
    "Visualizaciones",
    "Evidencia",
    "Exportar",
])
```

En la pestaña de grafo:

```python
with tabs[4]:
    st.subheader("Grafo de conocimiento")
    tipos = st.multiselect(
        "Tipos de nodos",
        sorted(kg_nodos["tipo"].unique()),
        default=["video", "espacio", "objetivo", "atributo", "termino", "sentimiento"],
    )
    relaciones = st.multiselect(
        "Relaciones",
        sorted(kg_aristas["relacion"].unique()),
        default=sorted(kg_aristas["relacion"].unique()),
    )
    peso_min = st.slider("Peso mínimo", 1, int(kg_aristas["peso"].max()), 2)

    nodos_filtrados = kg_nodos[kg_nodos["tipo"].isin(tipos)]
    ids = set(nodos_filtrados["id"])
    aristas_filtradas = kg_aristas[
        kg_aristas["source"].isin(ids)
        & kg_aristas["target"].isin(ids)
        & kg_aristas["relacion"].isin(relaciones)
        & (kg_aristas["peso"] >= peso_min)
    ]

    st.dataframe(nodos_filtrados, use_container_width=True)
    st.dataframe(aristas_filtradas, use_container_width=True)
```

### 8. Lectura interpretativa automática

Agregar una síntesis tipo:

```python
def interpretar_grafo(kg_nodos, kg_aristas):
    top_nodos = (
        kg_aristas.groupby("target")["peso"].sum()
        .sort_values(ascending=False)
        .head(10)
    )
    return {
        "nodos_mas_conectados": top_nodos.index.tolist(),
        "relaciones_dominantes": kg_aristas["relacion"].value_counts().head(10).to_dict(),
        "densidad_relacional": len(kg_aristas) / max(1, len(kg_nodos)),
    }
```

Esto ayuda a que la página no solo muestre gráficas, sino que explique qué está pasando.

## Resultado esperado

Con estas mejoras, la app tendría cuatro niveles:

1. **Base de datos**
   - guarda el Excel normalizado.

2. **Corpus textual**
   - limpia, normaliza y analiza segmentos.

3. **Red semántica**
   - conecta palabras o n-gramas por coocurrencia.

4. **Grafo de conocimiento**
   - conecta actores, videos, espacios, atributos, objetivos, conceptos, sentimientos y evidencia.

La diferencia es importante: la red semántica dice "qué palabras aparecen juntas"; el grafo de conocimiento dice "qué entidades se relacionan y cómo se sostiene la interpretación".

