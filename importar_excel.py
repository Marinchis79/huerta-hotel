"""
Importa el Excel de la Huerta Hotel a una base de datos SQLite.
Ejecutar: python importar_excel.py
"""
import sqlite3
import pandas as pd
from pathlib import Path
from datetime import datetime, timezone

EXCEL = r"C:\Users\ASUS\Downloads\Prod_Huerta_v3.1.xlsm.xlsx"
DB = Path(__file__).parent / "data" / "huerta.db"

BLOQUES = ["Argentina", "Brasil", "Colombia", "Dinamarca"]
COLUMNAS_BLOQUE = {
    "Lote": "lote",
    "Cultivo": "cultivo",
    "Fecha de siembra": "fecha_siembra",
    "DDS/DDT": "dds",
    "ESTADO": "estado",
    "Cosechado": "cosechado",
    "Estado Manual": "estado_manual",
    "Peso semilla (gr)": "peso_semilla_gr",
    "Peso semilla": "peso_semilla_gr",
    "Metros": "metros",
    "Fase": "fase",
    "Fases": "fase",
    "Fases ": "fase",
}


def excel_date(val):
    """Convierte número de serie Excel a fecha ISO o devuelve None."""
    if pd.isna(val):
        return None
    if isinstance(val, (int, float)):
        try:
            return (pd.Timestamp("1899-12-30") + pd.Timedelta(days=int(val))).date().isoformat()
        except Exception:
            return None
    if isinstance(val, (pd.Timestamp, datetime)):
        return pd.Timestamp(val).date().isoformat()
    return str(val)


def crear_tablas(conn):
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS bloques (
            id   INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT UNIQUE NOT NULL
        );

        CREATE TABLE IF NOT EXISTS cultivos_catalogo (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre          TEXT UNIQUE NOT NULL,
            dias_cosecha    REAL,
            tipo            TEXT,
            dias_produccion REAL,
            fase_rotacion   TEXT,
            familia         TEXT
        );

        CREATE TABLE IF NOT EXISTS siembras (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            bloque_id       INTEGER REFERENCES bloques(id),
            lote            TEXT,
            cultivo         TEXT,
            fecha_siembra   TEXT,
            dds             REAL,
            estado          TEXT,
            cosechado       REAL,
            estado_manual   TEXT,
            peso_semilla_gr REAL,
            metros          REAL,
            fase            TEXT,
            importado_en    TEXT
        );

        CREATE TABLE IF NOT EXISTS registro (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            bloque        TEXT,
            lote          TEXT,
            cultivo       TEXT,
            fecha_siembra TEXT,
            peso_semilla  REAL,
            metros        REAL
        );
    """)
    conn.commit()


def importar_parametros(conn, xl):
    df = xl.parse("PARAMETROS", header=0)
    df.columns = [str(c).strip() for c in df.columns]
    # Renombrar columnas clave
    rename = {
        "A (Cultivo)": "nombre",
        "B (Días cosecha)": "dias_cosecha",
        "Tipo ": "tipo",
        "Tipo": "tipo",
        "Días de producción": "dias_produccion",
        "Fase de rotación": "fase_rotacion",
        "Familia Taxonómica": "familia",
        "Familia Taxonómica": "familia",
    }
    df = df.rename(columns={k: v for k, v in rename.items() if k in df.columns})
    if "nombre" not in df.columns:
        print("  [!] No se encontró columna 'nombre' en PARAMETROS — omitiendo")
        return
    df = df.dropna(subset=["nombre"])
    for _, row in df.iterrows():
        conn.execute("""
            INSERT OR IGNORE INTO cultivos_catalogo
              (nombre, dias_cosecha, tipo, dias_produccion, fase_rotacion, familia)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            str(row.get("nombre", "")).strip(),
            row.get("dias_cosecha") if "dias_cosecha" in row else None,
            row.get("tipo") if "tipo" in row else None,
            row.get("dias_produccion") if "dias_produccion" in row else None,
            row.get("fase_rotacion") if "fase_rotacion" in row else None,
            row.get("familia") if "familia" in row else None,
        ))
    conn.commit()
    print(f"  Catálogo de cultivos: {len(df)} registros")


