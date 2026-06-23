"""
App Streamlit - Huerta Hotel
Ejecutar: python -m streamlit run app.py
"""
import sqlite3
from pathlib import Path
import pandas as pd
import streamlit as st

DB = Path(__file__).parent / "data" / "huerta.db"

st.set_page_config(page_title="Huerta Hotel", page_icon="🌱", layout="wide")


def get_conn():
    return sqlite3.connect(DB)


def query(sql, params=()):
    with get_conn() as conn:
        return pd.read_sql_query(sql, conn, params=params)


# ── Sidebar ──────────────────────────────────────────────────────────────────
st.sidebar.title("🌱 Huerta Hotel")
pagina = st.sidebar.radio("Navegación", ["Tablero", "Por Bloque", "Catálogo de Cultivos", "Registro"])

# ── TABLERO ───────────────────────────────────────────────────────────────────
if pagina == "Tablero":
    st.title("Tablero general")

    df = query("""
        SELECT b.nombre AS Bloque, s.estado AS Estado, COUNT(*) AS Cantidad
        FROM siembras s
        JOIN bloques b ON b.id = s.bloque_id
        WHERE s.cultivo NOT IN ('', 'nan')
        GROUP BY b.nombre, s.estado
        ORDER BY b.nombre, s.estado
    """)

    col1, col2, col3, col4 = st.columns(4)
    total = query("SELECT COUNT(*) AS n FROM siembras WHERE cultivo NOT IN ('','nan')").iloc[0]["n"]
    cosechando = query("SELECT COUNT(*) AS n FROM siembras WHERE upper(estado) LIKE '%COSECH%'").iloc[0]["n"]
    revision = query("SELECT COUNT(*) AS n FROM siembras WHERE upper(estado) LIKE '%REVIS%'").iloc[0]["n"]
    vegetativo = query("SELECT COUNT(*) AS n FROM siembras WHERE upper(estado) LIKE '%VEGET%'").iloc[0]["n"]

    col1.metric("Total siembras", total)
    col2.metric("Para cosechar", cosechando)
    col3.metric("En revisión", revision)
    col4.metric("Estado vegetativo", vegetativo)

    st.divider()

    st.subheader("Siembras por bloque y estado")
    if not df.empty:
        pivot = df.pivot_table(index="Bloque", columns="Estado", values="Cantidad", fill_value=0)
        st.dataframe(pivot, use_container_width=True)

    st.subheader("Próximas a cosechar (estado COSECHAR)")
    df_cos = query("""
        SELECT b.nombre AS Bloque, s.lote AS Lote, s.cultivo AS Cultivo,
               s.fecha_siembra AS "Fecha siembra", s.dds AS DDS, s.metros AS Metros
        FROM siembras s JOIN bloques b ON b.id = s.bloque_id
        WHERE upper(s.estado) LIKE '%COSECH%'
        ORDER BY s.dds DESC
    """)
    st.dataframe(df_cos, use_container_width=True, hide_index=True)

# ── POR BLOQUE ────────────────────────────────────────────────────────────────
elif pagina == "Por Bloque":
    st.title("Cultivos por bloque")

    bloques = query("SELECT nombre FROM bloques ORDER BY nombre")["nombre"].tolist()
    bloque_sel = st.selectbox("Selecciona un bloque", bloques)

    estados = query("""
        SELECT DISTINCT estado FROM siembras s
        JOIN bloques b ON b.id = s.bloque_id
        WHERE b.nombre = ? AND estado IS NOT NULL AND estado != ''
        ORDER BY estado
    """, (bloque_sel,))["estado"].tolist()

    estados_sel = st.multiselect("Filtrar por estado", estados, default=estados)

    if estados_sel:
        placeholders = ",".join(["?"] * len(estados_sel))
        df_b = query(f"""
            SELECT s.lote AS Lote, s.cultivo AS Cultivo,
                   s.fecha_siembra AS "Fecha siembra", s.dds AS DDS,
                   s.estado AS Estado, s.cosechado AS "Cosechado (kg)",
                   s.peso_semilla_gr AS "Semilla (gr)", s.metros AS Metros, s.fase AS Fase
            FROM siembras s JOIN bloques b ON b.id = s.bloque_id
            WHERE b.nombre = ? AND s.estado IN ({placeholders})
            ORDER BY s.lote
        """, [bloque_sel] + estados_sel)
        st.dataframe(df_b, use_container_width=True, hide_index=True)
        st.caption(f"{len(df_b)} registros")
    else:
        st.info("Selecciona al menos un estado para ver datos.")

# ── CATÁLOGO ──────────────────────────────────────────────────────────────────
elif pagina == "Catálogo de Cultivos":
    st.title("Catálogo de cultivos")

    buscar = st.text_input("Buscar cultivo", "")
    familia_opts = query("SELECT DISTINCT familia FROM cultivos_catalogo WHERE familia IS NOT NULL ORDER BY familia")["familia"].tolist()
    familia_sel = st.selectbox("Familia taxonómica", ["Todas"] + familia_opts)

    sql = "SELECT nombre AS Cultivo, dias_cosecha AS 'Días a cosecha', tipo AS Tipo, dias_produccion AS 'Días producción', fase_rotacion AS 'Fase rotación', familia AS Familia FROM cultivos_catalogo WHERE 1=1"
    params = []
    if buscar:
        sql += " AND lower(nombre) LIKE ?"
        params.append(f"%{buscar.lower()}%")
    if familia_sel != "Todas":
        sql += " AND familia = ?"
        params.append(familia_sel)
    sql += " ORDER BY nombre"

    df_cat = query(sql, params)
    st.dataframe(df_cat, use_container_width=True, hide_index=True)
    st.caption(f"{len(df_cat)} cultivos")

# ── REGISTRO ──────────────────────────────────────────────────────────────────
elif pagina == "Registro":
    st.title("Registro de siembras")

    df_reg = query("""
        SELECT b.nombre AS Bloque, s.lote AS Lote, s.cultivo AS Cultivo,
               s.fecha_siembra AS "Fecha siembra", s.peso_semilla_gr AS "Semilla (gr)",
               s.metros AS Metros, s.estado AS Estado, s.importado_en AS "Importado"
        FROM siembras s JOIN bloques b ON b.id = s.bloque_id
        ORDER BY s.fecha_siembra DESC
    """)

    col_b, col_e = st.columns(2)
    bloques2 = ["Todos"] + query("SELECT nombre FROM bloques ORDER BY nombre")["nombre"].tolist()
    bloque_f = col_b.selectbox("Bloque", bloques2, key="reg_bloque")
    texto_f = col_e.text_input("Buscar cultivo", key="reg_texto")

    if bloque_f != "Todos":
        df_reg = df_reg[df_reg["Bloque"] == bloque_f]
    if texto_f:
        df_reg = df_reg[df_reg["Cultivo"].str.lower().str.contains(texto_f.lower(), na=False)]

    st.dataframe(df_reg, use_container_width=True, hide_index=True)
    st.caption(f"{len(df_reg)} registros")

    csv = df_reg.to_csv(index=False).encode("utf-8")
    st.download_button("Descargar CSV", csv, "siembras.csv", "text/csv")