def importar_bloque(conn, xl, nombre_hoja):
    try:
        df = xl.parse(nombre_hoja, header=0)
    except Exception as e:
        print(f"  [!] No se pudo leer hoja '{nombre_hoja}': {e}")
        return

    # Normalizar columnas
    df.columns = [str(c).strip() for c in df.columns]
    df = df.rename(columns={k: v for k, v in COLUMNAS_BLOQUE.items() if k in df.columns})
    df = df.dropna(how="all")

    if "lote" not in df.columns or "cultivo" not in df.columns:
        print(f"  [!] Hoja '{nombre_hoja}' no tiene columnas esperadas — omitiendo")
        return

    # Insertar bloque
    conn.execute("INSERT OR IGNORE INTO bloques (nombre) VALUES (?)", (nombre_hoja,))
    bloque_id = conn.execute("SELECT id FROM bloques WHERE nombre=?", (nombre_hoja,)).fetchone()[0]

    ahora = datetime.now(timezone.utc).isoformat()
    cols = list(df.columns)
    count = 0
    for _, row in df.iterrows():
        lote = str(row.get("lote", "")).strip()
        cultivo = str(row.get("cultivo", "")).strip()
        if not lote or not cultivo or lote == "nan" or cultivo == "nan":
            continue
        conn.execute("""
            INSERT INTO siembras
              (bloque_id, lote, cultivo, fecha_siembra, dds, estado,
               cosechado, estado_manual, peso_semilla_gr, metros, fase, importado_en)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            bloque_id, lote, cultivo,
            excel_date(row.get("fecha_siembra")) if "fecha_siembra" in cols else None,
            row.get("dds") if "dds" in cols else None,
            str(row.get("estado", "")).strip() if "estado" in cols else None,
            row.get("cosechado") if "cosechado" in cols else None,
            str(row.get("estado_manual", "")).strip() if "estado_manual" in cols else None,
            row.get("peso_semilla_gr") if "peso_semilla_gr" in cols else None,
            row.get("metros") if "metros" in cols else None,
            str(row.get("fase", "")).strip() if "fase" in cols else None,
            ahora,
        ))
        count += 1

    conn.commit()
    print(f"  Bloque {nombre_hoja}: {count} siembras importadas")


def importar_registro(conn, xl):
    try:
        df = xl.parse("REGISTRO", header=0)
    except Exception:
        return
    df.columns = [str(c).strip() for c in df.columns]
    df = df.dropna(how="all")
    rename = {
        "Bloque": "bloque", "Lote": "lote", "Cultivo": "cultivo",
        "Fecha de siembra": "fecha_siembra",
        "Peso semilla": "peso_semilla", "Metros": "metros",
    }
    df = df.rename(columns={k: v for k, v in rename.items() if k in df.columns})
    count = 0
    for _, row in df.iterrows():
        conn.execute("""
            INSERT INTO registro (bloque, lote, cultivo, fecha_siembra, peso_semilla, metros)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            str(row.get("bloque", "")).strip(),
            str(row.get("lote", "")).strip(),
            str(row.get("cultivo", "")).strip(),
            excel_date(row.get("fecha_siembra")) if "fecha_siembra" in df.columns else None,
            row.get("peso_semilla") if "peso_semilla" in df.columns else None,
            row.get("metros") if "metros" in df.columns else None,
        ))
        count += 1
    conn.commit()
    print(f"  Registro general: {count} filas importadas")


def main():
    print(f"Leyendo Excel: {EXCEL}")
    xl = pd.ExcelFile(EXCEL, engine="openpyxl")

    print(f"Creando BD: {DB}")
    DB.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB)

    crear_tablas(conn)
    print("\nImportando datos...")
    importar_parametros(conn, xl)
    importar_registro(conn, xl)
    for bloque in BLOQUES:
        importar_bloque(conn, xl, bloque)

    # Resumen
    print("\n--- Resumen BD ---")
    for tabla in ["bloques", "cultivos_catalogo", "siembras", "registro"]:
        n = conn.execute(f"SELECT COUNT(*) FROM {tabla}").fetchone()[0]
        print(f"  {tabla}: {n} registros")

    conn.close()
    print("\nListo. BD guardada en:", DB)


if __name__ == "__main__":
    main()
