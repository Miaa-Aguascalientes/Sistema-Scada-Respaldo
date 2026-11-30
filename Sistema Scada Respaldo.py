import streamlit as st
import pandas as pd
import folium
from streamlit_folium import folium_static
from folium.plugins import Fullscreen
from sqlalchemy import create_engine
import psycopg2
import json
import urllib.parse
from datetime import datetime
from streamlit_autorefresh import st_autorefresh
import base64
import hashlib
import bcrypt
import time
import urllib.parse
from datetime import datetime, timedelta
import plotly.graph_objects as go
from folium.plugins import MousePosition, LocateControl
from streamlit_folium import st_folium
import locale
from shapely import wkt
import geopandas as gpd
import re
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
from sqlalchemy.exc import OperationalError
import pytz
from datetime import datetime
from sqlalchemy import create_engine, text
from cryptography.fernet import Fernet
import altair as alt


st.set_page_config(
    page_title="Sistema Scada", 
    page_icon="https://www.miaa.mx/favicon.ico", 
    layout="wide",
    initial_sidebar_state="expanded"
)



# 0.1. INICIALIZACIÓN DE ESTADOS
if "autenticado" not in st.session_state:
  query_params = st.query_params
  if query_params.get("access") == "granted":
    st.session_state.autenticado = True
    st.session_state.rol = query_params.get("role", "usuario")
  else:
    st.session_state.autenticado = False

if "fase_carga" not in st.session_state:
  st.session_state.fase_carga = False

# 0.2. FUNCIONES DE BASE DE DATOS (REFORZADAS)


@st.cache_resource
def get_mysql_telemetria_engine():
  try:
    c = st.secrets["mysql_telemetria"]
    pwd = urllib.parse.quote_plus(c["password"])
    engine = create_engine(
        f"mysql+mysqlconnector://{c['user']}:{pwd}@{c['host']}/{c['database']}",
        pool_recycle=3600,
        pool_pre_ping=True,
    )
    return engine
  except Exception as e:
    st.error(f"⚠️ ERROR CRÍTICO DE CONEXIÓN: {e}")
    return None


# --- LLAVE DE CIFRADO FIJA Y SEGURA ---
SECRET_FERNET_KEY = b"12345678901234567890123456789012"


def get_fernet_cipher():
  try:
    key = st.secrets["security"]["fernet_key"].encode()
  except Exception:
    key = base64.urlsafe_b64encode(hashlib.sha256(SECRET_FERNET_KEY).digest())
  return Fernet(key)


def encriptar_pwd(password_plana):
  try:
    f = get_fernet_cipher()
    return f.encrypt(password_plana.encode()).decode()
  except Exception:
    return password_plana


def desencriptar_pwd(password_cifrada):
  try:
    f = get_fernet_cipher()
    return f.decrypt(password_cifrada.encode()).decode()
  except Exception:
    return password_cifrada


def verificar_credenciales(usuario_input, password_input):
  try:
    engine = get_mysql_telemetria_engine()
    if engine is None:
      return None

    query = text(
        "SELECT password, tipo_usuario FROM usuarios WHERE usuario = :usr"
    )
    with engine.connect() as conn:
      df_user = pd.read_sql(query, conn, params={"usr": usuario_input})

    if df_user.empty:
      return None

    pwd_almacenada = str(df_user["password"].iloc[0])
    tipo_usuario = df_user["tipo_usuario"].iloc[0]

    pwd_decifrada = desencriptar_pwd(pwd_almacenada)

    if str(password_input) == pwd_decifrada or str(
        password_input
    ) == str(pwd_almacenada):
      return tipo_usuario

    return None
  except Exception as e:
    st.error(f"Error al consultar usuario: {e}")
    return None


# 0.3. ESTILO VISUAL HUD AJUSTADO
st.markdown(
    """
<style>
    /* Configuración base */
    .stApp { background-color: #050a10 !important; }
    .block-container { padding: 0 !important; max-width: 100% !important; }
    header, footer { visibility: hidden !important; }
    
    /* HUD Visual Elements */
    .visual-core { position: relative; width: 480px; height: 480px; margin: auto; }
    .ring { position: absolute; border-radius: 50%; border: 4px solid transparent; animation: spin var(--d) linear infinite; }
    .r1 { width: 100%; height: 100%; border-top: 8px solid #00d4ff; border-bottom: 8px solid #00d4ff; --d: 4s; }
    .r2 { width: 78%; height: 78%; top: 11%; left: 11%; border: 3px dashed #00d4ff; --d: 8s; animation-direction: reverse; }
    .center-logo { position: absolute; top: 50%; left: 50%; transform: translate(-50%, -50%); text-align: center; }
    .logo-miaa { width: 190px; filter: drop-shadow(0 0 15px #00d4ff); }
    
    /* Login Box */
    .login-box { 
        background: rgba(0, 212, 255, 0.05); 
        border-left: 8px solid #00d4ff; 
        padding: 30px; 
        margin-top: 50px;
        max-width: 320px;
        margin-left: 0;
    }
    
    @keyframes spin { 100% { transform: rotate(360deg); } }
    
    /* --- ESTILO INTEGRADO PARA INPUTS --- */
    div[data-testid="stTextInputRootElement"] {
        background-color: #0d1b2a !important;
        border: 1px solid #1f4068 !important;
        border-radius: 0px !important;
        padding: 0px 10px !important; 
        height: 40px !important;
        box-shadow: none !important;
    }
    
    .stTextInput input { 
        background-color: transparent !important; 
        color: #00d4ff !important; 
        border: none !important;
        height: 100% !important;
        font-family: 'Courier New', monospace;
        font-size: 15px !important;
        padding: 0 !important;
    }
    
    div[data-testid="stTextInputRootElement"]:focus-within {
        border: 1px solid #00d4ff !important;
        box-shadow: none !important;
    }
    
    /* Botones */
    .stButton button { 
        background: #00d4ff !important; 
        color: #050a10 !important; 
        font-weight: bold !important; 
        width: 100%; 
        height: 45px; 
        border: none !important;
        border-radius: 0px !important;
    }
    
    div[data-testid="stForm"] {
        border: none !important;
        padding: 0 !important;
    }
</style>
""",
    unsafe_allow_html=True,
)

# 0.4. LÓGICA DE INTERFAZ
if not st.session_state.autenticado:
  col_esp1, col_vis, col_log, col_esp2 = st.columns([0.1, 1.8, 2, 1.1])

  with col_vis:
    st.markdown(
        '<div style="height: 12vh;"></div>', unsafe_allow_html=True
    )
    st.markdown(
        f"""
        <div class="visual-core">
            <div class="ring r1"></div><div class="ring r2"></div>
            <div class="center-logo">
                <img src="https://raw.githubusercontent.com/Miaa-Aguascalientes/Logos/38504978c8f77a4dac38ad476f74dbdee6af2cad/LogoMIAA.svg" class="logo-miaa">
                <h2 style="color:#00d4ff; font-family:Orbitron; font-size:-400px; letter-spacing:5px; margin-top:-35px;"></h2>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

  with col_log:
    st.markdown(
        '<div style="height: 20vh;"></div>', unsafe_allow_html=True
    )

    if not st.session_state.fase_carga:
      st.markdown('<div class="login-box">', unsafe_allow_html=True)
      st.markdown(
          '<h2 style="color:#00d4ff; font-size:18px;">// INGRESE SUS'
          " CREDENCIALES</h2>",
          unsafe_allow_html=True,
      )

      with st.form("login_form", clear_on_submit=False):
        u = st.text_input("USUARIO", key="u_login")
        p = st.text_input("PASSWORD", type="password", key="p_login")

        submit_button = st.form_submit_button("ACCEDER AL SISTEMA")

        if submit_button:
          rol = verificar_credenciales(u, p)
          if rol:
            st.session_state.temp_rol = rol
            st.session_state.fase_carga = True
            st.rerun()
          else:
            st.error("❌ ACCESO DENEGADO")
      st.markdown("</div>", unsafe_allow_html=True)

    else:
      st.markdown('<div class="login-box">', unsafe_allow_html=True)
      st.markdown(
          '<h2 style="color:#00d4ff; font-size:18px;">// CARGANDO SCADA...</h2>',
          unsafe_allow_html=True,
      )
      prog = st.progress(0)
      status = st.empty()

      tareas = [
          ("Conectando DB", "get_mysql_telemetria_engine"),
          ("Sectores", "cargar_sectores_poligonos"),
          ("Pozos", "cargar_mapa_pozos_desde_db"),
          ("Tanques", "cargar_tanques_desde_db"),
          ("Rebombeos", "cargar_rebombeos_desde_db"),
      ]

      for i, (nombre, func) in enumerate(tareas):
        status.write(f"Cargando {nombre}...")
        if func in globals():
          try:
            globals()[func]()
          except Exception as e:
            st.warning(f"Error en {nombre}: {e}")
        prog.progress((i + 1) / len(tareas))
        time.sleep(0.4)

      st.cache_data.clear()
      st.cache_resource.clear()
      st.session_state.autenticado = True
      st.session_state.rol = st.session_state.temp_rol
      st.session_state.fase_carga = False
      st.rerun()
      st.markdown("</div>", unsafe_allow_html=True)

  st.stop()

# 1.  SECCION---------------------------------------------------------------------------1. CONFIGURACIÓN DE PÁGINA ----------------------------------------------------------------------------------------------------------
params = st.query_params
sector_seleccionado = params.get("sector", None)

if sector_seleccionado:
    titulo_pestaña = f"MIAA - Estado de Sector: {sector_seleccionado}"
else:
    titulo_pestaña = "MIAA - Estado de Pozos"

st.set_page_config(
    page_title=titulo_pestaña, 
    page_icon="https://www.miaa.mx/favicon.ico", 
    layout="wide", 
    initial_sidebar_state="expanded"
)
count = st_autorefresh(interval=300000, limit=1000, key="scada_refresh")

# 2.  SECCION------------------------------------------------------------------------------2. FUNCIONES DE CONEXIÓN ------------------------------------------------------------------------------------------------------

from sqlalchemy import create_engine, event # Asegúrate de importar 'event' aquí

# 2.1. Secretos de la base de datos de SCADA
@st.cache_resource
def get_mysql_scada_engine():
    try:
        c = st.secrets["mysql_scada"]
        pwd = urllib.parse.quote_plus(c["password"])
        engine = create_engine(f"mysql+mysqlconnector://{c['user']}:{pwd}@{c['host']}/{c['database']}")
        
        # --- AÑADIR ESTE BLOQUE AQUÍ ---
        @event.listens_for(engine, "connect")
        def set_big_selects(dbapi_connection, connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("SET SESSION SQL_BIG_SELECTS=1;")
            cursor.close()
        # -------------------------------
        
        with engine.connect() as conn: pass 
        return engine
    except Exception as e:
        st.error(f"Error al conectar a la BD: {e}")
        return None

# 2.2. Secretos de la base de datos de Telemetria 2
@st.cache_resource
def get_mysql_telemetria_engine():
    try:
        c = st.secrets["mysql_telemetria"]
        pwd = urllib.parse.quote_plus(c["password"])
        engine = create_engine(f"mysql+mysqlconnector://{c['user']}:{pwd}@{c['host']}/{c['database']}")
        with engine.connect() as conn: pass 
        return engine
    except: return None

# 2.3. Secretos de la base de datos de POSTGRES
@st.cache_resource
def get_postgres_conn():
    try: 
        # Simplemente crea y retorna el objeto de conexión
        conn = psycopg2.connect(**st.secrets["postgres"])
        return conn
    except Exception as e: 
        st.error(f"Error de conexión Postgres: {e}")
        return None
        
 # 2.4. Funcion para cargar el ultimo dato de SCADA
def cargar_datos_scada(lista_tags):
    engine = get_mysql_scada_engine()
    if not engine or not lista_tags: return {}
    try:
      
        tags_str = "', '".join(lista_tags)
        query = f"""
            SELECT r.NAME, h.VALUE, h.FECHA 
            FROM VfiTagNumHistory_Ultimo h 
            JOIN VfiTagRef r ON h.GATEID = r.GATEID 
            WHERE r.NAME IN ('{tags_str}') 
            AND h.FECHA = (SELECT MAX(FECHA) FROM VfiTagNumHistory_Ultimo WHERE GATEID = h.GATEID)
        """
        df = pd.read_sql(query, engine)
        
        return {row['NAME']: (row['VALUE'], row['FECHA'].strftime('%d/%m %H:%M') if row['FECHA'] else "N/A") for _, row in df.iterrows()}
    except Exception as e:
        return {}

# 2.5. Funcion para optener los ultimos 7 dias de valores de SCADA
def obtener_historia_7_dias(tag_name):
    engine = get_mysql_scada_engine()
    if not engine or not tag_name: return pd.DataFrame()
    try:
        query = f"""
            SELECT h.FECHA, h.VALUE 
            FROM vfitagnumhistory h
            JOIN VfiTagRef r ON h.GATEID = r.GATEID
            WHERE r.NAME = '{tag_name}'
            AND h.FECHA >= DATE_SUB(NOW(), INTERVAL 7 DAY)
            ORDER BY h.FECHA ASC
        """
        df = pd.read_sql(query, engine)
        df['FECHA'] = pd.to_datetime(df['FECHA']) 
        return df
    except:
        return pd.DataFrame()
        
# 2.6. Funcion para optener los poligonos de los sectores y sus demas campos
@st.cache_data(ttl=3600)
def cargar_sectores_poligonos():
    # Obtenemos una conexión fresca
    conn = psycopg2.connect(**st.secrets["postgres"])
    if not conn:
        return []
    try:
        query = """
            SELECT fid,
                   sector,
                   "Pozos_Sector",
                   "Cantidad_Pozos",
                   "AREA",
                   "USUARIOS",
                   "USU_DOM",
                   "POB_2025",
                   "Q_PROD",
                   "VOL_PROD-MES",
                   "LONG_RED",
                   "CONS_PROM",
                   "VOL_FACT",
                   "DOM_A",
                   "DOM_B",
                   "DOM_C",
                   "COMERCIAL",
                   "FALTAS_AGUA",
                   "FUGAS",
                   "DOTACION",
                   "BAL_VOL",
                   "EF",
                   "ANF",
                   "IMP-FACT_US",
                   "PERD_US_MES",
                   "PERD_HAB_DIA",
                   "NIV_MOROSIDAD",
                   "FA_USUARIO",
                   "FUGAS_KM",
                   ST_AsGeoJSON(ST_Transform(geom, 4326)) AS geo
            FROM "Sectorizacion"."sectores_hidr"
        """
        # Leemos los datos
        df = pd.read_sql(query, conn)
        return df.to_dict('records')
    except Exception as e:
        st.error(f"Error al cargar sectores: {e}")
        return []
    finally:
        conn.close()

# Función corregida para leer el campo 'geom' directamente
@st.cache_data(ttl=3600)
def get_todas_las_colonias():
    query = """
        SELECT ST_AsText(geom) as geom_wkt, Pozos, Col_atl, Sector, Distrito, Supervisor,
               Pozo_1, Afectacion_1, Pozo_2, Afectacion_2, 
               Pozo_3, Afectacion_3, Pozo_4, Afectacion_4, 
               Pozo_5, Afectacion_5, Pozo_6, Afectacion_6, 
               Pozo_7, Afectacion_7, Pozo_8, Afectacion_8, 
               Pozo_9, Afectacion_9, Pozo_10, Afectacion_10 
        FROM Diccionario_colonias
    """
    try:
        df = pd.read_sql(query, get_mysql_telemetria_engine())
        if not df.empty and df['geom_wkt'].iloc[0] is not None:
            df['geometry'] = df['geom_wkt'].apply(wkt.loads)
            gdf = gpd.GeoDataFrame(df, geometry='geometry')
            gdf.set_crs(epsg=32613, inplace=True)
            return gdf.to_crs(epsg=4326)
    except Exception as e:
        st.error(f"Error cargando polígonos: {e}")
    return None

@st.cache_data(ttl=3600)
def get_todos_los_sectores_geo():
    query = """
        SELECT ST_AsText(geom) as geom_wkt, Sector, Pozos, Col_atl,
               Pozo_1, Afectacion_1, Pozo_2, Afectacion_2, 
               Pozo_3, Afectacion_3, Pozo_4, Afectacion_4, 
               Pozo_5, Afectacion_5, Pozo_6, Afectacion_6, 
               Pozo_7, Afectacion_7, Pozo_8, Afectacion_8, 
               Pozo_9, Afectacion_9, Pozo_10, Afectacion_10,
               Pozo_11, Afectacion_11, Pozo_12, Afectacion_12 
        FROM Diccionario_sectores
    """
    try:
        df = pd.read_sql(query, get_mysql_telemetria_engine())
        if not df.empty and 'geom_wkt' in df.columns and df['geom_wkt'].iloc[0] is not None:
            df['geometry'] = df['geom_wkt'].apply(wkt.loads)
            gdf = gpd.GeoDataFrame(df, geometry='geometry')
            gdf.set_crs(epsg=32613, inplace=True)
            return gdf.to_crs(epsg=4326)
    except Exception as e:
        st.error(f"Error cargando polígonos de sectores: {e}")
    return None

@st.cache_data(ttl=60)
def obtener_pozos_con_incidencias_hoy():
    engine = get_mysql_scada_engine()
    if engine is None:
        return {}
    try:
        query = """
            SELECT NUM_POZO, DIAGNOSTICO_FALLA, ESTATUS 
            FROM vw_incidencias_en_pozos 
            WHERE ESTATUS != 'CERRADA'
        """
        df_inc = pd.read_sql(query, engine)
        dic_incidencias = {}
        for _, row in df_inc.iterrows():
            val = row['NUM_POZO']
            if pd.notna(val):
                # CORRECCIÓN: Conservamos letras, números y guiones medios (ej. P-087A, R-087)
                id_limpio = str(val).strip().upper()
                if id_limpio:
                    diagnostico = row['DIAGNOSTICO_FALLA'] or 'Sin diagnóstico'
                    dic_incidencias[id_limpio] = diagnostico
        return dic_incidencias
    except Exception as e:
        return {}
    
def _obtener_color_estado_inc(info_incidencia, estatus=""):
    est = str(estatus).strip().upper()
    if not est and isinstance(info_incidencia, dict):
        est = str(info_incidencia.get("estatus", info_incidencia.get("estado", ""))).strip().upper()
    if "EN PROCESO" in est:
        return "#ffff00"
    if "PENDIENTE" in est:
        return "#ff4d4d"
    return "#ff4d4d"    

def calcular_color_colonia(props, pozos_con_incidencia):
    suma_afectacion = 0.0
    tiene_incidencia_activa = False
    
    for i in range(1, 11):
        pozo_col = props.get(f'Pozo_{i}')
        afectacion_col = props.get(f'Afectacion_{i}')
        
        if pozo_col is not None:
            # Normalización robusta con y sin guion (ej. P087A / P-087A)
            id_p_limpio = str(pozo_col).strip().upper()
            id_p_con_guion = re.sub(r'^([A-Z]+)(\d+)([A-Z]*)$', r'\1-\2\3', id_p_limpio)
            id_p_sin_guion = id_p_limpio.replace('-', '')
            
            if (id_p_limpio in pozos_con_incidencia or 
                id_p_con_guion in pozos_con_incidencia or 
                id_p_sin_guion in pozos_con_incidencia):
                
                tiene_incidencia_activa = True
                if pd.notna(afectacion_col):
                    try:
                        val_str = str(afectacion_col).replace('%', '').strip()
                        val_afect = float(val_str)
                        # ⚠️ CAMBIO CLAVE: Sumar los porcentajes en lugar de buscar el máximo
                        suma_afectacion += val_afect
                    except:
                        pass

    if not tiene_incidencia_activa:
        return '#3498DB', 0  # Azul para colonias sin afectación activa

    if tiene_incidencia_activa and suma_afectacion == 0:
        return '#FFA500', 1  

    # Rangos de color según la afectación acumulada total
    if 76 <= suma_afectacion <= 100:
        return '#FF0000', suma_afectacion  # Rojo
    elif 51 <= suma_afectacion <= 75:
        return '#FFFF00', suma_afectacion  # Amarillo
    elif 31 <= suma_afectacion <= 50:
        return '#FFA500', suma_afectacion  # Naranja
    elif 1 <= suma_afectacion <= 30:
        return '#69ADDD', suma_afectacion  # Naranja bajito
    else:
        return '#FF0000', suma_afectacion  # Por si supera el 100%

def calcular_color_sector(props, pozos_con_incidencia):
    suma_afectacion = 0.0
    tiene_incidencia_activa = False
    
    for i in range(1, 11):
        pozo_col = props.get(f'Pozo_{i}')
        afectacion_col = props.get(f'Afectacion_{i}')
        
        if pozo_col is not None:
            id_p_limpio = str(pozo_col).strip().upper()
            id_p_con_guion = re.sub(r'^([A-Z]+)(\d+)([A-Z]*)$', r'\1-\2\3', id_p_limpio)
            id_p_sin_guion = id_p_limpio.replace('-', '')
            
            if (id_p_limpio in pozos_con_incidencia or 
                id_p_con_guion in pozos_con_incidencia or 
                id_p_sin_guion in pozos_con_incidencia):
                
                tiene_incidencia_activa = True
                if pd.notna(afectacion_col):
                    try:
                        val_str = str(afectacion_col).replace('%', '').strip()
                        val_afect = float(val_str)
                        suma_afectacion += val_afect
                    except:
                        pass

    # Colores exactamente iguales a los de las colonias:
    if not tiene_incidencia_activa:
        return '#3498DB', 0  # Azul estándar para sectores sin afectación

    if tiene_incidencia_activa and suma_afectacion == 0:
        return '#FFA500', 1  

    if 76 <= suma_afectacion <= 100:
        return '#FF0000', suma_afectacion  # Rojo
    elif 51 <= suma_afectacion <= 75:
        return '#FFFF00', suma_afectacion  # Amarillo
    elif 31 <= suma_afectacion <= 50:
        return '#FFA500', suma_afectacion  # Naranja
    elif 1 <= suma_afectacion <= 30:
        return '#69ADDD', suma_afectacion  # Azul Claro
    else:
        return '#FF0000', suma_afectacion

# 2.7. Funcion para cambiar el formato de horas
def formato_hora(decimal):
    try:
        if decimal == "N/A" or decimal is None: return "00:00"
        horas = int(float(decimal))
        minutos = int((float(decimal) - horas) * 60)
        return f"{horas:02d}:{minutos:02d}"
    except:
        return "00:00"

# 2.8. Funcion para el color de los sectores
def get_blink_icon(color):
    return f"""
    <div style="
        width: 8px; height: 8px; 
        background-color: {color}; 
        border-radius: 50%; 
        box-shadow: 0 0 8px {color};
        animation: blinker 1s linear infinite;">
    </div>
    <style>
    @keyframes blinker {{ 50% {{ opacity: 0.2; }} }}
    </style>
    """

@st.cache_data(ttl=60)
def obtener_pozos_con_incidencias_hoy():
    engine = get_mysql_scada_engine()
    if engine is None:
        return {}
    try:
        query = """
            SELECT NUM_POZO, DIAGNOSTICO_FALLA, ESTATUS 
            FROM vw_incidencias_en_pozos 
            WHERE ESTATUS != 'CERRADA'
        """
        df_inc = pd.read_sql(query, engine)
        dic_incidencias = {}
        for _, row in df_inc.iterrows():
            val = row['NUM_POZO']
            if pd.notna(val):
                id_limpio = str(val).strip().upper()
                if id_limpio:
                    diagnostico = str(row['DIAGNOSTICO_FALLA']).strip() if pd.notna(row['DIAGNOSTICO_FALLA']) and str(row['DIAGNOSTICO_FALLA']).strip() else 'Sin diagnóstico'
                    estatus = str(row['ESTATUS']).strip().upper() if pd.notna(row['ESTATUS']) else ''
                    payload = {
                        "diagnostico": diagnostico,
                        "estatus": estatus
                    }
                    id_con_guion = re.sub(r'^([A-Z]+)(\d+)([A-Z]*)$', r'\1-\2\3', id_limpio)
                    id_sin_guion = id_limpio.replace('-', '')

                    for clave in {id_limpio, id_con_guion, id_sin_guion}:
                        if clave:
                            dic_incidencias[clave] = payload
        return dic_incidencias
    except Exception as e:
        return {}

# 3. SECCION -------------------------------------------------------------------------------- 3. CARGA DE DATOS DE DICCIONARIOS -------------------------------------------------------------------------------------------

# 3.1 Funcion para optener la base de datos Diccionario_de_pozos  
@st.cache_data(ttl=3600) 
def cargar_mapa_pozos_desde_db():
    engine = get_mysql_telemetria_engine()
    if not engine: return {}
    try:
        query = "SELECT * FROM Diccionario_de_pozos"
        df_pozos = pd.read_sql(query, engine)
        
        nuevo_mapa = {}
        for _, row in df_pozos.iterrows():
            try:
                coords_str = str(row['coord']).strip().replace('(', '').replace(')', '')
                lat, lon = map(float, coords_str.split(','))
                coords = (lat, lon)
            except: continue

            nuevo_mapa[row['Pozos']] = {
                "coord": coords,
                "bomba": row['bomba'],
                "caudal": row['caudal'],
                "presion": row['presion'],
                "sumergencia": row['sumergencia'],
                "nivel_dinamico": row['nivel_dinamico'],
                "nivel_tanque": row['nivel_tanque'],
                "columna": row['columna'],
                "h_arranque": row['H_arranque'],
                "h_paro": row['H_paro'],
                "voltajes_l": [row['voltaje_L1'], row['voltaje_L2'], row['voltaje_L3']],
                "amperajes_l": [row['amperaje_L1'], row['amperaje_L2'], row['amperaje_L3']],
                "totalizado": row['totalizado']
            }
        return nuevo_mapa
    except:
        return {}

# 3.2. Funcion para optener la base de datos Diccionario_de_tanques
@st.cache_data(ttl=3600)
def cargar_tanques_desde_db():
    engine = get_mysql_telemetria_engine()
    if not engine: return {}
    try:
        query = "SELECT * FROM Diccionario_de_tanques"
        df_tq = pd.read_sql(query, engine)
        
        nuevo_mapa_tq = {}
        for _, row in df_tq.iterrows():
            try:

                coords_str = str(row['coord']).strip().replace('(', '').replace(')', '')
                lat, lon = map(float, coords_str.split(','))
                
                n_max = float(row['Nivel_max']) if row.get('Nivel_max') is not None else 1.0
                if n_max <= 0: n_max = 1.0

                nuevo_mapa_tq[row['TQ']] = {
                    "nombre": row['Nombre_tq'],
                    "coord": (lat, lon),
                    "tag_nivel": row['nivel_tanque'],
                    "nivel_max": n_max,
                    "sitios": row['Sitios']
                }
            except: continue
        return nuevo_mapa_tq
    except: return {}
        
# 3.3. Funcion para optener la base de datos Diccionario_de_rebombeos
@st.cache_data(ttl=3600)
def cargar_rebombeos_desde_db():
    engine = get_mysql_telemetria_engine()
    if not engine: return {}
    try:
        query = "SELECT * FROM Diccionario_de_rebombeos"
        df_rb = pd.read_sql(query, engine)
        
        nuevo_mapa_rb = {}
        for _, row in df_rb.iterrows():
            try:
                coords_str = str(row['coord']).strip().replace('(', '').replace(')', '')
                lat, lon = map(float, coords_str.split(','))
                
                nuevo_mapa_rb[row['Rebombeo']] = {
                    "nombre": row['Nombre_rebombeo'],
                    "coord": (lat, lon),
                    "telemetria": row['Telemetria'],
                    "presion": row['presion'],
                    "nivel_tanque": row['nivel_tanque'],
                    "voltajes_l": [row['voltaje_L1'], row['voltaje_L2'], row['voltaje_L3']],
                    "amperajes_l": [row['amperaje_L1'], row['amperaje_L2'], row['amperaje_L3']]
                }
            except: continue
        return nuevo_mapa_rb
    except: return {}

# 3.4. Funcion para optener los puntos de control de la base de datos Diccionario_puntos_de_control
@st.cache_data(ttl=5)
def cargar_puntos_de_control_desde_db():
    engine = get_mysql_telemetria_engine()
    if not engine: return {}
    try:
        df = pd.read_sql("SELECT * FROM Diccionario_puntos_de_control", engine)
        d_res = {}
        for _, r in df.iterrows():
            try:
                raw_c = str(r['coord']).replace('(', '').replace(')', '').replace(' ', '').strip()
                lat_s, lon_s = raw_c.split(',')
                
                # Obtenemos la serie
                id_reg_val = r.get('Serie', r.get('Registrador', 'ID'))
                
                d_res[str(id_reg_val)] = {
                    "nombre": str(r.get('Domicilio', r.get('Nombre_registrador', 'S/N'))),
                    "coord": [float(lat_s), float(lon_s)],
                    "sector": str(r['Sector']).split('.')[0].strip(),
                    "tag_p1": r.get('Presion_1'), 
                    "tag_p2": r.get('Presion_2'), 
                    "tag_q": r.get('Caudal'),     
                    "tag_vbat": r.get('bateria'), 
                    "tag_idx": r.get('indice'),
                    # --- CRUCIAL: Agregamos la Serie aquí para que el marcador la vea ---
                    "Serie": str(id_reg_val) 
                }
            except Exception as e:
                continue
        return d_res
    except Exception as e:
        return {}

# 3.5. Funcion para optener los puntos de criticos de la base de datos Diccionario_puntos_criticos
@st.cache_data(ttl=5)
def cargar_puntos_criticos_desde_db():
    engine = get_mysql_telemetria_engine()
    if not engine: return {}
    try:
        df = pd.read_sql("SELECT * FROM Diccionario_puntos_criticos", engine)
        d_res = {}
        for _, r in df.iterrows():
            try:
                raw_c = str(r['coord']).replace('(', '').replace(')', '').replace(' ', '').strip()
                lat_s, lon_s = raw_c.split(',')
                id_reg = r.get('Serie', r.get('Registrador', 'ID'))
                
                # CORRECCIÓN AQUÍ: Guardar explícitamente 'Domicilio'
                d_res[str(id_reg)] = {
                    "nombre": str(r.get('Colonia', 'S/C')), # Usamos Colonia para el nombre interno
                    "Domicilio": str(r.get('Domicilio', 'Sin Domicilio')), # <--- CLAVE NUEVA
                    "coord": [float(lat_s), float(lon_s)],
                    "sector": str(r['Sector']).split('.')[0].strip(),
                    "tag_p1": r.get('Presion_1'),
                    "tag_q": r.get('Caudal'),        
                }
            except Exception as e:
                continue
        return d_res
    except Exception as e:
        return {}
        
# 3.4. Funcion para optener las valvulas reductoras de presion de la base de datos Diccionario_vrp
@st.cache_data(ttl=5)
def cargar_vrp_desde_db():
    engine = get_mysql_telemetria_engine()
    if not engine: return {}
    try:
        df = pd.read_sql("SELECT * FROM Diccionario_vrp", engine)
        d_res = {}
        for _, r in df.iterrows():
            try:
                raw_c = str(r['coord']).replace('(', '').replace(')', '').replace(' ', '').strip()
                lat_s, lon_s = raw_c.split(',')
                
                # Obtenemos el valor de la serie
                id_val = r.get('Serie', 'ID_VRP')
                
                d_res[str(id_val)] = {
                    "nombre": str(r.get('Domicilio', 'S/N')),
                    "coord": [float(lat_s), float(lon_s)],
                    "sector": str(r['Sector']).split('.')[0].strip(),
                    "tag_p1": r.get('Presion_1'),
                    "tag_p2": r.get('Presion_2'),
                    "tag_q": r.get('Caudal'),
                    # --- AGREGAMOS ESTA LÍNEA ---
                    "Serie": str(id_val)
                }
            except: continue
        return d_res
    except: return {}

# 3.5. Funcion para optener los macromedidores desde la base de datos

@st.cache_data(ttl=3600)
def cargar_medidores_desde_db():
    engine = get_mysql_telemetria_engine()
    if not engine: return {}
    try:
        # Consulta modificada para obtener la fecha más reciente por medidor
        # Agrupamos por Medidor para obtener el último registro de cada uno
        query = """
            SELECT Medidor, Nombre, Lat, Lon, Flujo, Presion, Consumo, MAX(FECHA) as UltimaFecha 
            FROM MACROMEDIDORES 
            GROUP BY Medidor
        """
        df = pd.read_sql(query, engine)
        
        datos_medidores = {}
        for _, row in df.iterrows():
            datos_medidores[row['Medidor']] = {
                "nombre": row['Nombre'],
                "coord": (float(row['Lat']), float(row['Lon'])),
                "flujo": row['Flujo'],
                "presion": row['Presion'],
                "consumo": row['Consumo'],
                "ultima_fecha": pd.to_datetime(row['UltimaFecha']) # Convertimos a formato fecha
            }
        return datos_medidores
    except Exception as e:
        st.error(f"Error al cargar datos: {e}")
        return {}
        
# 3.6. Funcion para optener las incidencias
@st.cache_data(ttl=60)
def get_data():
    engine = get_mysql_scada_engine()
    
    if engine is None:
        st.error("No se pudo establecer conexión.")
        return pd.DataFrame()
        
    try:
        # AQUÍ ES DONDE AGREGAS TODOS LOS CAMPOS QUE QUIERAS TRAER
        query = """
            SELECT NUM_POZO, COLONIA, FECHA_HORA_INICIO, FECHA_HORA_FIN, 
                   DIAGNOSTICO_FALLA, TIEMPO_ESTIMADO_ATENCION, RESPONSABLE, ESTATUS 
            FROM vw_incidencias_en_pozos 
            ORDER BY FECHA_HORA_INICIO DESC
        """
        df = pd.read_sql(query, engine)
        return df
    except Exception as e:
        st.error(f"Error: {e}")
        return pd.DataFrame()
        
# 3.7. Funcion para optener las colonias del diccionario de colonias        
@st.cache_data(ttl=60)
def get_diccionario_completo():
    try:
        # Asegúrate de que get_engine_telemetria() esté disponible en tu archivo
        query = "SELECT Pozos, Col_atl, Sector, Distrito, Supervisor, ST_AsText(geom) as geom_wkt FROM Diccionario_colonias"
        return pd.read_sql(query, get_mysql_telemetria_engine())
    except Exception as e:
        st.error(f"Error en get_diccionario_colonias: {e}")
        return pd.DataFrame()
        
# 3.8. Funcion para optener las colonias del diccionario de colonias
@st.cache_data(ttl=60)
def get_geometries(num_pozo):
    numero_limpio = re.sub(r'\D', '', str(num_pozo))
    busqueda = numero_limpio if numero_limpio else str(num_pozo)
    
    # La consulta ya trae los campos, vamos a asegurarnos de que no se pierdan
    query = f"""
    SELECT ST_AsText(geom) as geom_wkt, Col_atl, Sector, Distrito, Supervisor 
    FROM Diccionario_colonias 
    WHERE Pozos LIKE '%%{busqueda}%%'
    """
    
    try:
        df = pd.read_sql(query, get_mysql_telemetria_engine())
        if not df.empty and df['geom_wkt'].iloc[0] is not None:
            df['geometry'] = df['geom_wkt'].apply(wkt.loads)
            gdf = gpd.GeoDataFrame(df, geometry='geometry')
            gdf.set_crs(epsg=32613, inplace=True)
            # Retornamos el gdf con las columnas intactas
            return gdf.to_crs(epsg=4326)
    except Exception as e:
        st.error(f"Error en BD: {e}")
    return None

# 4. SECCION -------------------------------------------------------------------------------- 4. GRAFICAR LOS TANQUES EN EL POPUP --------------------------------------------------------------------
params = st.query_params
tag_a_graficar = params.get("graficar_tanque", None)
nombre_tq = params.get("nombre", "Tanque")

if tag_a_graficar:
    import datetime
    import plotly.express as px
    import pandas as pd
    import plotly.graph_objects as go
    
    st.title(f"📊 Análisis de Nivel: {nombre_tq}")
    
    # 4.1. FILTROS DE FECHA ---
    col_f1, col_f2 = st.columns([1, 2])
    with col_f1:
        opcion_fecha = st.selectbox(
            "Selecciona un rango:",
            ["Hoy", "Esta Semana", "Últimos 14 días", "Este Mes", "Personalizado"],
            index=3, # <--- CAMBIO: Ahora selecciona 'Últimos 14 días' por defecto
            key="pop_selector_final_v8"
        )

    hoy = datetime.date.today()
    
    # 4.2. Lógica de selección de fechas
    if opcion_fecha == "Hoy":
        fecha_inicio = hoy
        fecha_fin = hoy
    elif opcion_fecha == "Esta Semana":
        fecha_inicio = hoy - datetime.timedelta(days=hoy.weekday())
        fecha_fin = hoy
    elif opcion_fecha == "Últimos 14 días":
        fecha_inicio = hoy - datetime.timedelta(days=14)
        fecha_fin = hoy
    elif opcion_fecha == "Este Mes":
        fecha_inicio = hoy.replace(day=1)
        fecha_fin = hoy
    else: 
        with col_f2:
            rango = st.date_input("Periodo:", value=(hoy - datetime.timedelta(days=7), hoy), max_value=hoy, key="pop_cal_v8")
            fecha_inicio, fecha_fin = rango if isinstance(rango, tuple) and len(rango)==2 else (hoy, hoy)

    # 4.3. CONSULTA A LA BASE DE DATOS
    try:
        engine = get_mysql_scada_engine()
        f_desde = f"{fecha_inicio} 00:00:00"
        f_hasta = f"{fecha_fin} 23:59:59"
        
        query = f"""
            SELECT h.FECHA, h.VALUE 
            FROM vfitagnumhistory h
            JOIN VfiTagRef r ON h.GATEID = r.GATEID
            WHERE r.NAME = '{tag_a_graficar}'
            AND h.FECHA BETWEEN '{f_desde}' AND '{f_hasta}'
            ORDER BY h.FECHA ASC
        """
        
        df_hist = pd.read_sql(query, engine)

        if not df_hist.empty:
            df_hist['FECHA'] = pd.to_datetime(df_hist['FECHA'])
            df_hist['VALUE'] = df_hist['VALUE'].round(2)
            
            # 4.4. CREACIÓN DEL GRÁFICO DE ÁREA DESVANECIDA
            fig = go.Figure()

            fig.add_trace(go.Scatter(
                x=df_hist['FECHA'],
                y=df_hist['VALUE'],
                mode='lines+markers',
                line=dict(color='#00d4ff', width=2),
                marker=dict(size=4, color='#00d4ff'),
                fill='tozeroy',
                fillcolor='rgba(0, 212, 255, 0.2)', # Efecto desvanecido
                hovertemplate="<b>%{y:.2f} m</b><extra></extra>"
            ))

            # 1. Definimos las fechas de tus líneas y el diccionario de traducción
            dias_es = {0: 'Lun', 1: 'Mar', 2: 'Mié', 3: 'Jue', 4: 'Vie', 5: 'Sáb', 6: 'Dom'}
            meses_es = {1: 'Ene', 2: 'Feb', 3: 'Mar', 4: 'Abr', 5: 'May', 6: 'Jun', 
                        7: 'Jul', 8: 'Ago', 9: 'Sep', 10: 'Oct', 11: 'Nov', 12: 'Dic'}
            fechas_lineas = pd.date_range(start=fecha_inicio, end=fecha_fin, freq='D')

            # 2. Lógica de filtrado dinámico para evitar amontonamiento
            # Si seleccionas muchos días, mostramos solo una etiqueta cada X días
            num_dias = len(fechas_lineas)
            if num_dias > 15:
                paso = 2 if num_dias <= 30 else 5  # Muestra cada 2 días o cada 5
            else:
                paso = 1
            
            # Aplicamos el filtro al rango
            ticks_filtrados = fechas_lineas[::paso]

            # 3. Construimos etiquetas solo para los ticks filtrados
            etiquetas_filtradas = [
                f"{d.strftime('%H:%M')}<br>{dias_es[d.dayofweek]} {d.day}-{meses_es[d.month]}-{d.year}"
                for d in ticks_filtrados
            ]

            # 4. CONFIGURACIÓN DEL EJE X
            fig.update_xaxes(
                tickvals=ticks_filtrados,
                ticktext=etiquetas_filtradas,
                tickangle=0,
                automargin=True,
                showspikes=True,
                spikecolor="gray",
                spikethickness=1,
                spikemode="across",
                spikesnap="cursor",
                spikedash="dash",
                showgrid=True,
                gridcolor='#333'
            )

            fig.update_layout(
                template="plotly_dark",
                hovermode="x unified",
                xaxis_title="Fecha y Hora",
                yaxis_title="Nivel (m)",
                paper_bgcolor='rgba(0,0,0,0)',
                plot_bgcolor='rgba(0,0,0,0)',
                height=600,
                # --- CONFIGURACIÓN DEL EJE X CON RANGE SLIDER ---
                xaxis=dict(
                    rangeslider=dict(
                        visible=True,
                        thickness=0.08
                    ),
                    type="date",
                    showgrid=True,
                    gridcolor='#333'
                ),
                yaxis=dict(
                    tickformat=".2f",
                    showgrid=True,
                    gridcolor='#333'
                ),
                hoverlabel=dict(
                    bgcolor="#1f2c38",
                    font_size=12
                )
            )

            dias_intermedios = pd.date_range(start=fecha_inicio, end=fecha_fin, freq='D')
            
            for dia in dias_intermedios:
                es_lunes = dia.weekday() == 0
                
                # 1. El sombreado gris (la "sombra" detrás de la línea)
                # Usamos un ancho fijo (delta) para que sea una franja pequeña
                delta = pd.Timedelta(hours=1) # Ajusta este valor para hacer la sombra más ancha o angosta
                
                fig.add_vrect(
                    x0=dia - delta,
                    x1=dia + delta,
                    fillcolor="gray",
                    opacity=0.2, # Ajusta esta opacidad para que sea más clara o más oscura
                    layer="below",
                    line_width=0
                )
                
                # 2. La línea punteada encima
                fig.add_vline(
                    x=dia, 
                    line_width=1.5,
                    line_dash="dash",
                    line_color="yellow" if es_lunes else "white",
                    opacity=0.5,
                    layer="above"
                )
                
            st.plotly_chart(fig, use_container_width=True)
            
            with st.expander("Ver tabla de datos detallada"):
                st.dataframe(
                    df_hist[['FECHA', 'VALUE']].sort_values(by='FECHA', ascending=False), 
                    use_container_width=True
                )
        else:
            st.warning(f"No hay datos registrados desde el {f_desde} hasta el {f_hasta}")
            
    except Exception as e:
        st.error(f"Error en la consulta: {e}")
    
    st.stop()

# 4.6. SECCION -------------------------------------------------------------------------------- 5. GRAFICAR LOS POZOS --------------------------------------------------------------------

from plotly.subplots import make_subplots
from datetime import datetime, timedelta
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

params = st.query_params

if "graficar_pozo" in params:
    id_pozo_graf = params["graficar_pozo"]
    nombre_pozo = params.get("nombre", id_pozo_graf)
    
    mapa_pozos_dict = cargar_mapa_pozos_desde_db()
    pozo_info = mapa_pozos_dict.get(id_pozo_graf)

    if not pozo_info:
        st.error(f"❌ No se encontró configuración para el pozo: {id_pozo_graf}")
        st.stop()

    cabecera_placeholder = st.empty()
    
    col_f1, col_f2 = st.columns([2, 2])
    with col_f1:
        opcion_fecha = st.selectbox(
            "Rango de tiempo:", 
            ["Hoy", "Ayer", "Últimos 7 días", "Últimos 14 días", "Este Mes", "Último Mes", "Últimos 3 meses", "Últimos 6 meses", "Personalizado"], 
            index=4, 
            key="fecha_pozo_v8"
        )

    hoy_dt = datetime.now()
# Definimos medianoche como base para todas las comparaciones
    medianoche = hoy_dt.replace(hour=0, minute=0, second=0, microsecond=0)
    f_fin = hoy_dt # Por defecto hasta el momento actual

    if opcion_fecha == "Hoy":
        f_ini = medianoche
    elif opcion_fecha == "Ayer":
        f_ini = (medianoche - timedelta(days=1))
        f_fin = medianoche - timedelta(seconds=1)
    elif opcion_fecha == "Últimos 7 días":
        f_ini = (medianoche - timedelta(days=7))
    elif opcion_fecha == "Últimos 14 días":
        f_ini = (medianoche - timedelta(days=14))
    elif opcion_fecha == "Este Mes":
        f_ini = hoy_dt.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    elif opcion_fecha == "Último Mes":
        f_ini = (hoy_dt.replace(day=1) - timedelta(days=1)).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        f_fin = hoy_dt.replace(day=1, hour=0, minute=0, second=0, microsecond=0) - timedelta(seconds=1)
    elif opcion_fecha == "Últimos 3 meses":
        f_ini = (medianoche - timedelta(days=90))    
    elif opcion_fecha == "Últimos 6 meses":
        f_ini = (medianoche - timedelta(days=180))
    elif opcion_fecha == "Personalizado":
        with col_f2:
            rango = st.date_input("Selecciona el periodo:", value=(hoy_dt.date() - timedelta(days=7), hoy_dt.date()), max_value=hoy_dt.date())
        if isinstance(rango, (list, tuple)) and len(rango) == 2:
            f_ini = datetime.combine(rango[0], datetime.min.time())
            f_fin = datetime.combine(rango[1], datetime.max.time())
        else:
            st.info("Selecciona el rango.")
            st.stop()

    tag_totalizado = str(pozo_info.get('totalizado', '')).strip()
    tag_caudal_real = pozo_info.get('caudal', '')
    tag_nivel_tanque = pozo_info.get('nivel_tanque', '')
    tag_presion_real = pozo_info.get('presion', '')
    tag_nivel_dinamico = pozo_info.get('nivel_dinamico', '')
    tag_sumergencia = pozo_info.get('sumergencia', '')
    tags_voltaje = [t for t in pozo_info.get('voltajes_l', []) if t and t != 'N/A']
    tags_amperaje = [t for t in pozo_info.get('amperajes_l', []) if t and t != 'N/A']
    
    config_visual = [
        ('caudal', "Caudal (Lps)", 'y', '#00d4ff'), 
        ('nivel_tanque', "Nivel Tanque (m)", 'y5', '#00ffcc'),
        ('presion', "Presión (Kg/cm²)", 'y2', '#00ff00'),
        ('nivel_dinamico', "Nivel Dinámico (m)", 'y3', '#ff00b4'),
        ('sumergencia', "Sumergencia (m)", 'y3', '#a800ff')
    ]
    
    for i, t in enumerate(pozo_info.get('voltajes_l', [])):
        if t and t != 'N/A': config_visual.append((t, f"V L{i+1}", 'y4', '#fffb00'))
    for i, t in enumerate(pozo_info.get('amperajes_l', [])):
        if t and t != 'N/A': config_visual.append((t, f"Amp L{i+1}", 'y4', '#ff8000'))

    tags_grafico = []
    for item in config_visual:
        real_t = pozo_info.get(item[0], item[0])
        if real_t and real_t != 'N/A': tags_grafico.append({'tag': real_t, 'label': item[1], 'axis': item[2], 'color': item[3]})
    
    tags_query = [t['tag'] for t in tags_grafico]
    if tag_totalizado and tag_totalizado != 'N/A': tags_query.append(tag_totalizado)

    if tags_query:
        try:
            engine = get_mysql_scada_engine()
            lista_tags_str = f"','".join(list(set(tags_query)))
            
            q = f"""
                SELECT r.NAME as TagName, h.VALUE, h.FECHA 
                FROM vfitagnumhistory h 
                JOIN VfiTagRef r ON h.GATEID = r.GATEID 
                WHERE r.NAME IN ('{lista_tags_str}') 
                AND h.FECHA BETWEEN '{f_ini}' AND '{f_fin}'
            """
            df = pd.read_sql(q, engine)
            df['FECHA'] = pd.to_datetime(df['FECHA'])
            df = df.sort_values('FECHA', ascending=True)

            # --- CORRECCIÓN LÓGICA AQUÍ ---
            if df.empty:
                # Si está vacío, mostramos el aviso y salimos de esta parte
                st.warning(f"⚠️ No hay registros disponibles para el rango seleccionado.")
                
            else:
                # --- LÓGICA DE INDICADORES (Solo se ejecuta si hay datos) ---
                val_vol, val_cau_prom, val_pre_prom = "0.00", "0.00", "0.00"
                val_v_prom, val_a_prom = "0.00", "0.00"
                val_nd_prom, val_sum_prom, val_nt_prom = "0.00", "0.00", "0.00"
                val_nt_ultimo = "0.00"

                if tag_totalizado in df['TagName'].values:
                    df_tot = df[df['TagName'] == tag_totalizado].sort_values('FECHA')
                    if len(df_tot) >= 2:
                        consumo_neta = float(df_tot['VALUE'].iloc[-1]) - float(df_tot['VALUE'].iloc[0])
                        val_vol = f"{consumo_neta:,.2f}"
                    
                
                if tag_caudal_real in df['TagName'].values:
                    val_cau_prom = f"{df[df['TagName'] == tag_caudal_real]['VALUE'].mean():,.2f}"
                if tag_nivel_tanque in df['TagName'].values:
                    df_nt = df[df['TagName'] == tag_nivel_tanque].sort_values('FECHA')
                    val_nt_ultimo = f"{df_nt['VALUE'].iloc[-1]:,.2f}"
                if tag_presion_real in df['TagName'].values:
                    val_pre_prom = f"{df[df['TagName'] == tag_presion_real]['VALUE'].mean():,.2f}"
                if tag_nivel_dinamico in df['TagName'].values:
                    val_nd_prom = f"{df[df['TagName'] == tag_nivel_dinamico]['VALUE'].mean():,.2f}"
                if tag_sumergencia in df['TagName'].values:
                    val_sum_prom = f"{df[df['TagName'] == tag_sumergencia]['VALUE'].mean():,.2f}"
                if tags_voltaje:
                    val_v_prom = f"{df[df['TagName'].isin(tags_voltaje)]['VALUE'].mean():,.1f}"
                if tags_amperaje:
                    val_a_prom = f"{df[df['TagName'].isin(tags_amperaje)]['VALUE'].mean():,.1f}"

# ----------------------- RENDER CABECERA INDICADORES EN TARGETAS DEL POZO ---------------------------------------------------------------------------------------------
            cabecera_placeholder.markdown(f"""
<div style="display: flex; align-items: center; gap: 20px; margin-bottom: 25px; border-bottom: 1px solid #333; padding-bottom: 15px;">
    <h1 style="margin: 0; font-size: 32px; color: white; white-space: nowrap;">Sitio: <span style="color:#00d4ff;">{nombre_pozo}</span></h1>
    <div style="display: flex; gap: 12px; flex-wrap: wrap;">
        <div style="padding: 12px 18px; background: rgba(0, 212, 255, 0.05); border: 2px solid #00d4ff; border-radius: 12px; min-width: 130px; text-align: center;">
            <span style="color: #888; font-size: 13px; font-weight: bold; text-transform: uppercase; display: block; margin-bottom: 6px;">Caudal Promedio</span>
            <span style="color: white; font-size: 24px; font-weight: bold;">{val_cau_prom} <small style="font-size: 12px; color: #00d4ff;">Lps</small></span>
        </div>
        <div style="padding: 12px 18px; background: rgba(0, 212, 255, 0.05); border: 2px solid #00d4ff; border-radius: 12px; min-width: 130px; text-align: center;">
            <span style="color: #888; font-size: 13px; font-weight: bold; text-transform: uppercase; display: block; margin-bottom: 6px;">Volumen</span>
            <span style="color: white; font-size: 24px; font-weight: bold;">{val_vol} <small style="font-size: 12px; color: #00d4ff;">m³</small></span>
        </div>
        <div style="padding: 12px 18px; background: rgba(0, 255, 0, 0.05); border: 2px solid #00ff00; border-radius: 12px; min-width: 130px; text-align: center;">
            <span style="color: #888; font-size: 13px; font-weight: bold; text-transform: uppercase; display: block; margin-bottom: 6px;">Presión Promedio</span>
            <span style="color: white; font-size: 24px; font-weight: bold;">{val_pre_prom} <small style="font-size: 12px; color: #00ff00;">Kg/cm²</small></span>
        </div>
        <div style="padding: 12px 18px; background: rgba(0, 255, 204, 0.05); border: 2px solid #00ffcc; border-radius: 12px; min-width: 130px; text-align: center;">
            <span style="color: #888; font-size: 13px; font-weight: bold; text-transform: uppercase; display: block; margin-bottom: 6px;">Nivel Tanque</span>
            <span style="color: white; font-size: 24px; font-weight: bold;">{val_nt_ultimo} <small style="font-size: 12px; color: #00ffcc;">m</small></span>
        </div>
        <div style="padding: 12px 18px; background: rgba(255, 0, 180, 0.05); border: 2px solid #ff00b4; border-radius: 12px; min-width: 130px; text-align: center;">
            <span style="color: #888; font-size: 13px; font-weight: bold; text-transform: uppercase; display: block; margin-bottom: 6px;">Nivel Dinámico</span>
            <span style="color: white; font-size: 24px; font-weight: bold;">{val_nd_prom} <small style="font-size: 12px; color: #ff00b4;">m</small></span>
        </div>
        <div style="padding: 12px 18px; background: rgba(168, 0, 255, 0.05); border: 2px solid #a800ff; border-radius: 12px; min-width: 130px; text-align: center;">
            <span style="color: #888; font-size: 13px; font-weight: bold; text-transform: uppercase; display: block; margin-bottom: 6px;">Sumergencia</span>
            <span style="color: white; font-size: 24px; font-weight: bold;">{val_sum_prom} <small style="font-size: 12px; color: #a800ff;">m</small></span>
        </div>
        <div style="padding: 12px 18px; background: rgba(255, 251, 0, 0.05); border: 2px solid #fffb00; border-radius: 12px; min-width: 130px; text-align: center;">
            <span style="color: #888; font-size: 13px; font-weight: bold; text-transform: uppercase; display: block; margin-bottom: 6px;">Voltaje Prom</span>
            <span style="color: white; font-size: 24px; font-weight: bold;">{val_v_prom} <small style="font-size: 12px; color: #fffb00;">Volt</small></span>
        </div>
        <div style="padding: 12px 18px; background: rgba(255, 128, 0, 0.05); border: 2px solid #ff8000; border-radius: 12px; min-width: 130px; text-align: center;">
            <span style="color: #888; font-size: 13px; font-weight: bold; text-transform: uppercase; display: block; margin-bottom: 6px;">Amperaje Prom</span>
            <span style="color: white; font-size: 24px; font-weight: bold;">{val_a_prom} <small style="font-size: 12px; color: #ff8000;">Amp</small></span>
        </div>
    </div>
</div>
""", unsafe_allow_html=True)

# ------------------------------------------------------- PESTAÑA DE VOLÚMENES Y GRAFICO DE BARRAS DE VOLUMEN TOTALIZADO ------------------------------------------------------------------------------
            with st.expander("📅 Análisis de volumen real", expanded=False):
                if tag_totalizado and tag_totalizado != 'N/A':
                    curr_year = datetime.now().year
                    q_hist = f"""
                        SELECT YEAR(h.FECHA) as anio, MONTH(h.FECHA) as mes, h.VALUE, h.FECHA 
                        FROM vfitagnumhistory h 
                        JOIN VfiTagRef r ON h.GATEID = r.GATEID 
                        WHERE r.NAME = '{tag_totalizado}' 
                        AND h.FECHA >= DATE_SUB(NOW(), INTERVAL 24 MONTH)
                        ORDER BY h.FECHA ASC
                    """
                    df_h = pd.read_sql(q_hist, engine)

                    if not df_h.empty:
                        res_meses = df_h.groupby(['anio', 'mes'])['VALUE'].first().reset_index()
                        res_meses = res_meses.sort_values(['anio', 'mes'])
                        
                        # Calculamos la diferencia entre el valor del mes actual y el mes siguiente
                        res_meses['produccion_neta'] = res_meses['VALUE'].shift(-1) - res_meses['VALUE']
                        
                        nombres_meses = {1:'Ene', 2:'Feb', 3:'Mar', 4:'Abr', 5:'May', 6:'Jun', 7:'Jul', 8:'Ago', 9:'Sep', 10:'Oct', 11:'Nov', 12:'Dic'}
                        res_meses['Mes_Txt'] = res_meses['mes'].map(nombres_meses)

                        curr_year = datetime.now().year
                        res_meses = res_meses[res_meses['anio'].isin([curr_year, curr_year - 1])]
                        
                        # Eliminamos el último registro (el mes actual) que no tiene producción cerrada
                        res_meses = res_meses.dropna(subset=['produccion_neta'])

                        col_g, col_t = st.columns([2, 1])
                        with col_g:
                            fig_hist = go.Figure()
                            for an in sorted(res_meses['anio'].unique()):
                                df_a = res_meses[res_meses['anio'] == an].sort_values('mes')
                                fig_hist.add_trace(go.Bar(
                                    x=df_a['Mes_Txt'], 
                                    y=df_a['produccion_neta'], 
                                    name=f'Año {an}', 
                                    marker_color='#00d4ff' if an == curr_year else 'rgba(150,150,150,0.4)',
                                    hovertemplate='%{x}<br>Volumen: %{y:,.2f}<extra></extra>'
                                ))
                            fig_hist.update_layout(
                                template="plotly_dark",
                                barmode='group',
                                height=350,
                                paper_bgcolor='rgba(0,0,0,0)',
                                plot_bgcolor='rgba(0,0,0,0)',
                                yaxis=dict(tickformat=',.0f')
                            )
                            st.plotly_chart(fig_hist, use_container_width=True)

                        with col_t:
                            pivot = res_meses.pivot(index='mes', columns='anio', values='produccion_neta').sort_index(ascending=True)
                            pivot.index = [nombres_meses[m] for m in pivot.index]
                            st.dataframe(pivot.style.format("{:,.0f}"), use_container_width=True)
                    else: st.info("Sin datos.")

            # ------------------------ PROCESAMIENTO GRAFICO DE VARIABLES DEL POZO -------------------------------------------------------------------------------------------------------------------
            if not df.empty:
                df['FECHA'] = pd.to_datetime(df['FECHA'])
                
                eje_tiempo_global = sorted(df['FECHA'].unique())
                df_interactivo = pd.DataFrame({'FECHA_INDEX': eje_tiempo_global})
                
                fig_line = go.Figure()
                
                for t in tags_grafico:
                    dft_l = df[df['TagName'] == t['tag']].sort_values('FECHA').copy()

                    if len(dft_l) <= 3:
                        continue
                    
                    if dft_l.empty:
                        fecha_limite = f_ini - timedelta(days=30)
                        q_ultimo = f"""
                            SELECT r.NAME as TagName, h.VALUE, h.FECHA 
                            FROM vfitagnumhistory h 
                            JOIN VfiTagRef r ON h.GATEID = r.GATEID 
                            WHERE r.NAME = '{t['tag']}' 
                            AND h.FECHA BETWEEN '{fecha_limite}' AND '{f_ini}'
                            ORDER BY h.FECHA DESC 
                            LIMIT 1
                        """
                        df_ultimo_reg = pd.read_sql(q_ultimo, engine)
                        
                        if not df_ultimo_reg.empty:
                            df_ultimo_reg['FECHA'] = pd.to_datetime(df_ultimo_reg['FECHA'])
                            dft_l = df_ultimo_reg
                        else:
                            dft_l = pd.DataFrame([{
                                'TagName': t['tag'],
                                'VALUE': 0.0,
                                'FECHA': pd.to_datetime(f_ini)
                            }])

                    # 1. GEOMETRÍA VISUAL REAL
                    fig_line.add_trace(
                        go.Scatter(
                            x=dft_l['FECHA'], 
                            y=dft_l['VALUE'], 
                            name=t['label'], 
                            mode='lines+markers',
                            line=dict(color=t['color'], width=2.2),
                            marker=dict(size=4, symbol='circle'),
                            yaxis=t['axis'],
                            showlegend=True,
                            hoverinfo="skip"
                        )
                    )
                    
                    dias_es = {'Mon': 'Lun', 'Tue': 'Mar', 'Wed': 'Mié', 'Thu': 'Jue', 'Fri': 'Vie', 'Sat': 'Sáb', 'Sun': 'Dom'}
                    meses_es = {'Jan': 'Ene', 'Feb': 'Feb', 'Mar': 'Mar', 'Apr': 'Abr', 'May': 'May', 'Jun': 'Jun', 
                                'Jul': 'Jul', 'Aug': 'Ago', 'Sep': 'Sep', 'Oct': 'Oct', 'Nov': 'Nov', 'Dec': 'Dic'}

                    # 2. PROCESAMIENTO DE FECHA TRADUCIDA
                    # En lugar de solo strftime, transformamos el formato al vuelo
                    def traducir_fecha(d):
                        dia_nom = dias_es.get(d.strftime('%a'), d.strftime('%a'))
                        mes_nom = meses_es.get(d.strftime('%b'), d.strftime('%b'))
                        return f"{dia_nom} {d.day}-{mes_nom} {d.strftime('%H:%M:%S')}"

                    # Aplicamos la traducción a la columna antes del merge
                    dft_l['HORA_TRADUCIDA'] = dft_l['FECHA'].apply(traducir_fecha)
                    
                    df_tag_maestro = pd.merge_asof(
                        df_interactivo, 
                        dft_l, 
                        left_on='FECHA_INDEX', 
                        right_on='FECHA', 
                        direction='backward'
                    )
                    df_tag_maestro['VALUE'] = df_tag_maestro['VALUE'].bfill()
                    # Usamos la columna traducida
                    df_tag_maestro['HORA_TRADUCIDA'] = df_tag_maestro['HORA_TRADUCIDA'].bfill()
                    
                    # 3. TRAZA DE HOVER (Aquí no cambias nada más, el customdata ya lleva el texto en español)
                    fig_line.add_trace(
                        go.Scatter(
                            x=df_interactivo['FECHA_INDEX'],
                            y=df_tag_maestro['VALUE'],
                            name=t['label'],
                            mode='lines',
                            line=dict(color=t['color'], width=0.01), 
                            yaxis=t['axis'],
                            showlegend=False,
                            customdata=df_tag_maestro['HORA_TRADUCIDA'].tolist(), # <--- YA VA TRADUCIDO
                            hovertext=df_tag_maestro['VALUE'].tolist(),
                            hovertemplate=f"<span style='color:{t['color']};'>■</span> <b>{t['label']}</b>: %{{hovertext:,.2f}} <span style='color:#888; font-size:11px;'>(%{{customdata}})</span><extra></extra>",
                            hoverlabel=dict(
                                bordercolor=t['color']
                            )
                        )
                    )

                # 1. GENERACIÓN DE ETIQUETAS Y FECHAS (BLOQUE DE APOYO)
                dias_es = {0: 'Lun', 1: 'Mar', 2: 'Mié', 3: 'Jue', 4: 'Vie', 5: 'Sáb', 6: 'Dom'}
                meses_es = {1: 'Ene', 2: 'Feb', 3: 'Mar', 4: 'Abr', 5: 'May', 6: 'Jun', 
                            7: 'Jul', 8: 'Ago', 9: 'Sep', 10: 'Oct', 11: 'Nov', 12: 'Dic'}

                fechas_lineas = pd.date_range(start=f_ini, end=f_fin, freq='D')
                num_dias = len(fechas_lineas)
                paso = 1 if num_dias <= 15 else (2 if num_dias <= 30 else 5)
                ticks_filtrados = fechas_lineas[::paso]

                etiquetas_filtradas = [
                    f"{d.strftime('%H:%M')}<br>{dias_es[d.dayofweek]} {d.day}-{meses_es[d.month]}-{d.year}"
                    for d in ticks_filtrados
                ]

                # 2. DIBUJO DE LÍNEAS CON SOMBRA (VRECT + VLINE)
                delta = pd.Timedelta(hours=0.15) # Ancho del halo detrás de la línea
                for d in fechas_lineas:
                    es_lunes = (d.dayofweek == 0)
                    
                    # Sombra (vrect)
                    fig_line.add_vrect(
                        x0=d - delta,
                        x1=d + delta,
                        fillcolor="gray",
                        opacity=0.2,
                        layer="below",
                        line_width=0
                    )
                    
                    # Línea punteada principal (vline)
                    fig_line.add_vline(
                        x=d, 
                        line_width=1.5, 
                        line_dash="dash", 
                        line_color="#fffb00" if es_lunes else "white",
                        opacity=0.5,
                        layer="above"
                    )

                # 3. CONFIGURACIÓN DEL EJE X
                fig_line.update_layout(
                    template="plotly_dark", 
                    height=580, 
                    paper_bgcolor='rgba(0,0,0,0)', 
                    plot_bgcolor='rgba(0,0,0,0)', 
                    
                    # Mantiene el estado del gráfico al interactuar
                    uirevision='constant', 
                    hovermode="x unified", 
                    legend=dict(orientation="h", y=1.08),
                    
                    xaxis=dict(
                    title=dict(text="<b>Tiempo</b>"),
                    domain=[0.07, 0.91],
                    tickangle=0,
                    showline=False,
                    autorange=True,
                    showspikes=True,
                    spikethickness=1,
                    spikedash="dash",
                    spikemode="across",
                    spikecolor="rgba(255, 255, 255, 0.6)",
                    # Configuración para mostrar día y hora automáticamente
                    tickformatstops=[
                    dict(dtickrange=[None, 86400000], value="%H:%M <br>%A %d-%b-%Y"),
                    dict(dtickrange=[86400000, 604800000], value="%H:%M <br>%A %d-%b-%Y"),
                    dict(dtickrange=[604800000, None], value="%H:%M <br>%d-%b-%Y")
                ]
                ),
                
                    
                    # --- CONFIGURACIÓN DE EJES Y (LÍNEAS DIVISORIAS INTERNAS COMPLETAS) ---
                    yaxis5=dict(
                        title=dict(text="<b>Nivel Tanque (m)</b>", font=dict(color="#00ffcc")), 
                        tickfont=dict(color="#00ffcc"), 
                        side="left",
                        overlaying="y",
                        anchor="free",
                        position=0.00,
                        showline=True,        # Línea activa: Divide Nivel Tanque de Caudal
                        linecolor='white',
                        linewidth=1.5
                    ),
                    yaxis=dict(
                        title=dict(text="<b>Caudal (Lps)</b>", font=dict(color="#00d4ff")), 
                        tickfont=dict(color="#00d4ff"),
                        side="left",
                        anchor="free",
                        position=0.07,
                        showline=True,        # Línea activa: Cierre del área de gráfica izquierda
                        linecolor='white',
                        linewidth=1.5
                    ),
                    yaxis2=dict(
                        title=dict(text="<b>Presión (Kg/cm²)</b>", font=dict(color="#00ff00")), 
                        tickfont=dict(color="#00ff00"), 
                        side="right",
                        overlaying="y",
                        anchor="free",
                        position=0.92,
                        showline=True,        # Línea activa: Cierre del área de gráfica derecha
                        linecolor='white',
                        linewidth=1.5
                    ),
                    yaxis3=dict(
                        title=dict(text="<b>Niveles Pozo (m)</b>", font=dict(color="#ff00b4")), 
                        tickfont=dict(color="#ff00b4"), 
                        side="right",
                        overlaying="y",
                        anchor="free",
                        position=0.955,
                        showline=True,        # Línea activa: Divide Presión de Niveles Pozo
                        linecolor='white',
                        linewidth=1.5
                    ),
                    yaxis4=dict(
                        title=dict(text="<b>Eléctricos (V / A)</b>", font=dict(color="#ff8000")), 
                        tickfont=dict(color="#ff8000"), 
                        side="right",
                        overlaying="y",
                        anchor="free",
                        position=1.00,
                        showline=True,        # Línea activa: Divide Niveles Pozo de Eléctricos
                        linecolor='white',
                        linewidth=1.5,
                        rangemode="tozero"
                    )
                )
                st.plotly_chart(fig_line, use_container_width=True)

                # --- NUEVA SECCIÓN: DESCARGA DE DATOS ---
                # Usamos el dataframe 'df' que ya contiene toda la información de los tags
                if not df.empty:
                    # 1. Identificamos las etiquetas que corresponden a caudal
                    # Buscamos todas las que contengan 'CAU_INS'
                    mask_caudal = df['TagName'].str.contains('CAU_INS', na=False)
                    
                    # 2. Aplicamos filtros SOLO a esas filas
                    # Ponemos en None los valores fuera de rango solo en las filas de caudal
                    df.loc[mask_caudal & (df['VALUE'] < 0), 'VALUE'] = None
                    df.loc[mask_caudal & (df['VALUE'] > 100), 'VALUE'] = None
                    
                    # 3. Pivotamos los datos
                    df_pivot = df.pivot(index='FECHA', columns='TagName', values='VALUE')
                    
                    # 4. Aplicamos el rellenado hacia adelante (ffill) a todo el dataframe
                    # Como ya limpiamos los valores inválidos de caudal, el ffill
                    # tomará el último valor válido para todas las variables.
                    df_pivot = df_pivot.ffill().reset_index()
                    
                    # 5. Convertimos a CSV
                    csv_data = df_pivot.to_csv(index=False).encode('utf-8')
                    
                    st.download_button(
                        label="📥 Descargar datos del grafico",
                        data=csv_data,
                        file_name=f"Datos_{nombre_pozo}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
                        mime="text/csv",
                        help="Descarga los datos: Caudales (0-100 Lps) y resto de variables sin filtrar"
                    )
                else:
                    st.warning("No hay datos disponibles para procesar.")

        except Exception as e: 
            st.error(f"Error: {e}")
            
    st.stop()


# 4.7. SECCION ---------------------------------------------------------------- 4.7. GRAFICAR LOS MACROMEDIDORES ------------------------------------------------------------------------------------
import streamlit as st
import pandas as pd
import datetime as dt
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import plotly.express as px

# --- Configuración de página ---
if "ver_grafico" in st.query_params:
    st.set_page_config(layout="wide", page_title="Miaa - Macromedidores")
    
    if not st.session_state.get('autenticado'):
        if st.query_params.get("access") == "granted":
            st.session_state.autenticado = True
        else:
            st.stop()

    tag_a_graficar = st.query_params.get("ver_grafico")
    nombre_mm = st.query_params.get("nombre")

    engine = get_mysql_telemetria_engine()
    hoy_dt = dt.datetime.now()
    medianoche = hoy_dt.replace(hour=0, minute=0, second=0, microsecond=0)
    
    # Consulta con JOIN para traer el Diámetro desde la otra tabla
    query = f"""
        SELECT 
            m.Nombre, 
            m.Domicilio, 
            m.Colonia, 
            b.Diametro 
        FROM MACROMEDIDORES m
        LEFT JOIN Base_macromedidores b ON m.Medidor = b.Medidor
        WHERE m.Medidor = '{tag_a_graficar}' 
        AND m.Medidor != '1000' 
        LIMIT 1
    """
    
    df_info = pd.read_sql(query, engine)
    
    # Asignación segura de variables
    info = df_info.iloc[0] if not df_info.empty else {"Nombre": "N/A", "Domicilio": "N/A", "Colonia": "N/A", "Diametro": "N/A"}

    # --- Cabecera y CSS ---
    st.markdown(f"""
        <style>
            @keyframes spin {{ from {{ transform: rotate(0deg); }} to {{ transform: rotate(360deg); }} }}
            .spin-icon {{ animation: spin 4s linear infinite; display: inline-block; vertical-align: middle; }}
            .logo-miaa {{ height: 35px; margin-right: 15px; vertical-align: middle; }}
            .cabecera-contenedor {{ display: flex; align-items: center; background-color: #0e1117; padding: 10px 20px; border-radius: 10px; border: 1px solid #30363d; margin-bottom: 10px; flex-wrap: nowrap; }}
            div[data-testid="column"] {{ padding-top: 0px !important; }}
            div[data-testid="stVerticalBlock"] {{ gap: 0px !important; }}
        </style>
        <div class="cabecera-contenedor">
            <img src="https://raw.githubusercontent.com/Miaa-Aguascalientes/Logos/38504978c8f77a4dac38ad476f74dbdee6af2cad/LogoMIAA.svg" class="logo-miaa">
            <svg class="spin-icon" width="30" height="30" viewBox="0 0 24 24" fill="none" stroke="#00FFFF" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="margin-right: 15px;">
                <circle cx="12" cy="12" r="10"></circle>
                <path d="M12 2v4M12 18v4M4.93 4.93l2.83 2.83M16.24 16.24l2.83 2.83M2 12h4M18 12h4M4.93 19.07l2.83-2.83M16.24 7.76l2.83-2.83"></path>
            </svg>
            <h3 style="margin: 0; color: #ffffff; margin-right: 20px; font-size: 1.2rem; white-space: nowrap;"> Macro medidor</h3>
            <div style="display: flex; gap: 20px; font-size: 12px; color: #c9d1d9; border-left: 2px solid #00FFFF; padding-left: 15px; align-items: center; text-transform: none !important;">
                <div><b>ID:</b> <span style="color:#ffffff;">{tag_a_graficar}</span></div>
                <div><b>Nombre:</b> <span style="color:#ffffff;">{info['Nombre']}</span></div>
                <div><b>Domicilio:</b> {info['Domicilio']}</div>
                <div><b>Colonia:</b> {info['Colonia']}</div>
                <div style="display: flex; align-items: baseline; gap: 5px;">
                    <b style="color: #c9d1d9;">Diámetro:</b> 
                    <span style="color:#00FFFF; font-size: 16px; font-weight: bold;">{info['Diametro']} Ø</span>
                </div>
            </div>
        </div>
    """, unsafe_allow_html=True)

    # --- Selector de fechas ---
    col_sel, col_ind, col_btn = st.columns([2.0, 0.5, 6.0])

    with col_sel:
        st.markdown('<div style="margin-top: 26px;"></div>', unsafe_allow_html=True)
        opcion_fecha = st.selectbox("rango", 
            ["Hoy", "Ayer", "Últimos 7 días", "Últimos 14 días", "Este Mes", "Último Mes", "Últimos 6 meses", "Personalizado"],
            index=4, label_visibility="collapsed", key="selector_fechas_unico")

    # --- Lógica de fechas (DEBE IR ANTES DE LA CONSULTA SQL) ---
    f_fin = hoy_dt
    if opcion_fecha == "Hoy": f_ini = medianoche
    elif opcion_fecha == "Ayer": f_ini, f_fin = medianoche - dt.timedelta(days=1), medianoche - dt.timedelta(seconds=1)
    elif opcion_fecha == "Últimos 7 días": f_ini = medianoche - dt.timedelta(days=7)
    elif opcion_fecha == "Últimos 14 días": f_ini = medianoche - dt.timedelta(days=14)
    elif opcion_fecha == "Este Mes": f_ini = hoy_dt.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    elif opcion_fecha == "Último Mes":
        primer_dia = hoy_dt.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        f_fin = primer_dia - dt.timedelta(seconds=1)
        f_ini = (primer_dia.replace(day=1) - dt.timedelta(days=1)).replace(day=1)
    elif opcion_fecha == "Últimos 6 meses": f_ini = medianoche - dt.timedelta(days=180)
    else: 
        rango = st.date_input("Periodo:", value=(hoy_dt.date() - dt.timedelta(days=7), hoy_dt.date()))
        f_ini, f_fin = dt.datetime.combine(rango[0], dt.time.min), dt.datetime.combine(rango[1], dt.time.max)

    # --- Consulta de datos ---
    df = pd.read_sql(f"SELECT FECHA, Flujo, Presion, Consumo FROM MACROMEDIDORES WHERE Medidor = '{tag_a_graficar}' AND Medidor != '1000' AND FECHA BETWEEN '{f_ini}' AND '{f_fin}' ORDER BY FECHA ASC", engine)
    df = df.groupby('FECHA').agg({
        'Flujo': 'mean',
        'Presion': 'mean',
        'Consumo': 'sum'
    }).reset_index()
    
    df_diario_exp = pd.DataFrame()
    if not df.empty:
        df_diario_exp = df.copy()
        df_diario_exp['FECHA'] = pd.to_datetime(df_diario_exp['FECHA']).dt.date
        df_diario_exp = df_diario_exp.groupby('FECHA')['Consumo'].sum().reset_index()

    # --- Botones en col_btn ---
    with col_btn:
        st.markdown('<div style="margin-top: 26px;"></div>', unsafe_allow_html=True)
        c_b1, c_b2 = st.columns(2)
        if not df.empty:
            with c_b1:
                st.download_button("📥 Exportar datos de caudal (lps) y presión (kg7cm2)", df.to_csv(index=False).encode('utf-8'), "datos.csv", "text/csv", use_container_width=True)
            with c_b2:
                st.download_button("📊 Exportar datos de consumo (m3)", df_diario_exp.to_csv(index=False).encode('utf-8'), "consumo.csv", "text/csv", use_container_width=True)
        else:
            with c_b1: st.button("📥", disabled=True)
            with c_b2: st.button("📊", disabled=True)

   
    # Creamos el placeholder para indicadores
    placeholder_indicadores = st.empty()

    if not df.empty:
        # 1. Cálculos de indicadores
        avg_caudal = df['Flujo'].mean()
        avg_presion = df['Presion'].mean()
        
        # Cálculo de consumo total para el indicador
        df_diario_calc = df.copy()
        df_diario_calc['FECHA'] = pd.to_datetime(df_diario_calc['FECHA']).dt.date
        total_consumo = df_diario_calc.groupby('FECHA')['Consumo'].sum().sum()
        
        # Formato manual para asegurar punto decimal y coma de miles
        entera = int(total_consumo)
        decimal = int(round((total_consumo - entera) * 100))
        consumo_fmt = f"{entera:,d}.{decimal:02d}".replace(",", "X").replace(".", ",").replace("X", ".")

        # 2. Renderizado de los 3 indicadores JUNTOS
        with placeholder_indicadores.container():
            _, col_m1, col_m2, col_m3, _ = st.columns([1, 2, 2, 2, 1])
            estilo_div = "text-align: center; padding: 5px;"
            estilo_titulo = "font-size: 0.7rem; color: #ffffff; font-weight: bold; margin-bottom: 2px;"
            estilo_valor = "font-size: 1.2rem; font-weight: bold; color: #ffffff;"

            with col_m1:
                st.markdown(f'<div style="{estilo_div}"><div style="{estilo_titulo}">Caudal promedio</div><div style="{estilo_valor}">{avg_caudal:.2f} <span style="font-size: 0.8rem; color: #00FFFF;">Lps</span></div></div>', unsafe_allow_html=True)
            with col_m2:
                st.markdown(f'<div style="{estilo_div}"><div style="{estilo_titulo}">Presión promedio</div><div style="{estilo_valor}">{avg_presion:.2f} <span style="font-size: 0.8rem; color: #00FF00;">kg/cm²</span></div></div>', unsafe_allow_html=True)
            with col_m3:
                st.markdown(f'<div style="{estilo_div}"><div style="{estilo_titulo}">Consumo total</div><div style="{estilo_valor}">{consumo_fmt} <span style="font-size: 0.8rem; color: #00FFFF;">m³</span></div></div>', unsafe_allow_html=True)
                        
        # --- Gráfico de Flujo y Presión ---
        fig = make_subplots(specs=[[{"secondary_y": True}]])
        
        fig.add_trace(go.Scatter(
            x=df['FECHA'], y=df['Flujo'],
            name="Caudal (Lps)",
            mode='lines+markers',                # <--- MODO LÍNEAS Y PUNTOS
            marker=dict(size=5),                 # Tamaño de los puntos
            line=dict(color='#00FFFF', width=2),
            fill='tozeroy',
            fillcolor='rgba(0, 255, 255, 0.2)',
            hovertemplate="%{y:.2f} Lps<extra></extra>"
        ), secondary_y=False)
        
        # Presión: líneas + puntos
        fig.add_trace(go.Scatter(
            x=df['FECHA'], y=df['Presion'],
            name="Presión (Kg/cm²)",
            mode='lines+markers',                # <--- MODO LÍNEAS Y PUNTOS
            marker=dict(size=5),                 # Tamaño de los puntos
            line=dict(color='#00FF00', width=2),
            hovertemplate="%{y:.2f} Kg/cm²<extra></extra>"
        ), secondary_y=True)

        # 1. GENERACIÓN DE ETIQUETAS Y FECHAS (ESTÁNDAR)
        dias_es = {0: 'Lun', 1: 'Mar', 2: 'Mié', 3: 'Jue', 4: 'Vie', 5: 'Sáb', 6: 'Dom'}
        meses_es = {1: 'Ene', 2: 'Feb', 3: 'Mar', 4: 'Abr', 5: 'May', 6: 'Jun', 
                    7: 'Jul', 8: 'Ago', 9: 'Sep', 10: 'Oct', 11: 'Nov', 12: 'Dic'}

        fechas_lineas = pd.date_range(start=df['FECHA'].min().floor('D'), 
                                      end=df['FECHA'].max().ceil('D'), freq='D')
        
        ticks_filtrados = fechas_lineas
        etiquetas_filtradas = [
            f"00:00<br>{dias_es[d.dayofweek]} {d.day}-{meses_es[d.month]}-{d.year}"
            for d in ticks_filtrados
        ]

        # 2. DIBUJO DE LÍNEAS CON SOMBRA
        delta = pd.Timedelta(hours=1)
        for d in fechas_lineas:
            es_lunes = (d.dayofweek == 0)

            # Sombra gris detrás
            fig.add_vrect(
                x0=d - delta,
                x1=d + delta,
                fillcolor="gray",
                opacity=0.2,
                layer="below",
                line_width=0)

            # Línea punteada nítida
            fig.add_vline(
                x=d, line_width=1.5,
                line_dash="dash", 
                line_color="#fffb00" if es_lunes else "white", 
                opacity=0.5, 
                layer="above")

        # 3. CONFIGURACIÓN FINAL
        fig.update_layout(
            height=400, 
            template="plotly_dark",
            hovermode="x unified",
            xaxis=dict(
                rangeslider=dict(visible=True,
                thickness=0.10),
                tickvals=ticks_filtrados,
                ticktext=etiquetas_filtradas,
                tickangle=0, showline=False),
            
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
            paper_bgcolor='rgba(0,0,0,0)',
            plot_bgcolor='rgba(0,0,0,0)',
            uirevision='constant'
        )
        
        fig.update_yaxes(title_text="Caudal (Lps)", secondary_y=False)
        fig.update_yaxes(title_text="Presión (Kg/cm²)", secondary_y=True)
        st.plotly_chart(fig, use_container_width=True)
        
        # 4. Gráfico de Barras (Consumo) --------------------------------------------------------------------------------------------------------------------
        df_diario = df.copy()
        df_diario['FECHA'] = pd.to_datetime(df_diario['FECHA']).dt.date
        df_diario = df_diario.groupby('FECHA')['Consumo'].sum().reset_index()
        rango_completo = pd.date_range(start=df_diario['FECHA'].min(), end=df_diario['FECHA'].max())
        df_diario = df_diario.set_index('FECHA').reindex(rango_completo, fill_value=0).reset_index()
        df_diario.columns = ['FECHA', 'Consumo']
        df_diario['FECHA'] = df_diario['FECHA'].dt.strftime('%d %b %Y')
        
        fig_bar = px.bar(df_diario, x='FECHA', y='Consumo', text='Consumo', color_discrete_sequence=['#00FFFF'])
        fig_bar.update_layout(
            height=300, template="plotly_dark", plot_bgcolor='rgba(0,0,0,0)', paper_bgcolor='rgba(0,0,0,0)', 
            xaxis=dict(tickmode='linear', title=None), yaxis=dict(title="Consumo (m3)"),
            margin=dict(t=30, b=20, l=20, r=20), showlegend=True,
            legend=dict(orientation="h", yanchor="bottom", y=1.1, xanchor="right", x=1)
        )
        fig_bar.update_traces(
            texttemplate='%{text:.1f}',
            textposition='outside',
            name='Consumo (m³)',
            hovertemplate="<b>Día:</b> %{x}<br><b>Consumo:</b> %{y:.2f} m³<extra></extra>"
        )
        st.plotly_chart(fig_bar, use_container_width=True)

    else:
        placeholder_indicadores.empty() # Limpia si no hay datos
        st.warning("No hay datos registrados en este rango.")

        # --- Gráfico de Flujo y Presión ---
        fig = make_subplots(specs=[[{"secondary_y": True}]])
        fig.add_trace(go.Scatter(x=df['FECHA'], y=df['Flujo'], name="Caudal (Lps)", line=dict(color='#00FFFF', width=2), fill='tozeroy', fillcolor='rgba(0, 255, 255, 0.2)'), secondary_y=False)
        fig.add_trace(go.Scatter(x=df['FECHA'], y=df['Presion'], name="Presión (Kg/cm²)", line=dict(color='#00FF00', width=2)), secondary_y=True)
        
        fig = make_subplots(specs=[[{"secondary_y": True}]])
        fig.add_trace(go.Scatter(x=df['FECHA'], y=df['Flujo'], name="Caudal (Lps)", line=dict(color='#00FFFF', width=2), fill='tozeroy', fillcolor='rgba(0, 255, 255, 0.2)'), secondary_y=False)
        fig.add_trace(go.Scatter(x=df['FECHA'], y=df['Presion'], name="Presión (Kg/cm²)", line=dict(color='#00FF00', width=2)), secondary_y=True)
                
        fig.update_yaxes(title_text="Caudal (Lps)", secondary_y=False)
        fig.update_yaxes(title_text="Presión (Kg/cm²)", secondary_y=True)
        st.plotly_chart(fig, use_container_width=True)

        df_diario = df.copy()
        df_diario['FECHA'] = pd.to_datetime(df_diario['FECHA']).dt.date
        df_diario = df_diario.groupby('FECHA')['Consumo'].sum().reset_index()
        
        rango_completo = pd.date_range(start=df_diario['FECHA'].min(), end=df_diario['FECHA'].max())
        df_diario = df_diario.set_index('FECHA').reindex(rango_completo, fill_value=0).reset_index()
        df_diario.columns = ['FECHA', 'Consumo']
        df_diario['FECHA'] = df_diario['FECHA'].dt.strftime('%b %d')

        fig_bar = px.bar(
            df_diario, 
            x='FECHA', 
            y='Consumo', 
            text='Consumo', 
            color_discrete_sequence=['#00FFFF'],
            
        )      
        fig_bar.update_traces(name="Consumo (m³)", showlegend=True)
        fig_bar.update_layout(
            height=300, 
            template="plotly_dark", 
            plot_bgcolor='rgba(0,0,0,0)', 
            paper_bgcolor='rgba(0,0,0,0)', 
            xaxis=dict(tickmode='linear', title=None), # Quitamos título eje X para ahorrar espacio  
            yaxis=dict(title="Consumo (m3)"),
            margin=dict(t=40, b=20, l=20, r=20),
            showlegend=True,                           # Esto activa la leyenda
            legend=dict(
                orientation="h",
                yanchor="bottom",
                y=1.1,                                 # Ajustado para que se vea bien
                xanchor="left",
                x=0
            )
        )
        st.plotly_chart(fig_bar, use_container_width=True)

    st.stop()

# 5. ESTILO CSS GENERAL ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
st.markdown("""
    <style>
        [data-testid="collapsedControl"], button[kind="headerNoPadding"], [data-testid="stSidebarCollapseButton"] {
            display: none !important;
        }
        header { visibility: hidden !important; height: 0px !important; }
        [data-testid="stHeader"] { display: none !important; }
        
        .stApp { background-color: #000000; color: white; }
        
        .block-container {
            padding-top: 5px !important; 
            padding-bottom: 0rem !important;
            margin-top: 0px !important;
            max-width: 100% !important;
        }

        div[data-testid="stHorizontalBlock"] {
            margin-top: 0px !important;
            padding-top: 0px !important;
        }

        .stMarkdown {
            margin-top: 0px !important;
            padding-top: 0px !important;
        }

        /* Barra de pestañas arriba */
        .miaa-skew-bar {
            display: flex;
            gap: 10px;
            width: 100%;
            margin-top: -12px !important; 
            margin-bottom: 8px !important;
            padding: 0 !important;
            position: relative;
            z-index: 999;
        }

        /* Mapa ajustado justo debajo de las pestañas */
        div.element-container:has(iframe) {
            margin-top: -25px !important;
            margin-bottom: 0px !important;
        }

        .mapa-area {
            margin-top: 0px !important;
        }

        .mapa-area iframe { 
            margin-top: 0px !important;
            border: 1px solid #1f4068 !important;
            height: 85vh !important;
        }

        .mapa-area [data-testid="column"] {
            flex: 1 1 0% !important;
            margin-top: 0px !important;
            padding-top: 0px !important;
        }

        .titulo-superior {
            position: fixed;
            top: 0px; 
            left: calc(50% + 160px); 
            transform: translateX(-50%);
            z-index: 1000;
            color: #00d4ff; 
            font-size: 1.5rem;
            font-weight: bold;
            text-transform: uppercase;
            letter-spacing: 2px;
            text-shadow: 0 0 10px rgba(0, 212, 255, 0.5);
            background-color: #000000;
            width: 100%;
            text-align: center;
            padding: 4px 0;
            border-bottom: 1px solid #1f4068;
        }

        .contenedor-indicadores {
           position: fixed;
           top: 65px; 
           left: 320px;
           right: 0;
           display: flex;
           justify-content: center;
           align-items: center;
           gap: 15px;
           z-index: 1001;
           background: transparent;
           padding: 0 15px;
        }

        .card-indicador {
           flex: 1;
           border: 1px solid #1f4068; 
           background: linear-gradient(180deg, rgba(11, 26, 41, 0.95) 0%, rgba(0, 0, 0, 1) 100%);
           padding: 8px 5px;
           text-align: center;
           border-radius: 10px;
           box-shadow: 0px 4px 10px rgba(0, 0, 0, 0.5);
        }
        .card-indicador:first-child { border-left: 1px solid #1f4068; }

        .card-label { color: #888888; font-size: 0.7rem; font-weight: bold; text-transform: uppercase; margin: 0; }
        .card-value { font-family: 'Courier New', monospace; font-size: 1.5rem; font-weight: bold; margin: 0; }
        
        .mapa-principal-ajuste {
            margin-top: -200px !important;
            z-index: 1;
        }
        .mapa-principal-ajuste iframe {
            border: 1px solid #1f4068 !important;
            border-top: none !important;
        }

        /* --- BARRA LATERAL SEPARADA DE LA DERECHA Y FORZADA VISIBLE --- */
        [data-testid="stSidebarContent"] {
            padding-top: 3px !important; 
            padding-right: 8px !important;
        }

        [data-testid="stSidebar"] { 
            background-color: #0b1a29 !important; 
            border-right: 2px solid #1f4068 !important; 
            margin-right: 10px !important;
            display: block !important;
            visibility: visible !important;
            transform: none !important;
            min-width: 280px !important;
        }

       .sidebar-logo { 
            position: fixed; 
            top: 20px; 
            left: 40px; 
            width: 170px;  
            height: 50px;  
            z-index: 999999; 
            display: flex; 
            justify-content: center; 
            align-items: center;
            background-color: #0b1a29; 
            border-bottom: 1px solid #1f4068;
        }
         
        .status-tag { 
            font-size: 10px; 
            padding: 2px 6px; 
            border-radius: 4px; 
            margin-left: 5px; 
            font-weight: bold; 
        }
        
        .status-ok { background-color: #1b5e20; color: #a5d6a7; }
        .status-err { background-color: #b71c1c; color: #ef9a9a; }
        
        @keyframes blink { 0% { opacity: 1; } 50% { opacity: 0; } 100% { opacity: 1; } }
        .blink_me { animation: blink 1.2s infinite; }

        .pulsante {
            animation: parpadeo 1.2s infinite;
        }
        @keyframes parpadeo {
            0% { opacity: 1; }
            50% { opacity: 0.1; }
            100% { opacity: 1; }
        }
    </style>
""", unsafe_allow_html=True)

# 6. PROCESAMIENTO DE DATOS BASE -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

sectores = cargar_sectores_poligonos()
mapa_pozos_dict = cargar_mapa_pozos_desde_db()
mapa_tanques_dict = cargar_tanques_desde_db()
mapa_rebombeos_dict = cargar_rebombeos_desde_db()

tags_a_consultar = []
for p in mapa_pozos_dict.values():
    tags_a_consultar.extend([
        p['bomba'], p['caudal'], p['presion'], p['nivel_tanque'],
        p['nivel_dinamico'], p['sumergencia'], p['columna']
    ])
    tags_a_consultar.extend(p['voltajes_l'] + p['amperajes_l'])

for t in mapa_tanques_dict.values():
    if t['tag_nivel']: tags_a_consultar.append(t['tag_nivel'])

for r in mapa_rebombeos_dict.values():
    tags_a_consultar.extend([r['presion'], r['nivel_tanque']])
    tags_a_consultar.extend(r['voltajes_l'] + r['amperajes_l'])

tags_finales = list(set([str(t).strip() for t in tags_a_consultar if t and str(t) not in ['0', 'Sin telemetria', 'None']]))
data_scada = cargar_datos_scada(tags_finales)

pozos_on, pozos_off, pozos_sin_telemetria, pozos_falla_com = [], [], [], []
total_q, total_p = 0.0, 0.0

ahora = dt.datetime.utcnow() - dt.timedelta(hours=6) 

for id_p, info in mapa_pozos_dict.items():
    bomba_val = str(info['bomba']).strip()
    if bomba_val == "Sin telemetria":
        info.update({'status_label': 'SIN TELEMETRÍA', 'color_final': '#808080', 'blink': False})
        pozos_sin_telemetria.append(id_p)
        continue

    tag_l1 = info['voltajes_l'][0]
    _, fecha_str = data_scada.get(tag_l1, (0, "N/A"))
    es_falla_com = False
    if fecha_str != "N/A":
        try:
            fecha_dt = dt.datetime.strptime(f"{ahora.year}/{fecha_str}", "%Y/%d/%m %H:%M")
            if (ahora - fecha_dt).total_seconds() / 3600 > 4: es_falla_com = True
        except: es_falla_com = True
    else: es_falla_com = True

    if es_falla_com:
        info.update({'status_label': 'FALLA COM.', 'color_final': '#FFA500', 'blink': True})
        pozos_falla_com.append(id_p)
    else:
        val_bba, _ = data_scada.get(info['bomba'], (0, "N/A"))
        if val_bba >= 1:
            info.update({'status_label': 'OPERANDO', 'color_final': '#00FF00', 'blink': False})
            pozos_on.append(id_p)
            total_q += data_scada.get(info['caudal'], (0, ""))[0]
            total_p += data_scada.get(info['presion'], (0, ""))[0]
        else:
            info.update({'status_label': 'APAGADO', 'color_final': '#FF0000', 'blink': True})
            pozos_off.append(id_p)

for id_rb, info in mapa_rebombeos_dict.items():
    telemetria_status = str(info.get('telemetria', '')).strip().lower()
    if telemetria_status == "sin telemetria":
        info.update({'status_label': 'SIN TELEMETRÍA', 'color_final': '#808080', 'blink': False})
    else:
        pres_val, _ = data_scada.get(info['presion'], (0, "N/A"))
        if pres_val < 0.10:
            info.update({'status_label': 'APAGADO', 'color_final': '#FF0000', 'blink': True})
        else:
            info.update({'status_label': 'OPERANDO', 'color_final': '#00FF00', 'blink': False})

# 7. DETALLE DE SECTOR -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- 

if sector_seleccionado:
    st.markdown("""
        <style>
            :root { color-scheme: dark; }
            .stApp { background: #081421; color: #e4edf7; }
            header[data-testid="stHeader"] { background: #081421; display: none !important; }
            [data-testid="stSidebar"] { display: none !important; }
            .block-container { padding: 0rem 2rem 3.5rem !important; max-width: 1920px; margin-top: -25px !important; }
            h1 { font-size: 1.9rem !important; font-weight: 650 !important; letter-spacing: -0.045rem; padding-top: 0rem !important; margin-top: 0rem !important; }
            h3 { font-size: 1.03rem !important; font-weight: 600 !important; padding: .1rem 0 !important; }
            
            [data-testid="stVerticalBlockBorderWrapper"] > div { border-color: #22384d !important; border-radius: 12px !important; background: linear-gradient(135deg, #030d17 0%, #081c30 50%, #030d17 100%) !important; box-shadow: 0 8px 24px rgba(0, 0, 0, 0.5); }
            [data-testid="stCaptionContainer"] { color: #91a8bf; font-size: .78rem; }

            .dma-op-row {
                display: flex;
                justify-content: space-between;
                align-items: center;
                padding: 0.52rem 0;
                border-bottom: 1px solid rgba(31, 64, 104, 0.4);
                font-size: 0.85rem;
            }
            .dma-op-row:last-child { border-bottom: none; }
            .dma-op-label { color: #9ab0c7; display: flex; align-items: center; gap: 8px; }
            .dma-op-value { color: #f0f7ff; font-weight: 600; font-variant-numeric: tabular-nums; }

            div[data-baseweb="select"], div[data-baseweb="select"] > div, div[data-baseweb="select"] div {
                background-color: #030d17 !important; background: #030d17 !important;
            }
            div[data-baseweb="select"] > div {
                border: 1px solid #1f4068 !important; border-radius: 8px !important; color: #e4edf7 !important; box-shadow: 0 4px 12px rgba(0, 0, 0, 0.3) !important;
            }
            div[data-baseweb="select"] span { color: #e4edf7 !important; }
            div[data-baseweb="popover"] div { background-color: #0b1a29 !important; color: #e4edf7 !important; }

            @keyframes drop-pulse {
                0% { transform: scale(1); filter: drop-shadow(0 0 4px rgba(0, 212, 255, 0.6)); }
                50% { transform: scale(1.15); filter: drop-shadow(0 0 12px rgba(0, 212, 255, 1)); }
                100% { transform: scale(1); filter: drop-shadow(0 0 4px rgba(0, 212, 255, 0.6)); }
            }
            @keyframes line-glow {
                0% { opacity: 0.7; }
                50% { opacity: 1; filter: drop-shadow(0 0 8px rgba(0, 212, 255, 0.9)); }
                100% { opacity: 0.7; }
            }

            .miaa-logo-img { height: 42px; width: auto; max-width: 170px; object-fit: contain; filter: drop-shadow(0 0 6px rgba(0, 212, 255, 0.4)); margin-top: 6px; }
            .miaa-center-content { display: flex; flex-direction: column; align-items: center; justify-content: center; width: 100%; }
            .miaa-title-main { color: #ffffff; font-size: 1.55rem; font-weight: 700; margin: 0 0 6px 0; letter-spacing: -0.02rem; white-space: nowrap; text-align: center; line-height: 1.2; }
            .miaa-sector-highlight { color: #00d4ff; text-shadow: 0 0 10px rgba(0, 212, 255, 0.5); }
            .miaa-lines-row { display: flex; align-items: center; width: 100%; justify-content: center; gap: 14px; }
            .miaa-neon-bar { flex-grow: 1; height: 2px; background: linear-gradient(90deg, rgba(0,212,255,0) 0%, #00d4ff 100%); box-shadow: 0 0 8px #00d4ff; animation: line-glow 3s infinite ease-in-out; }
            .miaa-neon-bar.right-side { background: linear-gradient(90deg, #00d4ff 0%, rgba(0,212,255,0) 100%); }
            .miaa-animated-water-drop { width: 22px; height: 22px; animation: drop-pulse 2.5s infinite ease-in-out; flex-shrink: 0; }

            @keyframes pulse-glow {
                0% { transform: scale(1); filter: drop-shadow(0 0 2px rgba(71,175,208,0.4)); }
                50% { transform: scale(1.12); filter: drop-shadow(0 0 8px rgba(71,175,208,0.9)); }
                100% { transform: scale(1); filter: drop-shadow(0 0 2px rgba(71,175,208,0.4)); }
            }
            @keyframes radar-spin { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }
            @keyframes water-flow { 0% { stroke-dashoffset: 24; } 100% { stroke-dashoffset: 0; } }
            @keyframes float-up { 0%, 100% { transform: translateY(0); } 50% { transform: translateY(-3px); } }
            .anim-pulse { animation: pulse-glow 2.5s infinite ease-in-out; transform-origin: center; }
            .anim-spin { animation: radar-spin 8s infinite linear; transform-origin: center; }
            .anim-flow { stroke-dasharray: 6; animation: water-flow 1.5s infinite linear; }
            .anim-float { animation: float-up 3s infinite ease-in-out; }

            .card-indicador {
                background: linear-gradient(135deg, #122c42 0%, #0b1c2d 100%);
                border: 1px solid #27445e;
                border-top: 2px solid #47afd0;
                border-radius: 10px;
                padding: 14px 16px;
                min-height: 95px;
                display: flex;
                flex-direction: column;
                justify-content: center;
            }
            .label-indicador { font-size: 0.82rem; color: #9ab0c7; margin: 0; font-weight: 500; }
            .value-indicador { font-size: 1.6rem; color: #f0f7ff; font-weight: 700; margin: 4px 0 0 0; font-variant-numeric: tabular-nums; }
            iframe { border-radius: 8px; }

            /* Ocultar barra de atribución de Leaflet */
            .leaflet-control-attribution {
                display: none !important;
            }
        </style>
    """, unsafe_allow_html=True)

    if 'sector_seleccionado' not in locals() and 'sector_seleccionado' in st.session_state:
        sector_seleccionado = st.session_state['sector_seleccionado']
    if 'sector_elegido' not in locals():
        sector_elegido = globals().get('sector_seleccionado', 'Sector Desconocido')

    sec_val_actual = sector_seleccionado if 'sector_seleccionado' in locals() and sector_seleccionado else sector_elegido
    sec_id = str(sec_val_actual).split('.')[0].strip()
    sec_id_clean = re.sub(r'^[^\d]*', '', sec_id)
    
    datos_s = next((s for s in sectores if str(s.get('sector', '')).strip() == sec_id), None)
    
    if datos_s is None:
        datos_s = {
            'sector': sec_val_actual,
            'Distrito': 'Oriente',
            'Poblacion': 0,
            'Superficie': 0.0,
            'Long_Red': 42.6,
            'Vol_Prod': 0,
            'U_Domesticos': 0,
            'U_NoDom': 0,
            'Cons_m3': 0.0,
            'Vol_Medid': 0.0,
            'Vol_Fact': 0,
            'Balance_Estimado': 0.0,
            'geo': None,
            'Pozos_Sector': ''
        }

    def _fmt_indicador_postgres(val, decimals=2, integer_only=False, is_pct=False):
        if val is None or (isinstance(val, float) and pd.isna(val)):
            return "N/D"
        txt = str(val).strip()
        if not txt or txt.lower() in ("none", "nan", "nat", "n/d"):
            return "N/D"
        try:
            num = float(txt.replace("%", "").replace(",", "").strip())
            if pd.isna(num):
                return txt
            if integer_only:
                res = f"{num:,.0f}"
            else:
                res = f"{num:,.{decimals}f}"
            return f"{res}%" if is_pct else res
        except (ValueError, TypeError):
            return txt if (not is_pct or txt.endswith("%")) else f"{txt}%"

    # 1. EF -> Eficiencia Física (EF) en porcentaje
    val_ef = _fmt_indicador_postgres(datos_s.get("EF"), decimals=0, is_pct=True)

    # 2. ANF -> Agua No Facturada (ANF) exclusivamente de la columna ANF, en porcentaje
    val_anf = _fmt_indicador_postgres(datos_s.get("ANF"), decimals=0, is_pct=True)

    # 3. DOTACION -> Dotación
    val_dotacion = _fmt_indicador_postgres(datos_s.get("DOTACION"), integer_only=True)

    # 4. PERD_US_MES -> Pérd. Usuario-Mes
    val_perd_us_mes = _fmt_indicador_postgres(datos_s.get("PERD_US_MES"), decimals=2)

    # 5. FUGAS_KM -> Fugas por Km
    val_fugas_km = _fmt_indicador_postgres(datos_s.get("FUGAS_KM"), decimals=2)

    with st.container(border=True):
        head_col1, head_col2, head_col3 = st.columns([1.5, 5.5, 2.2], gap="medium")
        
        with head_col1:
            st.markdown(
                '<img class="miaa-logo-img" src="https://raw.githubusercontent.com/Miaa-Aguascalientes/Logos/38504978c8f77a4dac38ad476f74dbdee6af2cad/LogoMIAA.svg" alt="Logo MIAA">',
                unsafe_allow_html=True
            )

        with head_col2:
            st.markdown(f"""
                <div class="miaa-center-content">
                    <h1 class="miaa-title-main">Monitoreo de sector: <span class="miaa-sector-highlight">{sector_seleccionado}</span></h1>
                    <div class="miaa-lines-row">
                        <div class="miaa-neon-bar"></div>
                        <svg class="miaa-animated-water-drop" viewBox="0 0 24 24" fill="#00d4ff">
                            <path d="M12 2.69l5.66 5.66a8 8 0 1 1-11.31 0z"/>
                        </svg>
                        <div class="miaa-neon-bar right-side"></div>
                    </div>
                </div>
            """, unsafe_allow_html=True)

        with head_col3:
            opciones_periodo = [
                "Hoy", "Ayer", "Últimas 24 horas", "Últimas 48 horas", 
                "Esta semana", "Últimos 7 días", "Este Mes", 
                "Último mes", "Últimos 3 meses", "Últimos 6 meses", "Personalizado"
            ]
            opcion_periodo_tab = st.selectbox(
                "Periodo:",
                opciones_periodo,
                index=4,
                key="f_sector_periodo_tab_detalle"
            )

    st.write("")

    hoy_dt = datetime.now()
    medianoche = hoy_dt.replace(hour=0, minute=0, second=0, microsecond=0)
    f_fin_h = hoy_dt

    if opcion_periodo_tab == "Hoy":
        f_ini_h = medianoche
    elif opcion_periodo_tab == "Ayer":
        f_ini_h = medianoche - timedelta(days=1)
        f_fin_h = medianoche - timedelta(seconds=1)
    elif opcion_periodo_tab == "Últimas 24 horas":
        f_ini_h = hoy_dt - timedelta(hours=24)
    elif opcion_periodo_tab == "Últimas 48 horas":
        f_ini_h = hoy_dt - timedelta(hours=48)
    elif opcion_periodo_tab == "Esta semana":
        f_ini_h = medianoche - timedelta(days=medianoche.weekday())
    elif opcion_periodo_tab == "Últimos 7 días":
        f_ini_h = medianoche - timedelta(days=7)
    elif opcion_periodo_tab == "Este Mes":
        f_ini_h = hoy_dt.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    elif opcion_periodo_tab == "Último mes":
        f_ini_h = medianoche - timedelta(days=30)
    elif opcion_periodo_tab == "Últimos 3 meses":
        f_ini_h = medianoche - timedelta(days=90)
    elif opcion_periodo_tab == "Últimos 6 meses":
        f_ini_h = medianoche - timedelta(days=180)
    else:
        f_ini_h = medianoche - timedelta(days=7)

    def coincide_sector(item_dict):
        val_sec = str(item_dict.get('Sector') or item_dict.get('sector') or '').strip()
        s_actual_limpio = ''.join(c for c in str(sec_val_actual).upper() if c.isalnum())
        s_item_limpio = ''.join(c for c in val_sec.upper() if c.isalnum())
        return s_item_limpio == s_actual_limpio or val_sec.upper() == str(sec_val_actual).upper()

    dict_reg_all = cargar_puntos_de_control_desde_db() 
    dict_reg = {k: v for k, v in dict_reg_all.items() if coincide_sector(v)}
    
    dict_vrp_all = cargar_vrp_desde_db()
    dict_vrp_sec = {k: v for k, v in dict_vrp_all.items() if coincide_sector(v)}

    mapa_pc_all = cargar_puntos_criticos_desde_db()
    dict_pc_sec = {k: v for k, v in mapa_pc_all.items() if coincide_sector(v)}

    ids_p = [str(p).strip() for p in datos_s.get('Pozos_Sector', '').split(',')] if datos_s.get('Pozos_Sector') else []

    mapa_series_nombres = {}
    series_caudal_sector = []

    for k, r in dict_reg.items():
        s_val = r.get('Serie') or r.get('dispositivo') or k
        if s_val and str(s_val).strip().lower() not in ['none', 'n/a', 'null', '0']:
            serie_str = str(s_val).strip()
            mapa_series_nombres[serie_str] = r.get('nombre', f"Punto Control ({serie_str})")
            if any('CAUDAL' in str(v).upper() for v in r.get('variables', [])) or 'CAUDAL' in str(k).upper():
                series_caudal_sector.append(serie_str)

    for k, v in dict_vrp_sec.items():
        s_val = v.get('Serie') or k
        if s_val and str(s_val).strip().lower() not in ['none', 'n/a', 'null', '0']:
            serie_str = str(s_val).strip()
            mapa_series_nombres[serie_str] = v.get('nombre', f"VRP ({serie_str})")
            series_caudal_sector.append(serie_str)

    for k, pc in dict_pc_sec.items():
        s_val = pc.get('Serie') or k
        if s_val and str(s_val).strip().lower() not in ['none', 'n/a', 'null', '0']:
            mapa_series_nombres[str(s_val).strip()] = pc.get('Domicilio', f"Punto Crítico ({s_val})")

    tags_para_scada = []
    tags_agregados_set = set()
    
    for id_p in ids_p:
        if id_p in mapa_pozos_dict:
            p_info = mapa_pozos_dict[id_p]
            for kt in ['caudal', 'presion', 'nivel_tanque']:
                t_val = p_info.get(kt)
                if t_val and str(t_val).strip().lower() not in ['0', 'none', 'n/a', 'null']:
                    if str(t_val) not in tags_agregados_set:
                        tags_para_scada.append(str(t_val))
                        tags_agregados_set.add(str(t_val))

    scada_res_reg = cargar_datos_scada([str(t) for t in set(tags_para_scada) if t])

    ultimos_valores_mapa = {}
    if mapa_series_nombres:
        try:
            engine_tel = get_mysql_telemetria_engine()
            series_in_sql = "', '".join(list(mapa_series_nombres.keys()))
            q_ultimos_directo = f"""
                SELECT DISPOSITIVO, VARIABLE, VALOR, FECHA_HORA_LOGGER 
                FROM BD_MADRE 
                WHERE (DISPOSITIVO, FECHA_HORA_LOGGER) IN (
                    SELECT DISPOSITIVO, MAX(FECHA_HORA_LOGGER) 
                    FROM BD_MADRE 
                    WHERE DISPOSITIVO IN ('{series_in_sql}') 
                    GROUP BY DISPOSITIVO, VARIABLE
                )
            """
            df_ultimos = pd.read_sql(q_ultimos_directo, engine_tel)
            if not df_ultimos.empty:
                caudales_detectados = df_ultimos[df_ultimos['VARIABLE'].str.upper().str.contains('CAUDAL', na=False)]['DISPOSITIVO'].astype(str).tolist()
                series_caudal_sector = list(set(series_caudal_sector + caudales_detectados))

                for _, row in df_ultimos.iterrows():
                    dev = str(row['DISPOSITIVO']).strip()
                    var = str(row['VARIABLE']).strip()
                    val_db = row['VALOR']
                    if 'PRESION' in var.upper() and val_db is not None:
                        try:
                            val_db = float(val_db) * 10.0
                        except (ValueError, TypeError):
                            pass
                    if dev not in ultimos_valores_mapa:
                        ultimos_valores_mapa[dev] = {}
                    ultimos_valores_mapa[dev][var] = {'valor': val_db, 'fecha': row['FECHA_HORA_LOGGER']}
        except Exception:
            pass

    min_nocturno_str = "-"

    if series_caudal_sector:
        try:
            series_q_in = "', '".join(series_caudal_sector)
            q_nocturno = f"""
                SELECT FECHA_HORA_LOGGER AS Fecha, VALOR 
                FROM BD_MADRE 
                WHERE DISPOSITIVO IN ('{series_q_in}')
                  AND VARIABLE LIKE '%CAUDAL%'
                  AND FECHA_HORA_LOGGER BETWEEN '{f_ini_h}' AND '{f_fin_h}'
                ORDER BY FECHA_HORA_LOGGER ASC
            """
            df_noc = pd.read_sql(q_nocturno, engine_tel)
            if not df_noc.empty:
                df_noc['FECHA'] = pd.to_datetime(df_noc['Fecha'], errors='coerce')
                df_noc['VALOR'] = pd.to_numeric(df_noc['VALOR'], errors='coerce')
                
                mask_nocturno = (df_noc['FECHA'].dt.hour >= 22) | (df_noc['FECHA'].dt.hour < 6)
                df_noc_filtered = df_noc[mask_nocturno].dropna(subset=['VALOR'])

                if not df_noc_filtered.empty:
                    if (df_noc_filtered['VALOR'] == 0).any():
                        min_nocturno_str = "-"
                    else:
                        val_min = df_noc_filtered['VALOR'].min()
                        min_nocturno_str = f"{val_min:,.1f} <span style='font-size:0.8rem; font-weight:normal;'>L/s</span>"
        except Exception:
            pass

    demanda_estimada_val = datos_s.get('Cons_m3', 0.0)

    texto_nivel_tq = "Sin registro de nivel TQ"
    fec_nivel_tq_str = "N/A"
    for id_p in ids_p:
        if id_p in mapa_pozos_dict:
            p_info = mapa_pozos_dict[id_p]
            t_niv = p_info.get('nivel_tanque')
            if t_niv and str(t_niv).strip().lower() not in ['0', 'none', 'n/a', 'null']:
                val_niv, fec_niv = scada_res_reg.get(str(t_niv), (0.0, "N/A"))
                fec_str = fec_niv.strftime('%d/%m %H:%M') if hasattr(fec_niv, 'strftime') else str(fec_niv)
                texto_nivel_tq = f"{val_niv:,.2f} m"
                fec_nivel_tq_str = f"{fec_str} · En línea"
                break

    c1, c2, c3, c4, c5, c6 = st.columns(6)
    with c1:
        st.markdown(f'''<div class="card-indicador">
            <div style="display: flex; align-items: center; justify-content: center; gap: 8px;">
                <svg class="anim-flow" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#47afd0" stroke-width="2"><path d="M12 2v4m0 12v4M4.93 4.93l2.83 2.83m8.48 8.48l2.83 2.83"></path></svg>
                <p class="label-indicador" style="font-size: 13px; margin:0;">Eficiencia Física (EF)</p>
            </div>
            <p class="value-indicador" style="font-size: 1.35rem; text-align: center;">{val_ef}</p>
        </div>''', unsafe_allow_html=True)
    with c2:
        st.markdown(f'''<div class="card-indicador">
            <div style="display: flex; align-items: center; justify-content: center; gap: 8px;">
                <svg class="anim-float" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#47afd0" stroke-width="2"><path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"></path></svg>
                <p class="label-indicador" style="font-size: 13px; margin:0;">Agua No Facturada (ANF)</p>
            </div>
            <p class="value-indicador" style="font-size: 1.35rem; text-align: center;">{val_anf}</p>
        </div>''', unsafe_allow_html=True)
    with c3:
        st.markdown(f'''<div class="card-indicador">
            <div style="display: flex; align-items: center; justify-content: center; gap: 8px;">
                <svg class="anim-pulse" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#47afd0" stroke-width="2"><polyline points="23 6 13.5 15.5 8.5 10.5 1 18"></polyline><polyline points="17 6 23 6 23 12"></polyline></svg>
                <p class="label-indicador" style="font-size: 13px; margin:0;">Dotación</p>
            </div>
            <p class="value-indicador" style="font-size: 1.35rem; text-align: center;">{val_dotacion} <span style="font-size:0.8rem; font-weight:normal;">L/hab/d</span></p>
        </div>''', unsafe_allow_html=True)
    with c4:
        st.markdown(f'''<div class="card-indicador">
            <div style="display: flex; align-items: center; justify-content: center; gap: 8px;">
                <svg class="anim-float" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#47afd0" stroke-width="2"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"></path><circle cx="9" cy="7" r="4"></circle></svg>
                <p class="label-indicador" style="font-size: 13px; margin:0;">Pérd. Usuario-Mes</p>
            </div>
            <p class="value-indicador" style="font-size: 1.35rem; text-align: center;">{val_perd_us_mes} <span style="font-size:0.8rem; font-weight:normal;">m³</span></p>
        </div>''', unsafe_allow_html=True)
    with c5:
        st.markdown(f'''<div class="card-indicador">
            <div style="display: flex; align-items: center; justify-content: center; gap: 8px;">
                <svg class="anim-spin" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#47afd0" stroke-width="2"><circle cx="12" cy="12" r="10"></circle><path d="M12 6v6l4 2"></path></svg>
                <p class="label-indicador" style="font-size: 13px; margin:0;">Fugas por Km</p>
            </div>
            <p class="value-indicador" style="font-size: 1.35rem; text-align: center;">{val_fugas_km} <span style="font-size:0.8rem; font-weight:normal;">fugas/km</span></p>
        </div>''', unsafe_allow_html=True)
    with c6:
        st.markdown(f'''<div class="card-indicador">
            <div style="display: flex; align-items: center; justify-content: center; gap: 8px;">
                <svg class="anim-pulse" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#47afd0" stroke-width="2"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"></path></svg>
                <p class="label-indicador" style="font-size: 13px; margin:0;">Mínimo nocturno</p>
            </div>
            <p class="value-indicador" style="font-size: 1.35rem; text-align: center;">{min_nocturno_str}</p>
        </div>''', unsafe_allow_html=True)
    st.write("")

    col_izq, col_der = st.columns([0.7, 1.3])

# =========================================================================== INICIO DE MAPA SECTORES ============================================================================================================
    
    with col_izq:
        st.markdown(f"""
            <div style="background: #0b1a29; border: 1px solid #1f4068; padding: 10px 15px; border-radius: 8px 8px 0 0; margin-bottom: 0px;">
                <p style="color: #ffffff; font-size: 1.05rem; font-weight: bold; margin: 0;">Sector y puntos de medición</p>
                <p style="color: #888888; font-size: 0.78rem; margin: 2px 0 0 0;">{sector_elegido} - Distrito {datos_s.get('Distrito', 'Oriente')}</p>
            </div>
        """, unsafe_allow_html=True)

        m_sec = folium.Map(location=[21.8820, -102.2800], zoom_start=12, tiles=None, height=360, attribution_control=False)
        
        folium.TileLayer(
            tiles='https://mt1.google.com/vt/lyrs=y&x={x}&y={y}&z={z}', 
            attr='Google', 
            name='Vista Satélite', 
            overlay=False
        ).add_to(m_sec)
        
        folium.TileLayer(
            tiles='https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
            attr='Esri',
            name='Satélite (Esri)',
            overlay=False,
            control=True
        ).add_to(m_sec)

        api_key = "cb1_26ji_1_864817f3cb73c0bdbe0daccd"
        folium.TileLayer(
            tiles=f"https://{{s}}.basemaps.cartocdn.com/rastertiles/dark_all/{{z}}/{{x}}/{{y}}.png?key={api_key}",
            name="Vista Nocturna",
            attr='&copy; OpenStreetMap contributors &copy; CARTO',
            subdomains="abcd",
            max_zoom=20,
            overlay=False,
            control=True
        ).add_to(m_sec)

        capa_sector = folium.FeatureGroup(name="Límite del sector", overlay=True, control=True).add_to(m_sec)
        capa_control = folium.FeatureGroup(name="Puntos de control", overlay=True, control=True).add_to(m_sec)
        capa_criticos = folium.FeatureGroup(name="Puntos críticos", overlay=True, control=True).add_to(m_sec)
        capa_vrp = folium.FeatureGroup(name="VRP", overlay=True, control=True).add_to(m_sec)
        capa_pozos = folium.FeatureGroup(name="Pozos", overlay=True, control=True).add_to(m_sec)

        if datos_s and datos_s.get('geo'):
            try:
                geo_data = json.loads(datos_s['geo'])
                folium_geo = folium.GeoJson(
                    geo_data, 
                    style_function=lambda x: {'fillColor': '#00d4ff', 'color': '#ffffff', 'weight': 2, 'fillOpacity': 0.15},
                    name="Límite del sector"
                ).add_to(capa_sector)
                m_sec.fit_bounds(folium_geo.get_bounds(), padding=(30, 30), max_zoom=15)
            except: 
                pass

        for r_k, r in dict_reg.items():
            serie_reg = str(r.get('Serie', r_k)).strip()
            vals_dev = ultimos_valores_mapa.get(serie_reg, {})
            
            html_vars_detalle = ""
            for var_name, info_v in vals_dev.items():
                val_num = info_v.get('valor', 0.0)
                try:
                    val_num = float(val_num) if val_num is not None else 0.0
                except (ValueError, TypeError):
                    val_num = 0.0

                var_label_display = var_name
                if var_label_display in ["Presion1", "Presion2"]:
                    var_label_display = "P1" if var_label_display == "Presion1" else "P2"
                elif var_label_display == "Caudal1":
                    var_label_display = "Q1"

                unidad_v = "L/s" if "CAUDAL" in var_name.upper() else ("mca" if "PRESION" in var_name.upper() else ("V" if "VOLT" in var_name.upper() else ""))
                html_vars_detalle += f"&bull; {var_label_display}: <b>{val_num:.2f} {unidad_v}</b><br>"
            
            if not html_vars_detalle:
                html_vars_detalle = "Sin registros recientes<br>"

            html_popup_reg = f"""
                <div style="background:#000; color:white; padding:10px; border-radius:8px; border:1px solid #00FFFF; width:230px;">
                    <b style="color:#00FFFF;">{r.get('nombre', 'Punto de Control')}</b><br>
                    <small style="color:#aaa;">SN: {serie_reg}</small><hr style="border-color:#333; margin:6px 0;">
                    {html_vars_detalle}
                </div>
            """
            icon_html = """<div style="position: relative; width: 26px; height: 26px;"><div style="width: 18px; height: 18px; background: radial-gradient(circle at 30% 30%, #66ccff, #007bff, #003366); border-radius: 50%; box-shadow: 2px 3px 5px rgba(0,0,0,0.6); position: absolute; top: 0; left: 4px; z-index: 2;"></div></div>"""
            folium.Marker(location=r['coord'], icon=folium.DivIcon(icon_size=(26, 30), icon_anchor=(13, 25), html=icon_html), popup=folium.Popup(html_popup_reg, max_width=250)).add_to(capa_control)
            folium.Marker(location=r['coord'], icon=folium.features.DivIcon(icon_size=(250,30), icon_anchor=(-12, 30), html=f'<div style="font-size: 8.5pt; color: #00FFFF; font-weight: bold; text-shadow: 1px 1px 3px #000; background: rgba(0,0,0,0.65); padding: 1px 6px; border-radius: 4px; border: 1px solid rgba(0,255,255,0.4);">SN: {serie_reg} • Registrador</div>')).add_to(capa_control)

        for id_pc, pc in dict_pc_sec.items():
            domicilio_texto = pc.get('Domicilio', 'S/D')
            serie_pc = str(pc.get('Serie', id_pc)).strip()
            vals_pc = ultimos_valores_mapa.get(serie_pc, {})
            
            html_vars_pc = ""
            for var_name, info_v in vals_pc.items():
                val_num = info_v.get('valor', 0.0)
                try:
                    val_num = float(val_num) if val_num is not None else 0.0
                except (ValueError, TypeError):
                    val_num = 0.0

                var_label_display = var_name
                if var_label_display in ["Presion1", "Presion2"]:
                    var_label_display = "P1" if var_label_display == "Presion1" else "P2"
                elif var_label_display == "Caudal1":
                    var_label_display = "Q1"

                unidad_v = "mca" if "PRESION" in var_name.upper() else ("V" if "VOLT" in var_name.upper() else "")
                html_vars_pc += f"&bull; {var_label_display}: <b>{val_num:.2f} {unidad_v}</b><br>"
            
            if not html_vars_pc:
                html_vars_pc = "Sin registros recientes<br>"

            html_pc = f"""
                <div style="background:#000; color:white; padding:10px; border-radius:8px; border:1px solid #FF00FF; width:200px;">
                    <b style="color:#FF00FF;">PUNTO CRÍTICO</b><br><small>{domicilio_texto}</small><hr style="border-color:#333; margin:6px 0;">
                    {html_vars_pc}
                </div>
            """
            icon_html_pc = """<div style="position: relative; width: 26px; height: 26px;"><div style="width: 18px; height: 18px; background: radial-gradient(circle at 30% 30%, #ff4d4d, #ff0000, #800000); border-radius: 50%; box-shadow: 2px 3px 5px rgba(0,0,0,0.6); position: absolute; top: 0; left: 4px; z-index: 2;"></div></div>"""
            folium.Marker(location=pc['coord'], icon=folium.DivIcon(icon_size=(26, 30), icon_anchor=(13, 25), html=icon_html_pc), popup=folium.Popup(html_pc, max_width=250)).add_to(capa_criticos)
            folium.Marker(location=pc['coord'], icon=folium.features.DivIcon(icon_size=(250,30), icon_anchor=(-12, 30), html=f'<div style="font-size: 8.5pt; color: #FF00FF; font-weight: bold; text-shadow: 1px 1px 3px #000; background: rgba(0,0,0,0.65); padding: 1px 6px; border-radius: 4px; border: 1px solid rgba(255,0,255,0.4);">NS: {serie_pc} • Punto critico</div>')).add_to(capa_criticos)

        for id_vrp, vrp in dict_vrp_sec.items():
            serie_vrp = str(vrp.get('Serie', id_vrp)).strip()
            vals_vrp = ultimos_valores_mapa.get(serie_vrp, {})
            
            html_vars_vrp = ""
            for var_name, info_v in vals_vrp.items():
                val_num = info_v.get('valor', 0.0)
                try:
                    val_num = float(val_num) if val_num is not None else 0.0
                except (ValueError, TypeError):
                    val_num = 0.0

                var_label_display = var_name
                if var_label_display in ["Presion1", "Presion2"]:
                    var_label_display = "P1" if var_label_display == "Presion1" else "P2"
                elif var_label_display == "Caudal1":
                    var_label_display = "Q1"

                unidad_v = "L/s" if "CAUDAL" in var_name.upper() else ("mca" if "PRESION" in var_name.upper() else ("V" if "VOLT" in var_name.upper() else ""))
                html_vars_vrp += f"&bull; {var_label_display}: <b>{val_num:.2f} {unidad_v}</b><br>"
            
            if not html_vars_vrp:
                html_vars_vrp = "Sin registros recientes<br>"

            html_vrp = f"""
                <div style="background:#000; color:white; padding:10px; border-radius:8px; border:1px solid #00FFCC; width:220px;">
                    <b style="color:#00FFCC;">VÁLVULA VRP</b><br><small>{vrp.get('nombre', 'S/N')}</small><br><small style="color:#aaa;">SN: {serie_vrp}</small><hr style="border-color:#333; margin:6px 0;">
                    {html_vars_vrp}
                </div>
            """
            icon_html_vrp = """<div style="position: relative; width: 26px; height: 26px;"><div style="width: 18px; height: 18px; background: radial-gradient(circle at 30% 30%, #a1ffce, #28a745, #004d1a); border-radius: 50%; box-shadow: 2px 3px 5px rgba(0,0,0,0.6); position: absolute; top: 0; left: 4px; z-index: 2;"></div></div>"""
            folium.Marker(location=vrp['coord'], icon=folium.DivIcon(icon_size=(26, 30), icon_anchor=(13, 25), html=icon_html_vrp), popup=folium.Popup(html_vrp, max_width=250)).add_to(capa_vrp)
            folium.Marker(location=vrp['coord'], icon=folium.features.DivIcon(icon_size=(250,30), icon_anchor=(-12, 30), html=f'<div style="font-size: 8.5pt; color: #00FFCC; font-weight: bold; text-shadow: 1px 1px 3px #000; background: rgba(0,0,0,0.65); padding: 1px 6px; border-radius: 4px; border: rgba(0,255,204,0.4);">SN: {serie_vrp} • Vrp</div>')).add_to(capa_vrp)

        tags_bomba_mapa = []
        for id_p in ids_p:
            if id_p in mapa_pozos_dict:
                p_info = mapa_pozos_dict[id_p]
                t_bomba = p_info.get('bomba')
                if t_bomba and str(t_bomba).strip().lower() not in ['0', 'none', 'n/a', 'null']:
                    if str(t_bomba).strip().lower() != 'sin telemetria':
                        if str(t_bomba) not in tags_bomba_mapa:
                            tags_bomba_mapa.append(str(t_bomba))

        scada_res_bombas = cargar_datos_scada([str(t) for t in set(tags_bomba_mapa) if t]) if tags_bomba_mapa else {}

        for id_p in ids_p:
            if id_p in mapa_pozos_dict:
                p_info = mapa_pozos_dict[id_p]
                coord_pz = p_info.get('coord')
                if coord_pz:
                    val_bomba_str = str(p_info.get('bomba', '')).strip()
                    t_pz_q = p_info.get('caudal')
                    val_q_pz, _ = scada_res_reg.get(str(t_pz_q), (0.0, "N/A")) if t_pz_q else (0.0, "N/A")

                    if val_bomba_str.lower() == 'sin telemetria' or not val_bomba_str or val_bomba_str.lower() in ['none', 'n/a', 'null', '0']:
                        color_pz = "#808080"
                        estado_txt = "Sin Telemetría"
                    else:
                        val_bomba_scada, _ = scada_res_bombas.get(val_bomba_str, (0.0, "N/A"))
                        es_encendido = val_bomba_scada > 0.5
                        color_pz = "#00ff00" if es_encendido else "#ff4d4d"
                        estado_txt = 'Encendido' if es_encendido else 'Apagado'
                    
                    id_p_limpio = str(id_p).strip()
                    if id_p_limpio.upper().startswith('PR'):
                        id_p_limpio = 'R' + id_p_limpio[2:]
                    elif id_p_limpio.upper().startswith('PP'):
                        id_p_limpio = id_p_limpio[1:]
                    elif not id_p_limpio.upper().startswith('P') and not id_p_limpio.upper().startswith('R'):
                        id_p_limpio = 'P' + id_p_limpio

                    html_popup_pz = f"""<div style="background:#000; color:white; padding:10px; border-radius:8px; border:1px solid {color_pz}; width:200px;"><b style="color:{color_pz};">POZO {id_p_limpio}</b><br>Estado Bomba: {estado_txt}<br>Caudal: {val_q_pz:.2f} L/s</div>"""
                    icon_html_pz = f"""<div style="position: relative; width: 26px; height: 26px;"><div style="width: 16px; height: 16px; background: {color_pz}; border-radius: 50%; box-shadow: 0 0 8px {color_pz}; position: absolute; top: 5px; left: 5px; z-index: 2;"></div></div>"""
                    folium.Marker(location=coord_pz, icon=folium.DivIcon(icon_size=(26, 26), icon_anchor=(13, 13), html=icon_html_pz), popup=folium.Popup(html_popup_pz, max_width=250)).add_to(capa_pozos)
                    folium.Marker(location=coord_pz, icon=folium.features.DivIcon(icon_size=(200,30), icon_anchor=(-12, 15), html=f'<div style="font-size: 8.5pt; color: {color_pz}; font-weight: bold; text-shadow: 1px 1px 3px #000; background: rgba(0,0,0,0.65); padding: 1px 6px; border-radius: 4px; border: {color_pz};">{id_p_limpio}</div>')).add_to(capa_pozos)

        folium.LayerControl(collapsed=True).add_to(m_sec)
        Fullscreen(position='topleft').add_to(m_sec)

        folium_static(m_sec, width=None, height=360)

        st.markdown("""
            <div style="
                position: relative;
                margin-top: -175px;
                margin-left: 12px;
                width: 190px;
                background: rgba(11, 26, 41, 0.95);
                backdrop-filter: blur(4px);
                border: 1px solid #1f4068;
                border-radius: 6px;
                padding: 6px 9px;
                font-family: sans-serif;
                font-size: 11px;
                color: #ffffff;
                box-shadow: 0 4px 12px rgba(0,0,0,0.8);
                z-index: 99;
                pointer-events: none;
            ">
                <div style="font-weight: bold; margin-bottom: 3px; color: #00d4ff; border-bottom: 1px solid #1f4068; padding-bottom: 2px;">Leyenda</div>
                <div style="display: flex; align-items: center; gap: 6px; margin-bottom: 3px;">
                    <span style="width: 10px; height: 10px; background-color: #ff4d4d; border-radius: 50%; display: inline-block;"></span>
                    <span>Punto crítico</span>
                </div>
                <div style="display: flex; align-items: center; gap: 6px; margin-bottom: 3px;">
                    <span style="width: 10px; height: 10px; background-color: #00ff00; border-radius: 50%; display: inline-block;"></span>
                    <span>Pozos</span>
                </div>
                <div style="display: flex; align-items: center; gap: 6px; margin-bottom: 3px;">
                    <span style="width: 10px; height: 10px; background-color: #007bff; border-radius: 50%; display: inline-block;"></span>
                    <span>Punto de control</span>
                </div>
                <div style="display: flex; align-items: center; gap: 6px;">
                    <span style="width: 10px; height: 10px; background-color: #a1ffce; border-radius: 50%; display: inline-block;"></span>
                    <span>Vrp</span>
                </div>
            </div>
        """, unsafe_allow_html=True)

    
    with col_der:
        st.markdown(f"""
            <div style="background: #0b1a29; border: 1px solid #1f4068; padding: 10px 15px; border-radius: 8px 8px 0 0; margin-bottom: 0px;">
                <p style="color: #ffffff; font-size: 1.05rem; font-weight: bold; margin: 0;">Comportamiento hidráulico</p>
            </div>
        """, unsafe_allow_html=True)

        fig = go.Figure()

        dias_es = {0: 'Lun', 1: 'Mar', 2: 'Mié', 3: 'Jue', 4: 'Vie', 5: 'Sáb', 6: 'Dom'}
        meses_es = {1: 'Ene', 2: 'Feb', 3: 'Mar', 4: 'Abr', 5: 'May', 6: 'Jun', 7: 'Jul', 8: 'Ago', 9: 'Sep', 10: 'Oct', 11: 'Nov', 12: 'Dic'}

        f_ini_dia = f_ini_h.replace(hour=0, minute=0, second=0, microsecond=0)
        f_fin_dia = f_fin_h.replace(hour=23, minute=59, second=59, microsecond=0)
        fechas_lineas = pd.date_range(start=f_ini_dia, end=f_fin_dia, freq='D')
        num_dias = len(fechas_lineas)
        paso = 1 if num_dias <= 15 else (2 if num_dias <= 30 else 5)
        ticks_filtrados = fechas_lineas[::paso]

        etiquetas_filtradas = [
            f"{d.strftime('%H:%M')}<br>{dias_es[d.dayofweek]} {d.day}-{meses_es[d.month]}-{d.year}"
            for d in ticks_filtrados
        ]

        idx_q = 0
        idx_p = 0
        colores_azules_pc = ["#8acbf5", "#0088ff", "#3399ff", "#1a75ff"]
        colores_verdes_pc = ["#73e6b0", "#00ffaa", "#00cc66", "#33ff99"]

        # --- 1. GRAFICAR PUNTOS DE CONTROL (Caudal tipo área, Presión normal) ---
        series_puntos_control = [str(r.get('Serie', k)).strip() for k, r in dict_reg.items() if r.get('Serie') or k]
        if series_puntos_control:
            try:
                engine_tel = get_mysql_telemetria_engine()
                series_in_sql = "', '".join(series_puntos_control)
                q_madre_sector = f"""
                    SELECT FECHA_HORA_LOGGER AS Fecha, DISPOSITIVO AS Serie, VARIABLE, VALOR 
                    FROM BD_MADRE 
                    WHERE DISPOSITIVO IN ('{series_in_sql}')
                      AND VARIABLE != 'Volt_bateria'
                      AND FECHA_HORA_LOGGER BETWEEN '{f_ini_h}' AND '{f_fin_h}'
                    ORDER BY FECHA_HORA_LOGGER ASC
                """
                df_madre_sector = pd.read_sql(q_madre_sector, engine_tel)
                
                if not df_madre_sector.empty:
                    df_madre_sector['FECHA'] = pd.to_datetime(df_madre_sector['Fecha'], errors='coerce')
                    df_madre_sector['Serie_str'] = df_madre_sector['Serie'].astype(str).str.strip()
                    
                    is_not_caudal = ~df_madre_sector['VARIABLE'].str.upper().str.contains('CAUDAL', na=False)
                    df_madre_sector['VALOR'] = pd.to_numeric(df_madre_sector['VALOR'], errors='coerce')
                    df_madre_sector.loc[is_not_caudal, 'VALOR'] *= 10.0

                    for r_k, r_info in dict_reg.items():
                        serie_raw = str(r_info.get('Serie', r_k)).strip()
                        nombre_reg = r_info.get('nombre', f"SN:{serie_raw}")
                        df_temp_s = df_madre_sector[df_madre_sector['Serie_str'] == serie_raw]

                        if not df_temp_s.empty:
                            for var_name, df_v_group in df_temp_s.groupby('VARIABLE'):
                                df_v_group = df_v_group.sort_values('FECHA')
                                if df_v_group['VALOR'].notna().any():
                                    is_caudal = 'CAUDAL' in str(var_name).upper()
                                    
                                    var_label_display = str(var_name)
                                    if var_label_display in ["Presion1", "Presion2"]:
                                        var_label_display = "P1" if var_label_display == "Presion1" else "P2"
                                    elif var_label_display == "Caudal1":
                                        var_label_display = "Q1"

                                    if is_caudal:
                                        color_q = colores_azules_pc[idx_q % len(colores_azules_pc)]
                                        idx_q += 1
                                        fig.add_trace(go.Scatter(
                                            x=df_v_group['FECHA'], y=df_v_group['VALOR'],
                                            name=f"{nombre_reg} - {var_label_display}",
                                            yaxis="y1", mode='lines+markers',
                                            line=dict(width=2, color=color_q),
                                            marker=dict(size=4, symbol='circle'),
                                            fill='tozeroy',  # Caudal / Q de tipo área
                                            fillcolor="rgba(138, 203, 245, 0.15)",
                                            hovertemplate=f'<b>{nombre_reg} - {var_label_display}</b>: %{{y:.2f}} L/s<extra></extra>'
                                        ))
                                    else:
                                        color_p = colores_verdes_pc[idx_p % len(colores_verdes_pc)]
                                        idx_p += 1
                                        fig.add_trace(go.Scatter(
                                            x=df_v_group['FECHA'], y=df_v_group['VALOR'],
                                            name=f"{nombre_reg} - {var_label_display}",
                                            yaxis="y2", mode='lines+markers',
                                            line=dict(width=2, color=color_p),
                                            marker=dict(size=4, symbol='circle'),
                                            fill=None,  # Presión normal sin área
                                            hovertemplate=f'<b>{nombre_reg} - {var_label_display}</b>: %{{y:.2f}} mca<extra></extra>'
                                        ))
            except Exception:
                pass

        # --- 2. GRAFICAR VRPs ---
        series_vrp_list = [str(v_info.get('Serie', v_key)) for v_key, v_info in dict_vrp_sec.items() if v_info.get('Serie') or v_key]
        if dict_vrp_sec and series_vrp_list:
            try:
                series_vrp_in = "', '".join(series_vrp_list)
                q_madre_vrp = f"""
                    SELECT FECHA_HORA_LOGGER AS Fecha, DISPOSITIVO AS Serie, VARIABLE, VALOR 
                    FROM BD_MADRE 
                    WHERE DISPOSITIVO IN ('{series_vrp_in}')
                      AND VARIABLE != 'Volt_bateria'
                      AND FECHA_HORA_LOGGER BETWEEN '{f_ini_h} 00:00:00' AND '{f_fin_h} 23:59:59'
                    ORDER BY FECHA_HORA_LOGGER ASC
                """
                df_madre_vrp = pd.read_sql(q_madre_vrp, engine_tel)
                if not df_madre_vrp.empty:
                    df_madre_vrp['FECHA'] = pd.to_datetime(df_madre_vrp['Fecha'], errors='coerce')
                    df_madre_vrp['Serie_str'] = df_madre_vrp['Serie'].astype(str).str.strip()
                    
                    is_not_caudal_vrp = ~df_madre_vrp['VARIABLE'].str.upper().str.contains('CAUDAL', na=False)
                    df_madre_vrp['VALOR'] = pd.to_numeric(df_madre_vrp['VALOR'], errors='coerce')
                    df_madre_vrp.loc[is_not_caudal_vrp, 'VALOR'] *= 10.0
                    
                    colores_vrp = ["#00ffcc", "#28a745", "#a1ffce", "#00cc66"]
                    idx_vrp_c = 0
                    for v_key, v_info in dict_vrp_sec.items():
                        serie_raw = str(v_info.get('Serie', v_key)).strip()
                        nombre_vrp = v_info.get('nombre', f'VRP {serie_raw}')
                        df_temp = df_madre_vrp[df_madre_vrp['Serie_str'] == serie_raw]
                        if not df_temp.empty:
                            for var_name, df_v_group in df_temp.groupby('VARIABLE'):
                                df_v_group = df_v_group.sort_values('FECHA').dropna(subset=['VALOR'])
                                if not df_v_group.empty:
                                    color_trace_vrp = colores_vrp[idx_vrp_c % len(colores_vrp)]
                                    idx_vrp_c += 1
                                    is_q_vrp = 'CAUDAL' in str(var_name).upper()

                                    var_label_display = str(var_name)
                                    if var_label_display in ["Presion1", "Presion2"]:
                                        var_label_display = "P1" if var_label_display == "Presion1" else "P2"
                                    elif var_label_display == "Caudal1":
                                        var_label_display = "Q1"

                                    fig.add_trace(go.Scatter(
                                        x=df_v_group['FECHA'], y=df_v_group['VALOR'],
                                        name=f"{nombre_vrp} - {var_label_display}",
                                        yaxis="y1" if is_q_vrp else "y2", mode='lines+markers',
                                        marker=dict(size=4, symbol='circle'),
                                        line=dict(width=2, color=color_trace_vrp),
                                        fill='tozeroy' if is_q_vrp else None,  # Si es Q en VRP, tipo área
                                        fillcolor="rgba(0, 255, 204, 0.15)" if is_q_vrp else None,
                                        hovertemplate=f'<b>{nombre_vrp} - {var_label_display}</b><br>Valor: %{{y:.2f}}<extra></extra>'
                                    ))
            except Exception:
                pass

        # --- 3. GRAFICAR PUNTOS CRÍTICOS ---
        series_pc_list = [str(pc_info.get('Serie', pc_key)) for pc_key, pc_info in dict_pc_sec.items() if pc_info.get('Serie') or pc_key]
        if dict_pc_sec and series_pc_list:
            try:
                series_pc_in = "', '".join(series_pc_list)
                q_madre_pc_hc = f"""
                    SELECT FECHA_HORA_LOGGER AS Fecha, DISPOSITIVO AS Serie, VARIABLE, VALOR 
                    FROM BD_MADRE 
                    WHERE DISPOSITIVO IN ('{series_pc_in}')
                      AND VARIABLE != 'Volt_bateria'
                      AND VARIABLE NOT LIKE '%CAUDAL%'
                      AND FECHA_HORA_LOGGER BETWEEN '{f_ini_h} 00:00:00' AND '{f_fin_h} 23:59:59'
                    ORDER BY FECHA_HORA_LOGGER ASC
                """
                df_madre_pc_hc = pd.read_sql(q_madre_pc_hc, engine_tel)
                if not df_madre_pc_hc.empty:
                    df_madre_pc_hc['FECHA'] = pd.to_datetime(df_madre_pc_hc['Fecha'], errors='coerce')
                    df_madre_pc_hc['Serie_str'] = df_madre_pc_hc['Serie'].astype(str).str.strip()
                    df_madre_pc_hc['VALOR'] = pd.to_numeric(df_madre_pc_hc['VALOR'], errors='coerce') * 10.0
                    
                    colores_pc_hc = ["#ff4d4d", "#ff8080", "#ffb3b3", "#ff1a1a"]
                    idx_pc_hc = 0
                    for pc_key, pc_info in dict_pc_sec.items():
                        serie_raw = str(pc_info.get('Serie', pc_key)).strip()
                        domicilio_nombre = pc_info.get('Domicilio', pc_info.get('nombre', f'PC {serie_raw}'))
                        df_temp = df_madre_pc_hc[df_madre_pc_hc['Serie_str'] == serie_raw]
                        if not df_temp.empty:
                            for var_name, df_v_group in df_temp.groupby('VARIABLE'):
                                df_v_group = df_v_group.sort_values('FECHA').dropna(subset=['VALOR'])
                                if not df_v_group.empty:
                                    color_trace_pc_hc = colores_pc_hc[idx_pc_hc % len(colores_pc_hc)]
                                    idx_pc_hc += 1

                                    var_label_display = str(var_name)
                                    if var_label_display in ["Presion1", "Presion2"]:
                                        var_label_display = "P1" if var_label_display == "Presion1" else "P2"
                                    elif var_label_display == "Caudal1":
                                        var_label_display = "Q1"

                                    fig.add_trace(go.Scatter(
                                        x=df_v_group['FECHA'], y=df_v_group['VALOR'],
                                        name=f"PC: {domicilio_nombre} - {var_label_display}",
                                        yaxis="y2", mode='lines+markers',
                                        marker=dict(size=4, symbol='circle'),
                                        line=dict(width=2, color=color_trace_pc_hc),
                                        fill=None,
                                        visible='legendonly',
                                        hovertemplate=f'<b>PC: {domicilio_nombre} - {var_label_display}</b><br>Valor: %{{y:.2f}} mca<extra></extra>'
                                    ))
            except Exception:
                pass

        # --- 4. GRAFICAR POZOS DEL SECTOR (Caudal tipo área, Nivel TQ normal sin área) ---
        tags_pozos_visualizar = []
        mapeo_pozos_config = {}
        for id_p in ids_p:
            if id_p in mapa_pozos_dict:
                p_info = mapa_pozos_dict[id_p]
                conf_pz = [
                    ('caudal', f"Pozo {id_p} - Q", "y1"),
                    ('presion', f"Pozo {id_p} - P", "y2"),
                    ('nivel_tanque', "Nivel TQ", "y3")
                ]
                for key_t, lb, axis_target in conf_pz:
                    tag_v = p_info.get(key_t)
                    if tag_v and str(tag_v).strip().lower() not in ['0', 'none', 'n/a', 'null']:
                        if str(tag_v) not in tags_pozos_visualizar:
                            tags_pozos_visualizar.append(str(tag_v))
                            mapeo_pozos_config[str(tag_v)] = {'label': lb, 'axis': axis_target}

        if tags_pozos_visualizar:
            try:
                engine_h = get_mysql_scada_engine()
                tags_unicos_query = "', '".join([str(t) for t in set(tags_pozos_visualizar) if t])
                if tags_unicos_query:
                    q_hist = f"SELECT h.FECHA, h.VALUE, r.NAME as TAG FROM vfitagnumhistory h JOIN VfiTagRef r ON h.GATEID = r.GATEID WHERE r.NAME IN ('{tags_unicos_query}') AND h.FECHA BETWEEN '{f_ini_h}' AND '{f_fin_h}' ORDER BY h.FECHA ASC"
                    df_h = pd.read_sql(q_hist, engine_h)

                    if not df_h.empty:
                        df_h['FECHA'] = pd.to_datetime(df_h['FECHA'])
                        for tag_name in tags_pozos_visualizar:
                            df_tag = df_h[df_h['TAG'] == tag_name].sort_values('FECHA')
                            if not df_tag.empty:
                                cfg = mapeo_pozos_config[tag_name]
                                target_axis = cfg['axis']

                                if target_axis == "y1": unidad_pc = "L/s"
                                elif target_axis == "y3": unidad_pc = "m"
                                else: unidad_pc = "mca"

                                val_y_series = pd.to_numeric(df_tag['VALUE'], errors='coerce')
                                if target_axis == "y2":
                                    val_y_series = val_y_series * 10.0

                                if target_axis == "y3":
                                    color_base = "#d400ff"
                                    vis_estado = True
                                    fill_mode = None  # El Nivel del Tanque (TQ) se muestra normal, sin área
                                elif target_axis == "y1":
                                    color_base = "#00d4ff"
                                    vis_estado = 'legendonly'
                                    fill_mode = 'tozeroy'  # Caudal / Q de tipo área
                                else:
                                    color_base = "#00ff00"
                                    vis_estado = 'legendonly'
                                    fill_mode = None

                                fig.add_trace(go.Scatter(
                                    x=df_tag['FECHA'], y=val_y_series, name=cfg['label'], 
                                    yaxis=target_axis, mode='lines+markers',
                                    line=dict(width=2, color=color_base),
                                    marker=dict(size=4, symbol='circle'),
                                    fill=fill_mode,
                                    fillcolor="rgba(0, 212, 255, 0.15)" if fill_mode else None,
                                    visible=vis_estado,
                                    hovertemplate='<b>%{fullData.name}</b>: %{y:.2f} ' + unidad_pc + '<extra></extra>'
                                ))
            except Exception:
                pass

        delta = pd.Timedelta(minutes=7.5)
        for d in fechas_lineas:
            es_lunes = (d.dayofweek == 0)
            fig.add_vrect(x0=d - delta, x1=d + delta, fillcolor="gray", opacity=0.2, layer="below", line_width=0)
            fig.add_vline(x=d, line_width=1.5, line_dash="dash", line_color="#fffb00" if es_lunes else "white", opacity=0.5, layer="above")

        fig.update_layout(
            paper_bgcolor='rgba(11,26,41,1)', plot_bgcolor='rgba(11,26,41,1)', height=380, 
            margin=dict(l=40, r=20, t=25, b=10), hovermode="x unified", 
            legend=dict(
                orientation="h", 
                yanchor="bottom", 
                y=1.04, 
                x=0.5, 
                xanchor="center", 
                font=dict(color="white", size=11),
                itemwidth=30
            ),
            xaxis=dict(domain=[0, 0.90], range=[f_ini_h, f_fin_h], color="#888888", showgrid=False, tickvals=ticks_filtrados, ticktext=etiquetas_filtradas, tickangle=0),
            
            yaxis=dict(
                title=dict(text="Caudal (L/s)", font=dict(color="#00d4ff")),
                tickfont=dict(color="#00d4ff"),
                color="#00d4ff",
                showgrid=True, 
                gridcolor="#16304a"
            ),
            
            yaxis2=dict(
                title=dict(text="Presión (mca)", font=dict(color="#00ff00"), standoff=15), 
                tickfont=dict(color="#00ff00"),
                side="right", 
                overlaying="y", 
                anchor="free", 
                position=0.94, 
                color="#00ff00", 
                showgrid=False,
                rangemode="tozero",
                tickformat="d",
                showline=True,
                linecolor="#22384d",
                linewidth=1,
                ticks="outside",
                ticklen=6,
                tickwidth=1
            ),
            
            yaxis3=dict(
                title=dict(text="Nivel Tq (mts)", font=dict(color="#d400ff"), standoff=15), 
                tickfont=dict(color="#d400ff"),
                side="right", 
                overlaying="y", 
                anchor="free", 
                position=1.0, 
                color="#d400ff", 
                showgrid=False,
                rangemode="tozero",
                tickformat="d",
                showline=True,
                linecolor="#22384d",
                linewidth=1,
                ticks="outside",
                ticklen=6,
                tickwidth=1
            )
        )
        st.plotly_chart(fig, use_container_width=True)

    # --- FILA INFERIOR: PUNTOS CRÍTICOS (EN TONOS VERDES DIFERENTES) Y DATOS OPERATIVOS ---
    col_pc, col_op = st.columns([1.0, 1.0], gap="medium")

    with col_pc:
        st.markdown("""
            <div style="background: #0b1a29; border: 1px solid #1f4068; padding: 10px 15px; border-radius: 8px 8px 0 0; margin-bottom: 0px;">
                <p style="color: #ffffff; font-size: 1.05rem; font-weight: bold; margin: 0;">Puntos críticos</p>
                <p style="color: #888888; font-size: 0.78rem; margin: 2px 0 0 0;">Presión real en los puntos críticos del sector (Diccionario_puntos_criticos)</p>
            </div>
        """, unsafe_allow_html=True)
        
        fig_pc = go.Figure()
        try:
            if dict_pc_sec and series_pc_list:
                engine_tel = get_mysql_telemetria_engine()
                series_pc_in = "', '".join(series_pc_list)
                q_madre_pc = f"""
                    SELECT FECHA_HORA_LOGGER AS Fecha, DISPOSITIVO AS Serie, VARIABLE, VALOR 
                    FROM BD_MADRE 
                    WHERE DISPOSITIVO IN ('{series_pc_in}')
                      AND VARIABLE != 'Volt_bateria'
                      AND VARIABLE NOT LIKE '%CAUDAL%'
                      AND FECHA_HORA_LOGGER BETWEEN '{f_ini_h} 00:00:00' AND '{f_fin_h} 23:59:59'
                    ORDER BY FECHA_HORA_LOGGER ASC
                """
                df_madre_pc = pd.read_sql(q_madre_pc, engine_tel)
                if not df_madre_pc.empty:
                    df_madre_pc['FECHA'] = pd.to_datetime(df_madre_pc['Fecha'], errors='coerce')
                    df_madre_pc['Serie_str'] = df_madre_pc['Serie'].astype(str).str.strip()
                    df_madre_pc['VALOR'] = pd.to_numeric(df_madre_pc['VALOR'], errors='coerce') * 10.0

                    dias_es_pc = {0: 'Lun', 1: 'Mar', 2: 'Mié', 3: 'Jue', 4: 'Vie', 5: 'Sáb', 6: 'Dom'}
                    meses_es_pc = {1: 'Ene', 2: 'Feb', 3: 'Mar', 4: 'Abr', 5: 'May', 6: 'Jun', 7: 'Jul', 8: 'Ago', 9: 'Sep', 10: 'Oct', 11: 'Nov', 12: 'Dic'}

                    f_ini_dia_pc = f_ini_h.replace(hour=0, minute=0, second=0, microsecond=0)
                    f_fin_dia_pc = f_fin_h.replace(hour=23, minute=59, second=59, microsecond=0)
                    fechas_lineas_pc = pd.date_range(start=f_ini_dia_pc, end=f_fin_dia_pc, freq='D')
                    
                    num_dias_pc = len(fechas_lineas_pc)
                    paso_pc = 1 if num_dias_pc <= 15 else (2 if num_dias_pc <= 30 else 5)
                    ticks_pc = fechas_lineas_pc[::paso_pc]
                    
                    etiquetas_pc = [
                        f"{d.strftime('%H:%M')}<br>{dias_es_pc[d.dayofweek]} {d.day}-{meses_es_pc[d.month]}-{d.year}"
                        for d in ticks_pc
                    ]

                    # Tonos verdes diferentes para los puntos críticos
                    colores_verdes_distintos = ["#2ecc71", "#1abc9c", "#27ae60", "#16a085", "#58d68d", "#48c9b0", "#52be80"]
                    idx_pc_c = 0

                    for pc_key, pc_info in dict_pc_sec.items():
                        serie_raw = str(pc_info.get('Serie', pc_key)).strip()
                        domicilio_nombre = pc_info.get('Domicilio', pc_info.get('nombre', f'Serie {serie_raw}'))

                        df_temp = df_madre_pc[df_madre_pc['Serie_str'] == serie_raw]
                        if not df_temp.empty:
                            for var_name, df_v_group in df_temp.groupby('VARIABLE'):
                                df_v_group = df_v_group.sort_values('FECHA').dropna(subset=['VALOR'])
                                if not df_v_group.empty:
                                    color_trace_pc = colores_verdes_distintos[idx_pc_c % len(colores_verdes_distintos)]
                                    idx_pc_c += 1

                                    var_label_display = str(var_name)
                                    if var_label_display in ["Presion1", "Presion2"]:
                                        var_label_display = "P1" if var_label_display == "Presion1" else "P2"
                                    elif var_label_display == "Caudal1":
                                        var_label_display = "Q1"

                                    fig_pc.add_trace(go.Scatter(
                                        x=df_v_group['FECHA'], 
                                        y=df_v_group['VALOR'], 
                                        name=f"{domicilio_nombre} - {var_label_display}", 
                                        mode='lines+markers',
                                        connectgaps=False,
                                        showlegend=True,
                                        marker=dict(size=4, symbol='circle'), 
                                        line=dict(width=2, color=color_trace_pc),
                                        hovertemplate=f'<b>{domicilio_nombre} - {var_label_display}</b><br>Valor: %{{y:.2f}} mca<extra></extra>'
                                    ))

                    delta_h = pd.Timedelta(minutes=7.5)
                    for d in fechas_lineas_pc:
                        es_lunes = (d.dayofweek == 0)
                        fig_pc.add_vrect(x0=d - delta_h, x1=d + delta_h, fillcolor="gray", opacity=0.2, layer="below", line_width=0)
                        fig_pc.add_vline(x=d, line_width=1.5, line_dash="dash", line_color="#fffb00" if es_lunes else "white", opacity=0.5, layer="above")
        except Exception:
            pass

        fig_pc.add_hline(
            y=30, line_dash="dot", line_color="#ffd700", line_width=1.5,
            annotation_text="Máx. 30 mca", annotation_position="top right",
            annotation_font=dict(color="#ffd700", size=11)
        )
        fig_pc.add_hline(
            y=5, line_dash="dot", line_color="#ffd700", line_width=1.5,
            annotation_text="Mín. 5 mca", annotation_position="bottom right",
            annotation_font=dict(color="#ffd700", size=11)
        )

        fig_pc.update_layout(
            paper_bgcolor='rgba(11,26,41,1)', plot_bgcolor='rgba(11,26,41,1)', height=360, 
            margin=dict(l=40, r=40, t=10, b=10), hovermode="x unified",
            legend=dict(orientation="h", yanchor="bottom", y=1.05, x=0.5, xanchor="center", font=dict(color="white", size=12)),
            xaxis=dict(range=[f_ini_h, f_fin_h], color="#888888", showgrid=False, tickvals=ticks_pc if 'ticks_pc' in locals() else None, ticktext=etiquetas_pc if 'etiquetas_pc' in locals() else None, tickangle=0),
            yaxis=dict(tickformat=".2f", color="#2ecc71", showgrid=True, gridcolor="#16304a", title="Presión (mca)")
        )
        st.plotly_chart(fig_pc, use_container_width=True)

    with col_op:
        st.markdown("""
            <style>
                .dma-op-grid .dma-op-row {
                    padding: 0.34rem 0 !important;
                    font-size: 0.82rem !important;
                }
            </style>
            <div style="background: #0b1a29; border: 1px solid #1f4068; padding: 10px 15px; border-radius: 8px 8px 0 0; margin-bottom: 0px;">
                <p style="color: #ffffff; font-size: 1.05rem; font-weight: bold; margin: 0;">Datos operativos</p>
                <p style="color: #888888; font-size: 0.78rem; margin: 2px 0 0 0;">Ficha del sector y últimas lecturas del periodo</p>
            </div>
        """, unsafe_allow_html=True)

        def _svg_op(kind):
            s = 'width="15" height="15" viewBox="0 0 24 24" fill="none" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" style="flex-shrink:0;"'
            c_cyan = "#00d4ff"
            c_green = "#2ecc71"
            c_amber = "#ffb020"
            c_red = "#ff5c5c"
            c_purple = "#c77dff"

            icons = {
                "pin": f'<svg {s} stroke="{c_cyan}"><path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/><circle cx="12" cy="10" r="3"/></svg>',
                "users_group": f'<svg {s} stroke="{c_cyan}"><path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>',
                "user": f'<svg {s} stroke="{c_cyan}"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>',
                "home": f'<svg {s} stroke="{c_cyan}"><path d="M3 10.5L12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6h-6v6H4a1 1 0 0 1-1-1z"/></svg>',
                "building": f'<svg {s} stroke="{c_cyan}"><rect x="4" y="3" width="16" height="18" rx="2"/><path d="M9 7h2m2 0h2M9 11h2m2 0h2M9 15h2m2 0h2"/></svg>',
                "grid": f'<svg {s} stroke="{c_cyan}"><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/></svg>',
                "area": f'<svg {s} stroke="{c_cyan}"><path d="M3 20L20 3v17H3z"/><path d="M7 20V11l9-9"/></svg>',
                "ruler": f'<svg {s} stroke="{c_cyan}"><path d="M21.3 15.3a2.4 2.4 0 0 1 0 3.4l-2.6 2.6a2.4 2.4 0 0 1-3.4 0L2.7 8.7a2.41 2.41 0 0 1 0-3.4l2.6-2.6a2.41 2.41 0 0 1 3.4 0Z"/><path d="m14.5 12.5 2-2"/><path d="m11.5 9.5 2-2"/><path d="m8.5 6.5 2-2"/><path d="m17.5 15.5 2-2"/></svg>',
                "hash": f'<svg {s} stroke="{c_cyan}"><line x1="4" y1="9" x2="20" y2="9"/><line x1="4" y1="15" x2="20" y2="15"/><line x1="10" y1="3" x2="8" y2="21"/><line x1="16" y1="3" x2="14" y2="21"/></svg>',
                "well": f'<svg {s} stroke="{c_cyan}"><circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2"/></svg>',
                "bolt": f'<svg {s} stroke="{c_cyan}"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg>',
                "cylinder": f'<svg {s} stroke="{c_cyan}"><ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14a8 3 0 0 0 16 0V5"/></svg>',
                "chart": f'<svg {s} stroke="{c_cyan}"><line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="14"/></svg>',
                "receipt": f'<svg {s} stroke="{c_cyan}"><path d="M4 2v20l2-1 2 1 2-1 2 1 2-1 2 1 2-1 2 1V2l-2 1-2-1-2 1-2-1-2 1-2-1-2 1-2-1Z"/><line x1="8" y1="7" x2="16" y2="7"/><line x1="8" y1="11" x2="16" y2="11"/><line x1="8" y1="15" x2="13" y2="15"/></svg>',
                "scale": f'<svg {s} stroke="{c_cyan}"><path d="m16 16 3-8 3 8c-.87.65-1.92 1-3 1s-2.13-.35-3-1Z"/><path d="m2 16 3-8 3 8c-.87.65-1.92 1-3 1s-2.13-.35-3-1Z"/><path d="M7 21h10"/><path d="M12 3v18"/><path d="M3 7h2c2 0 5-1 7-2 2 1 5 2 7 2h2"/></svg>',
                "drop": f'<svg {s} stroke="{c_cyan}"><path d="M12 2.69l5.66 5.66a8 8 0 1 1-11.31 0z"/></svg>',
                "alert_off": f'<svg {s} stroke="{c_red}"><circle cx="12" cy="12" r="9"/><line x1="4.93" y1="4.93" x2="19.07" y2="19.07"/></svg>',
                "wrench": f'<svg {s} stroke="{c_amber}"><path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/></svg>',
                "currency": f'<svg {s} stroke="{c_green}"><circle cx="12" cy="12" r="9"/><path d="M14.5 9a2.5 2.5 0 0 0-5 0c0 2.5 5 1.5 5 4a2.5 2.5 0 0 1-5 0"/><line x1="12" y1="5.5" x2="12" y2="18.5"/></svg>',
                "trend_down": f'<svg {s} stroke="{c_amber}"><polyline points="22 17 13.5 8.5 8.5 13.5 2 7"/><polyline points="16 17 22 17 22 11"/></svg>',
                "warning": f'<svg {s} stroke="{c_amber}"><path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>',
                "file_check": f'<svg {s} stroke="{c_cyan}"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><polyline points="9 15 11 17 15 13"/></svg>',
                "gauge": f'<svg {s} stroke="{c_cyan}"><path d="m12 14 4-4"/><path d="M3.34 19a10 10 0 1 1 17.32 0"/></svg>',
                "tank": f'<svg {s} stroke="{c_purple}"><rect x="4" y="4" width="16" height="16" rx="3"/><path d="M4 13h16"/><circle cx="12" cy="8.5" r="1"/></svg>',
            }
            return icons.get(kind, icons["drop"])

        def _get_val_op(d, *keys):
            if not isinstance(d, dict):
                return None
            norm_map = {}
            for k, v in d.items():
                nk = str(k).strip().lower().replace("-", "_").replace(" ", "_")
                norm_map[nk] = v
            for k in keys:
                nk = str(k).strip().lower().replace("-", "_").replace(" ", "_")
                if nk in norm_map:
                    val = norm_map[nk]
                    if val is not None and not (isinstance(val, float) and pd.isna(val)):
                        return val
            return None

        def _fmt_op(val, suffix="", decimals=2, integer_only=False):
            if val is None or (isinstance(val, float) and pd.isna(val)):
                return "N/D"
            txt = str(val).strip()
            if not txt or txt.lower() in ("none", "nan", "nat", "n/d"):
                return "N/D"
            try:
                num = float(txt.replace("%", "").replace(",", "").strip())
                if pd.isna(num):
                    return f"{txt}{suffix}"
                if integer_only:
                    num_str = f"{num:,.0f}"
                else:
                    num_str = f"{num:,.{decimals}f}"
                return f"{num_str}{suffix}"
            except (ValueError, TypeError):
                return f"{txt}{suffix}"

        distrito_val = _get_val_op(datos_s, "Distrito", "DISTRITO") or "Oriente"
        cant_pozos_val = _fmt_op(_get_val_op(datos_s, "Cantidad_Pozos", "CANTIDAD_POZOS"), integer_only=True)
        pozos_sec_raw = _get_val_op(datos_s, "Pozos_Sector", "POZOS_SECTOR")
        pozos_sec_val = str(pozos_sec_raw).strip() if pozos_sec_raw and str(pozos_sec_raw).strip().lower() not in ("none", "nan", "") else "N/D"
        area_val = _fmt_op(_get_val_op(datos_s, "AREA", "Superficie", "AREA_KM"), suffix=" km²", decimals=2)
        long_red_raw = _get_val_op(datos_s, "LONG_RED", "Long_Red")
        long_red_val = _fmt_op(long_red_raw if long_red_raw is not None else 42.6, suffix=" km", decimals=2)

        usuarios_val = _fmt_op(_get_val_op(datos_s, "USUARIOS", "Usuarios"), integer_only=True)
        usu_dom_raw = _get_val_op(datos_s, "USU_DOM", "U_Domesticos")
        usu_dom_val = _fmt_op(usu_dom_raw, integer_only=True)
        pob_2025_raw = _get_val_op(datos_s, "POB_2025", "Poblacion", "POB_TOT_23")
        pob_2025_val = _fmt_op(pob_2025_raw, integer_only=True)

        q_prod_val = _fmt_op(_get_val_op(datos_s, "Q_PROD"), suffix=" L/s", decimals=2)
        vol_prod_mes_val = _fmt_op(_get_val_op(datos_s, "VOL_PROD-MES", "VOL_PROD_MES", "Vol_Prod"), suffix=" m³", decimals=2)
        cons_prom_raw = _get_val_op(datos_s, "CONS_PROM", "Cons_m3", "Demanda")
        cons_prom_val = _fmt_op(cons_prom_raw if cons_prom_raw is not None else demanda_estimada_val, suffix=" m³", decimals=2)
        vol_fact_val = _fmt_op(_get_val_op(datos_s, "VOL_FACT", "Vol_Fact"), suffix=" m³", decimals=2)
        bal_vol_val = _fmt_op(_get_val_op(datos_s, "BAL_VOL", "Balance_Estimado"), suffix=" m³", decimals=2)

        dom_a_val = _fmt_op(_get_val_op(datos_s, "DOM_A"), integer_only=True)
        dom_b_val = _fmt_op(_get_val_op(datos_s, "DOM_B"), integer_only=True)
        dom_c_val = _fmt_op(_get_val_op(datos_s, "DOM_C"), integer_only=True)
        comercial_raw = _get_val_op(datos_s, "COMERCIAL", "U_NoDom")
        comercial_val = _fmt_op(comercial_raw, integer_only=True)

        faltas_agua_val = _fmt_op(_get_val_op(datos_s, "FALTAS_AGUA"), integer_only=True)
        fugas_val = _fmt_op(_get_val_op(datos_s, "FUGAS"), integer_only=True)
        imp_fact_us_val = _fmt_op(_get_val_op(datos_s, "IMP-FACT_US", "IMP_FACT_US"), decimals=2)
        perd_hab_dia_val = _fmt_op(_get_val_op(datos_s, "PERD_HAB_DIA"), suffix=" L/hab/d", decimals=2)
        niv_morosidad_val = _fmt_op(_get_val_op(datos_s, "NIV_MOROSIDAD"), suffix="%", decimals=2)
        fa_usuario_val = _fmt_op(_get_val_op(datos_s, "FA_USUARIO"), decimals=2)

        filas_col1 = [
            ("pin", "Distrito", f"Distrito {distrito_val}"),
            ("users_group", "Pob. 2025", pob_2025_val),
            ("user", "Usuarios", usuarios_val),
            ("home", "Usu. dom.", usu_dom_val),
            ("building", "Comercial", comercial_val),
            ("grid", "Dom. A / B / C", f"{dom_a_val}/{dom_b_val}/{dom_c_val}"),
            ("area", "Área", area_val),
            
        ]

        filas_col2 = [
            ("ruler", "Long. red", long_red_val),
            ("well", "Pozos sector", pozos_sec_val),
            ("bolt", "Q prod.", q_prod_val),
            ("cylinder", "Vol. prod. mes", vol_prod_mes_val),
            ("chart", "Cons. prom.", cons_prom_val),
            ("receipt", "Vol. fact.", vol_fact_val),
            ("scale", "Bal. vol.", bal_vol_val),
           
        ]

        filas_col3 = [
            ("alert_off", "Faltas agua", faltas_agua_val),
            ("wrench", "Fugas", fugas_val),
            ("currency", "Imp. fact./us.", imp_fact_us_val),
            ("trend_down", "Pérd. hab./día", perd_hab_dia_val),
            ("warning", "Morosidad", niv_morosidad_val),
            ("file_check", "FA usuario", fa_usuario_val),
            ("tank", "TQ-055", f"{texto_nivel_tq} · {fec_nivel_tq_str}"),
        ]

        html_col1 = "".join(
            f'<div class="dma-op-row"><span class="dma-op-label">{_svg_op(ico)}{lbl}</span><span class="dma-op-value">{val}</span></div>'
            for ico, lbl, val in filas_col1
        )
        html_col2 = "".join(
            f'<div class="dma-op-row"><span class="dma-op-label">{_svg_op(ico)}{lbl}</span><span class="dma-op-value">{val}</span></div>'
            for ico, lbl, val in filas_col2
        )
        html_col3 = "".join(
            f'<div class="dma-op-row"><span class="dma-op-label">{_svg_op(ico)}{lbl}</span><span class="dma-op-value">{val}</span></div>'
            for ico, lbl, val in filas_col3
        )

        st.markdown(f"""
            <div class="dma-op-grid" style="
                background: #0b1a29;
                border: 1px solid #1f4068;
                border-top: none;
                border-radius: 0 0 8px 8px;
                padding: 8px 16px;
                height: 360px;
                max-height: 360px;
                overflow-y: auto;
                display: grid;
                grid-template-columns: repeat(3, minmax(0, 1fr));
                gap: 0 22px;
                align-content: space-between;
            ">
                <div>{html_col1}</div>
                <div>{html_col2}</div>
                <div>{html_col3}</div>
            </div>
        """, unsafe_allow_html=True)

    st.stop()
    
# 8. SIDEBAR -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

with st.sidebar:
    st.markdown('<div class="sidebar-logo"><img src="https://raw.githubusercontent.com/Miaa-Aguascalientes/Logos/38504978c8f77a4dac38ad476f74dbdee6af2cad/LogoMIAA.svg"></div>', unsafe_allow_html=True)

    if 'centro_mapa' not in st.session_state:
        st.session_state.centro_mapa = [21.8820, -102.2800]
        st.session_state.zoom_inicial = 12.5
    
    with st.expander("🔌 Conexiones BD", expanded=False):
        status_mysql_scada = "OK" if get_mysql_scada_engine() else "ERROR"
        status_mysql_tele = "OK" if get_mysql_telemetria_engine() else "ERROR"
        status_postgres = "OK" if get_postgres_conn() else "ERROR"

        def render_status_line(label, status):
            cls = "status-ok" if status == "OK" else "status-err"
            html = f"""
            <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 5px;">
                <span style="font-weight: bold; font-size: 13px;">{label}</span>
                <span class="status-tag {cls}">{status}</span>
            </div>
            """
            st.markdown(html, unsafe_allow_html=True)

        render_status_line("BD-Scada:", status_mysql_scada)
        render_status_line("BD-Diccionarios:", status_mysql_tele)
        render_status_line("BD-PostgreSQL:", status_postgres)
    
    lista_pozos_nombres = sorted(list(mapa_pozos_dict.keys()))
    pozo_buscado = st.selectbox(
        "🔍 Localizar Pozo",
        options=[""] + lista_pozos_nombres,
        format_func=lambda x: "Seleccionar" if x == "" else f"📍 {x}"
    )

    lista_tanques_nombres = sorted(list(mapa_tanques_dict.keys()))
    tanque_buscado = st.selectbox(
        "🛢️ Localizar Tanque",
        options=[""] + lista_tanques_nombres,
        format_func=lambda x: "Seleccionar" if x == "" else f"📦 {x} - {mapa_tanques_dict[x]['nombre']}"
    )

    lista_rebombeos_nombres = sorted(list(mapa_rebombeos_dict.keys()))
    rebombeo_buscado = st.selectbox(
        "🧊 Localizar Rebombeo",
        options=[""] + lista_rebombeos_nombres,
        format_func=lambda x: "Seleccionar" if x == "" else f"🔄 {x}"
    )

    lista_sectores = sorted([s['sector'] for s in sectores])
    sector_buscado = st.selectbox(
        "🏘️ Localizar Sector",
        options=[""] + lista_sectores,
        format_func=lambda x: "Seleccionar" if x == "" else f" {x}",
        key="busqueda_sectores"
    )

    if 'gdf_colonias_lista' not in st.session_state:
        st.session_state.gdf_colonias_lista = get_todas_las_colonias()
    
    df_col = st.session_state.gdf_colonias_lista
    if df_col is not None and not df_col.empty and 'Col_atl' in df_col.columns:
        lista_colonias = sorted(df_col['Col_atl'].unique().tolist())
    else:
        lista_colonias = []

    colonia_buscada = st.sidebar.selectbox(
        "🏙️ Localizar Colonia",
        options=[""] + lista_colonias,
        format_func=lambda x: "Seleccionar" if x == "" else f" {x}",
        key="busqueda_colonias"
    )

    datos_sector_resaltado = None
    if pozo_buscado:
        st.session_state.centro_mapa = mapa_pozos_dict[pozo_buscado]['coord']
        st.session_state.zoom_inicial = 18
    elif tanque_buscado:
        st.session_state.centro_mapa = mapa_tanques_dict[tanque_buscado]['coord']
        st.session_state.zoom_inicial = 18
    elif rebombeo_buscado:
        st.session_state.centro_mapa = mapa_rebombeos_dict[rebombeo_buscado]['coord']
        st.session_state.zoom_inicial = 18
    elif sector_buscado:
        datos_s = next((s for s in sectores if s['sector'] == sector_buscado), None)
        if datos_s:
            datos_sector_resaltado = datos_s
            try:
                geom = json.loads(datos_s['geo'])
                coords_raw = geom['coordinates'][0][0][0] if geom['type'] == 'MultiPolygon' else geom['coordinates'][0][0]
                st.session_state.centro_mapa = [coords_raw[1], coords_raw[0]]
                st.session_state.zoom_inicial = 14.5
            except: pass
    elif colonia_buscada and colonia_buscada != "":
        df = st.session_state.gdf_colonias_lista
        if df is not None:
            col_sel = df[df['Col_atl'] == colonia_buscada]
            if not col_sel.empty:
                st.session_state.colonia_resaltada = col_sel.iloc[0]
                centro = st.session_state.colonia_resaltada.geometry.centroid
                st.session_state.centro_mapa = [centro.y, centro.x]
                st.session_state.zoom_inicial = 15.5
    else:
        st.session_state.centro_mapa = [21.8820, -102.2800]
        st.session_state.zoom_inicial = 12.5
        
    if st.button("♻️ Actualizar Datos", use_container_width=True):
        st.cache_data.clear()
        st.cache_resource.clear()
        st.rerun()
        
    with st.expander("🗺️ Control de Capas", expanded=False):
        ver_pozos = st.checkbox("💧 Pozos", value=True)
        ver_colonias = st.checkbox("🏙️ Colonias", value=False)
        ver_sectores = st.checkbox("🏘️ Sectores", value=True)
        ver_tanques = st.checkbox("🛢️ Tanques", value=False)
        ver_rebombeos = st.checkbox("🧊 Rebombeos", value=False)
        ver_macromedidores = st.checkbox("🌀 Macromedidores", value=False)
    
    with st.expander(f"🟢 Bombas ON ({len(pozos_on)})", expanded=False):
        for p in sorted(pozos_on): st.write(f"🟢 {p}")
    with st.expander(f"🔴 Bombas OFF ({len(pozos_off)})", expanded=False):
        for p in sorted(pozos_off): st.write(f"🔴 {p}")
    if pozos_falla_com:
        with st.expander(f"⚠️ Falla de Com. ({len(pozos_falla_com)})", expanded=False):
            for p in sorted(pozos_falla_com): st.write(f"🟠 {p}")
    if pozos_sin_telemetria:
        with st.expander(f"⚪ Sin Telemetría ({len(pozos_sin_telemetria)})", expanded=False):
            for p in sorted(pozos_sin_telemetria): st.write(f"⚪ {p}")

    datos_macros = cargar_medidores_desde_db()
    if datos_macros:
        lista_filtrada = []
        for id_medidor, info in datos_macros.items():
            id_str = str(id_medidor).strip()
            nombre = str(info.get('nombre', '')).strip()
            if id_str != '1000' and nombre != 'Sin instalar':
                lista_filtrada.append((id_str, nombre))
        lista_filtrada.sort()
        
        with st.expander(f"🟣 Macromedidores ({len(lista_filtrada)})", expanded=False):
            for id_medidor, nombre in lista_filtrada:
                st.write(f"🟣 {id_medidor}")
    else:
        st.warning("No hay macromedidores disponibles.")

dic_incidencias_activas = obtener_pozos_con_incidencias_hoy() if 'obtener_pozos_con_incidencias_hoy' in globals() else {}             



# ==============================================================================
# 9. ORGANIZACIÓN EN PESTAÑAS (MAPA PRINCIPAL VS INCIDENCIAS VS MIAA TANQUES)
# ==============================================================================

# 1. Obtenemos la pestaña activa de la URL (por defecto "mapa")
query_params = st.query_params
tab_activa = query_params.get("nav", "mapa")

# 2. Inyectamos los estilos CSS para las pestañas inclinadas con efectos de brillo
st.markdown("""
<style>
    .miaa-skew-bar {
        display: flex;
        gap: 10px;
        width: 100%;
        margin-bottom: 25px;
        padding: 5px 0;
    }

    .skew-tab {
        flex: 1;
        display: flex;
        align-items: center;
        justify-content: center;
        text-decoration: none !important;
        /* Inclinación tipo paralelogramo */
        transform: skewX(-14deg);
        background: linear-gradient(135deg, rgba(8, 25, 50, 0.85) 0%, rgba(4, 12, 25, 0.95) 100%);
        border: 1px solid rgba(0, 140, 255, 0.25);
        border-radius: 6px;
        padding: 12px 10px;
        box-shadow: inset 0 1px 4px rgba(255, 255, 255, 0.08), 0 4px 15px rgba(0, 0, 0, 0.5);
        transition: all 0.3s ease-in-out;
    }

    /* Enderezamos el contenido interno para que el texto y los iconos no salgan chuecos */
    .skew-content {
        transform: skewX(14deg);
        display: flex;
        align-items: center;
        gap: 10px;
        text-align: left;
    }

    .skew-tab span {
        color: #8da4c4;
        font-family: 'Segoe UI', Tahoma, sans-serif;
        font-size: 13px;
        font-weight: 600;
        line-height: 1.2;
        transition: color 0.3s ease;
    }

    .skew-tab img {
        width: 26px;
        height: 26px;
        object-fit: contain;
        filter: brightness(0.8);
        transition: filter 0.3s ease, transform 0.3s ease;
    }

    /* Efecto Hover con vida */
    .skew-tab:hover {
        border-color: rgba(0, 212, 255, 0.6);
        background: linear-gradient(135deg, rgba(12, 38, 75, 0.9) 0%, rgba(6, 20, 40, 0.95) 100%);
    }

    .skew-tab:hover span {
        color: #ffffff;
    }

    .skew-tab:hover img {
        filter: brightness(1.1);
        transform: scale(1.08);
    }

    /* ESTADO ACTIVO: Pestaña brillante con degradado cian intenso y resplandor (idéntico a la imagen) */
    .skew-tab.active {
        background: linear-gradient(135deg, #0055ff 0%, #00d4ff 100%) !important;
        border: 1px solid #00ffff !important;
        box-shadow: 0 0 22px rgba(0, 212, 255, 0.65), inset 0 1px 4px rgba(255, 255, 255, 0.5) !important;
        transform: skewX(-14deg) scale(1.02);
        z-index: 2;
    }

    .skew-tab.active span {
        color: #ffffff !important;
        text-shadow: 0 1px 3px rgba(0, 0, 0, 0.4);
    }

    .skew-tab.active img {
        filter: brightness(1.2) drop-shadow(0 0 6px rgba(255, 255, 255, 0.8));
        transform: scale(1.1);
    }
</style>
""", unsafe_allow_html=True)

# URL base para conservar tus parámetros de sesión y roles
base_url = f"?access=granted&role={st.session_state.get('rol', 'usuario')}"

# 3. Renderizamos la barra interactiva con columnas de Streamlit
col_n1, col_n2, col_n3, col_n4 = st.columns(4)

with col_n1:
    cls = "active" if tab_activa == "mapa" else ""
    st.markdown(f"""
        <div class="miaa-skew-bar" style="margin:0;">
            <a href="{base_url}&nav=mapa" target="_self" class="skew-tab {cls}">
                <div class="skew-content">
                    <img src="https://cdn-icons-png.flaticon.com/512/854/854878.png">
                    <span>Mapa Principal</span>
                </div>
            </a>
        </div>
    """, unsafe_allow_html=True)

with col_n2:
    cls = "active" if tab_activa == "incidencias" else ""
    st.markdown(f"""
        <div class="miaa-skew-bar" style="margin:0;">
            <a href="{base_url}&nav=incidencias" target="_self" class="skew-tab {cls}">
                <div class="skew-content">
                    <img src="https://cdn-icons-png.flaticon.com/512/564/564619.png">
                    <span>Incidencias Activas<br>y del día</span>
                </div>
            </a>
        </div>
    """, unsafe_allow_html=True)

with col_n3:
    cls = "active" if tab_activa == "tanques" else ""
    st.markdown(f"""
        <div class="miaa-skew-bar" style="margin:0;">
            <a href="{base_url}&nav=tanques" target="_self" class="skew-tab {cls}">
                <div class="skew-content">
                    <img src="https://cdn-icons-png.flaticon.com/512/3105/3105807.png">
                    <span>Miaa Tanques</span>
                </div>
            </a>
        </div>
    """, unsafe_allow_html=True)

with col_n4:
    cls = "active" if tab_activa == "sectores" else ""
    st.markdown(f"""
        <div class="miaa-skew-bar" style="margin:0;">
            <a href="{base_url}&nav=sectores" target="_self" class="skew-tab {cls}">
                <div class="skew-content">
                    <img src="https://cdn-icons-png.flaticon.com/512/3105/3105785.png">
                    <span>Sectores Hidráulicos</span>
                </div>
            </a>
        </div>
    """, unsafe_allow_html=True)

st.markdown("<div style='margin-top: 15px;'></div>", unsafe_allow_html=True)

# =====================================================================================================================================================================================================================================
# PESTAÑA 1 MAPA DE POZOS, TANQUES Y REBOMBEOS
# =====================================================================================================================================================================================================================================
if tab_activa == "mapa":
    st.markdown('<div class="titulo-superior">SISTEMA - AGUASCALIENTES</div>', unsafe_allow_html=True)

    c_total = total_q if 'total_q' in locals() else 0.0
    p_prom = (total_p / max(len(pozos_on), 1)) if 'total_p' in locals() else 0.0

    # 3 Columnas: Mapa más ancho (0.80), separador pequeño (0.02) y panel lateral estrecho (0.18)
    col_mapa, col_capas, col_panel_derecho = st.columns([0.85, 0.01, 0.10])

    with col_panel_derecho:
        st.markdown('<div style="margin-top: 0px;"></div>', unsafe_allow_html=True)
        st.markdown('<h4 style="color: #00d4ff; font-size: 11px; text-align: center; margin-bottom: 16px; letter-spacing: 1px;">// ESTADO GENERAL</h4>', unsafe_allow_html=True)
        
        # Estilos de animación incorporados para que el sistema se vea "vivo"
        st.markdown('''
            <style>
                @keyframes pulse-glow {
                    0% { transform: scale(1); filter: drop-shadow(0 0 2px rgba(46,204,113,0.4)); }
                    50% { transform: scale(1.12); filter: drop-shadow(0 0 8px rgba(46,204,113,0.9)); }
                    100% { transform: scale(1); filter: drop-shadow(0 0 2px rgba(46,204,113,0.4)); }
                }
                @keyframes radar-spin {
                    from { transform: rotate(0deg); }
                    to { transform: rotate(360deg); }
                }
                @keyframes warning-blink {
                    0%, 100% { opacity: 1; }
                    50% { opacity: 0.3; }
                }
                @keyframes water-flow {
                    0% { stroke-dashoffset: 24; }
                    100% { stroke-dashoffset: 0; }
                }
                .icon-encendido { animation: pulse-glow 2s infinite ease-in-out; transform-origin: center; }
                .icon-presion { animation: radar-spin 8s infinite linear; transform-origin: center; }
                .icon-alerta { animation: warning-blink 1.2s infinite ease-in-out; }
                .icon-flujo { stroke-dasharray: 6; animation: water-flow 1.5s infinite linear; }
            </style>
        ''', unsafe_allow_html=True)

        # Margen inferior de 40px exactos entre cada indicador
        estilo_tarjeta = "background: linear-gradient(180deg, rgba(11, 26, 41, 0.95) 0%, rgba(0, 0, 0, 1) 100%); border: 1px solid #1f4068; border-radius: 6px; display: flex; align-items: center; margin-bottom: 40px; padding: 6px 8px; box-shadow: 0px 4px 10px rgba(0, 0, 0, 0.5);"

        st.markdown(f'''
            <div style="{estilo_tarjeta}">
                <div style="flex: 0 0 32px; display: flex; justify-content: center; align-items: center; border-right: 1px solid rgba(255,255,255,0.15); padding-right: 6px; margin-right: 6px; color: #52a3f5;">
                    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path class="icon-flujo" d="M12 2v4m0 12v4M4.93 4.93l2.83 2.83m8.48 8.48l2.83 2.83M2 12h4m12 0h4m-17.07 7.07l2.83-2.83m8.48-8.48l2.83-2.83"></path><circle cx="12" cy="12" r="3" fill="currentColor"></circle></svg>
                </div>
                <div style="flex-grow: 1; text-align: center;">
                    <p style="color:#a0aec0; font-size:0.55rem; font-weight:bold; margin:0 0 2px 0; text-transform:uppercase;">CAUDAL TOTAL</p>
                    <p style="color:#00ffcc; font-size:1.0rem; font-weight:bold; margin:0; font-family:'Courier New', monospace;">{c_total:.1f} L/s</p>
                </div>
            </div>

            <div style="{estilo_tarjeta}">
                <div style="flex: 0 0 32px; display: flex; justify-content: center; align-items: center; border-right: 1px solid rgba(255,255,255,0.15); padding-right: 6px; margin-right: 6px; color: #52a3f5;">
                    <svg class="icon-presion" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"></circle><path d="M12 6v6l4 2"></path></svg>
                </div>
                <div style="flex-grow: 1; text-align: center;">
                    <p style="color:#a0aec0; font-size:0.55rem; font-weight:bold; margin:0 0 2px 0; text-transform:uppercase;">PRESIÓN PROMEDIO</p>
                    <p style="color:#ffff00; font-size:1.0rem; font-weight:bold; margin:0; font-family:'Courier New', monospace;">{p_prom:.2f} kg</p>
                </div>
            </div>

            <div style="{estilo_tarjeta}">
                <div style="flex: 0 0 32px; display: flex; justify-content: center; align-items: center; border-right: 1px solid rgba(255,255,255,0.15); padding-right: 6px; margin-right: 6px; color: #2ecc71;">
                    <svg class="icon-encendido" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="4" fill="currentColor"></circle><path d="M12 2v2m0 16v2M4.93 4.93l1.41 1.41m11.32 11.32l1.41 1.41M2 12h2m16 0h2m-15.07 7.07l1.41-1.41m11.32-11.32l1.41-1.41"></path></svg>
                </div>
                <div style="flex-grow: 1; text-align: center;">
                    <p style="color:#a0aec0; font-size:0.55rem; font-weight:bold; margin:0 0 2px 0; text-transform:uppercase;">SITIOS ENCENDIDOS</p>
                    <p style="color:#00ff00; font-size:1.0rem; font-weight:bold; margin:0; font-family:'Courier New', monospace;">{len(pozos_on)}</p>
                </div>
            </div>

            <div style="{estilo_tarjeta}">
                <div style="flex: 0 0 32px; display: flex; justify-content: center; align-items: center; border-right: 1px solid rgba(255,255,255,0.15); padding-right: 6px; margin-right: 6px; color: #e74c3c;">
                    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"></circle><text x="12" y="16" font-size="11" text-anchor="middle" fill="currentColor" stroke="none" font-weight="bold">A</text></svg>
                </div>
                <div style="flex-grow: 1; text-align: center;">
                    <p style="color:#a0aec0; font-size:0.55rem; font-weight:bold; margin:0 0 2px 0; text-transform:uppercase;">SITIOS APAGADOS</p>
                    <p style="color:#ff4d4d; font-size:1.0rem; font-weight:bold; margin:0; font-family:'Courier New', monospace;">{len(pozos_off)}</p>
                </div>
            </div>

            <div style="{estilo_tarjeta}">
                <div style="flex: 0 0 32px; display: flex; justify-content: center; align-items: center; border-right: 1px solid rgba(255,255,255,0.15); padding-right: 6px; margin-right: 6px; color: #f39c12;">
                    <svg class="icon-alerta" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"></path><line x1="12" y1="9" x2="12" y2="13"></line><line x1="12" y1="17" x2="12.01" y2="17"></line></svg>
                </div>
                <div style="flex-grow: 1; text-align: center;">
                    <p style="color:#a0aec0; font-size:0.55rem; font-weight:bold; margin:0 0 2px 0; text-transform:uppercase;">FALLAS COMUNICACIÓN</p>
                    <p style="color:#ffaa00; font-size:1.0rem; font-weight:bold; margin:0; font-family:'Courier New', monospace;">{len(pozos_falla_com)}</p>
                </div>
            </div>

            <div style="{estilo_tarjeta}">
                <div style="flex: 0 0 32px; display: flex; justify-content: center; align-items: center; border-right: 1px solid rgba(255,255,255,0.15); padding-right: 6px; margin-right: 6px; color: #95a5a6;">
                    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M18.36 6.64a9 9 0 1 1-12.73 0"></path><line x1="12" y1="2" x2="12" y2="12"></line><line x1="2" y1="2" x2="22" y2="22"></line></svg>
                </div>
                <div style="flex-grow: 1; text-align: center;">
                    <p style="color:#a0aec0; font-size:0.55rem; font-weight:bold; margin:0 0 2px 0; text-transform:uppercase;">SIN TELEMETRÍA</p>
                    <p style="color:#ffffff; font-size:1.0rem; font-weight:bold; margin:0; font-family:'Courier New', monospace;">{len(pozos_sin_telemetria)}</p>
                </div>
            </div>
        ''', unsafe_allow_html=True)

    with col_mapa:
        st.markdown('<div class="mapa-area">', unsafe_allow_html=True)
        
        m = folium.Map(
            location=st.session_state.centro_mapa, 
            zoom_start=st.session_state.zoom_inicial,
            attribution_control=False,
        )

        folium.TileLayer(
            tiles='https://mt1.google.com/vt/lyrs=y&x={x}&y={y}&z={z}',
            attr='Google',
            name='Vista Satélite',
            overlay=False,
            control=True
        ).add_to(m)

        folium.TileLayer(
            tiles='https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
            attr='Esri',
            name='Satélite (Esri)',
            overlay=False,
            control=True
        ).add_to(m)

        api_key = "cb1_26ji_1_864817f3cb73c0bdbe0daccd"
        folium.TileLayer(
            tiles=f"https://{{s}}.basemaps.cartocdn.com/rastertiles/dark_all/{{z}}/{{x}}/{{y}}.png?key={api_key}",
            name="Vista Nocturna",
            attr='&copy; OpenStreetMap contributors &copy; CARTO',
            subdomains="abcd",
            max_zoom=20,
            overlay=False,
            control=True
        ).add_to(m)

        Fullscreen().add_to(m)

# 9.2. Añadir el resaltado del sector si existe
        if datos_sector_resaltado:
            folium.GeoJson(
                json.loads(datos_sector_resaltado['geo']),
                style_function=lambda x: {'fillColor': '#00d4ff', 'color': '#ffffff', 'weight': 3, 'fillOpacity': 0.4}
            ).add_to(m)

         
# 9.5. RENDERIZADO DE POLÍGONOS DE SECTORES (Diccionario_sectores) ----------------------------------------------------------------------------------------------------------------------------------------------
        if ver_sectores:
            gdf_sectores = get_todos_los_sectores_geo()
            if gdf_sectores is not None and not gdf_sectores.empty:
                lista_incidencias_sec_tooltip = []
                lista_afectacion_sec_tooltip = []
                lista_colonias_sec_tooltip = []
                
                for idx, row in gdf_sectores.iterrows():
                    suma_afec_sec = 0.0
                    descripciones_fallas_sec = []
                    col_atl_raw = str(row.get('Col_atl', ''))
                    if pd.isna(row.get('Col_atl')) or not col_atl_raw.strip():
                        colonias_html = "Sin colonias registradas"
                    else:
                        lista_c = [c.strip() for c in col_atl_raw.split(',') if c.strip()]
                        colonias_html = "<br>".join([f"• {c}" for c in lista_c])
                    lista_colonias_sec_tooltip.append(colonias_html)
                    
                    for i in range(1, 11):
                        pozo_sec = row.get(f'Pozo_{i}')
                        afectacion_sec = row.get(f'Afectacion_{i}')
                        if pd.notna(pozo_sec):
                            id_p_limpio = str(pozo_sec).strip().upper()
                            id_p_con_guion = re.sub(r'^([A-Z]+)(\d+)([A-Z]*)$', r'\1-\2\3', id_p_limpio)
                            id_p_sin_guion = id_p_limpio.replace('-', '')
                            
                            if (id_p_limpio in dic_incidencias_activas or 
                                id_p_con_guion in dic_incidencias_activas or 
                                id_p_sin_guion in dic_incidencias_activas):
                                
                                falla = (
                                    dic_incidencias_activas.get(id_p_limpio) or 
                                    dic_incidencias_activas.get(id_p_con_guion) or 
                                    dic_incidencias_activas.get(id_p_sin_guion, 'Activa')
                                )
                                falla_txt = falla.get('diagnostico', falla.get('motivo', 'Activa')) if isinstance(falla, dict) else str(falla)
                                descripciones_fallas_sec.append(f"{pozo_sec}: {falla_txt}")
                                
                                if pd.notna(afectacion_sec):
                                    try:
                                        val_str = str(afectacion_sec).replace('%', '').strip()
                                        suma_afec_sec += float(val_str)
                                    except: pass
                    
                    if descripciones_fallas_sec:
                        lista_incidencias_sec_tooltip.append(" | ".join(descripciones_fallas_sec))
                        lista_afectacion_sec_tooltip.append(f"{int(suma_afec_sec)}%" if suma_afec_sec > 0 else "N/D")
                    else:
                        lista_incidencias_sec_tooltip.append("Ninguna")
                        lista_afectacion_sec_tooltip.append("0%")

                gdf_sectores['Info_Incidencia'] = lista_incidencias_sec_tooltip
                gdf_sectores['Info_Porcentaje'] = lista_afectacion_sec_tooltip
                gdf_sectores['Info_Colonias'] = lista_colonias_sec_tooltip

                fg_sectores = folium.FeatureGroup(name="Sectores Hidráulicos")
                
                def estilo_final_sector(feature):
                    props = feature.get('properties', {})
                    color_dinamico, afectacion_val = calcular_color_sector(props, dic_incidencias_activas)
                    if afectacion_val > 0:
                        border_color_final = color_dinamico
                        weight_final = 2.5
                        opacity_final = 0.25
                    else:
                        border_color_final = '#2980B9'
                        weight_final = 1.5
                        opacity_final = 0.15
                    return {'fillColor': color_dinamico, 'color': border_color_final, 'weight': weight_final, 'fillOpacity': opacity_final}

                def estilo_hover_sector(feature):
                    return {'fillOpacity': 0.8, 'weight': 3, 'color': '#FFFFFF'}

                for _, row in gdf_sectores.iterrows():
                    feature_dict = {
                        'type': 'Feature',
                        'geometry': row['geometry'].__geo_interface__,
                        'properties': row.drop('geometry').to_dict()
                    }
                    props = feature_dict['properties']
                    color_dinamico, _ = calcular_color_sector(props, dic_incidencias_activas)
                    nombre_sec = str(props.get('Sector', 'N/A'))
                    sector_encoded = urllib.parse.quote(nombre_sec)
                    url_acceso = f"/?sector={sector_encoded}&access=granted&role={st.session_state.get('rol', 'usuario')}"
                    
                    html_popup_sector = f"""
                    <div style="background: #050505; color: white; padding: 12px; border-radius: 10px; width: 320px; max-height: 300px; overflow-y: auto; border: 2px solid {color_dinamico}; font-family: sans-serif;">
                        <b style="color: #00d4ff; font-size: 15px;">SECTOR: {nombre_sec}</b>
                        <hr style="border: 0.5px solid #333; margin: 6px 0;">
                        <div style="font-size: 11px; line-height: 1.4; margin-bottom: 10px;">
                            <b>Pozos:</b> {props.get('Pozos', 'N/A')}<br>
                            <b>Incidencia:</b> <span style="color: #ff4d4d;">{props.get('Info_Incidencia', 'Ninguna')}</span><br>
                            <b>Afectación:</b> <span style="color: #ffff00;">{props.get('Info_Porcentaje', '0%')}</span><br>
                            <b style="display: block; margin-top: 6px; color: #00ffcc;">Colonias afectadas:</b>
                            <div style="margin-top: 3px; padding-left: 5px; color: #d1d5db; font-size: 10px; max-height: 100px; overflow-y: auto;">
                                {props.get('Info_Colonias', 'Sin registro')}
                            </div>
                        </div>
                        <a href="{url_acceso}" target="_blank" style="display: block; text-align: center; background-color: #00d4ff; color: #0b1a29; text-decoration: none; font-weight: bold; font-size: 12px; padding: 8px; border-radius: 5px; transition: 0.3s;">🚀 ABRIR SECTOR</a>
                    </div>
                    """
                    folium.GeoJson(
                        feature_dict,
                        style_function=estilo_final_sector,
                        highlight_function=estilo_hover_sector,
                        popup=folium.Popup(html_popup_sector, max_width=350),
                        tooltip=f"Sector: {nombre_sec} (Clic para ver detalle)"
                    ).add_to(fg_sectores)
                fg_sectores.add_to(m)

# 9.6. RENDERIZADO DE POLÍGONOS DE COLONIAS --------------------------------------------------------------------------------------------------------------------------------------------------------------------------

        if ver_colonias:
            gdf_colonias = get_todas_las_colonias()
            if gdf_colonias is not None and not gdf_colonias.empty:
                lista_incidencias_tooltip = []
                lista_afectacion_tooltip = []
                
                for idx, row in gdf_colonias.iterrows():
                    suma_afec = 0.0
                    descripciones_fallas = []
                    for i in range(1, 11):
                        pozo_col = row.get(f'Pozo_{i}')
                        afectacion_col = row.get(f'Afectacion_{i}')
                        if pd.notna(pozo_col):
                            id_p_limpio = str(pozo_col).strip().upper()
                            id_p_con_guion = re.sub(r'^([A-Z]+)(\d+)([A-Z]*)$', r'\1-\2\3', id_p_limpio)
                            id_p_sin_guion = id_p_limpio.replace('-', '')
                            
                            if (id_p_limpio in dic_incidencias_activas or 
                                id_p_con_guion in dic_incidencias_activas or 
                                id_p_sin_guion in dic_incidencias_activas):
                                
                                falla = (
                                    dic_incidencias_activas.get(id_p_limpio) or 
                                    dic_incidencias_activas.get(id_p_con_guion) or 
                                    dic_incidencias_activas.get(id_p_sin_guion, 'Activa')
                                )
                                falla_txt = falla.get('diagnostico', falla.get('motivo', 'Activa')) if isinstance(falla, dict) else str(falla)
                                descripciones_fallas.append(f"{pozo_col}: {falla_txt}")
                                
                                if pd.notna(afectacion_col):
                                    try:
                                        val_str = str(afectacion_col).replace('%', '').strip()
                                        suma_afec += float(val_str)
                                    except: pass
                    
                    if descripciones_fallas:
                        lista_incidencias_tooltip.append(" | ".join(descripciones_fallas))
                        lista_afectacion_tooltip.append(f"{int(suma_afec)}%" if suma_afec > 0 else "N/D")
                    else:
                        lista_incidencias_tooltip.append("Ninguna")
                        lista_afectacion_tooltip.append("0%")

                gdf_colonias['Info_Incidencia'] = lista_incidencias_tooltip
                gdf_colonias['Info_Porcentaje'] = lista_afectacion_tooltip

                fg_colonias = folium.FeatureGroup(name="Colonias")
                def estilo_final(feature):
                    props = feature.get('properties', {})
                    nombre_actual = props.get('Col_atl')
                    col_sel = st.session_state.get('colonia_resaltada')
                    es_match = (col_sel is not None and nombre_actual == col_sel.get('Col_atl'))
                    color_dinamico, afectacion_val = calcular_color_colonia(props, dic_incidencias_activas)
                    fill_color_final = '#F1C40F' if es_match else color_dinamico
                    
                    if es_match:
                        border_color_final, weight_final, opacity_final = '#F39C12', 3, 0.5
                    elif afectacion_val > 0:
                        border_color_final, weight_final, opacity_final = color_dinamico, 2.5, 0.25
                    else:
                        border_color_final, weight_final, opacity_final = '#2980B9', 1, 0.08
                    
                    return {'fillColor': fill_color_final, 'color': border_color_final, 'weight': weight_final, 'fillOpacity': opacity_final}

                def estilo_hover(feature):
                    return {'fillOpacity': 0.8, 'weight': 4, 'color': '#FFFFFF'}

                folium.GeoJson(
                    gdf_colonias,
                    name="Colonias",
                    style_function=estilo_final,
                    highlight_function=estilo_hover,
                    tooltip=folium.GeoJsonTooltip(
                        fields=['Col_atl', 'Pozos', 'Sector', 'Distrito', 'Info_Incidencia', 'Info_Porcentaje'],
                        aliases=['Colonia:', 'Pozos:', 'Sector:', 'Distrito:', 'Incidencia:', 'Afectación:'],
                        localize=True, sticky=True
                    )
                ).add_to(fg_colonias)
                fg_colonias.add_to(m)

# 9.7. RENDERIZADO DE POZOS EN EL MAPA PRINCIPAL  -----------------------------------------------------------------------------------------------------------------------------------------------------------------

        if ver_pozos:  
            fg_pozos = folium.FeatureGroup(name="Pozos", overlay=True, control=True)
            for id_p, info in mapa_pozos_dict.items():
                d = lambda tag: data_scada.get(tag, (0, "N/A"))
                is_st = (info['status_label'] == 'SIN TELEMETRÍA')
                q, f_q = d(info['caudal']) if not is_st else (0.0, "N/A")
                p, f_p = d(info['presion']) if not is_st else (0.0, "N/A")
                sumer, f_s = d(info['sumergencia']) if not is_st else (0.0, "N/A")
                dinam, f_d = d(info['nivel_dinamico']) if not is_st else (0.0, "N/A")
                tanq, f_t = d(info['nivel_tanque']) if not is_st else (0.0, "N/A")
                col, f_col = d(info['columna']) if not is_st else (0.0, "N/A")
                h_arr_val, f_h_arr = d(info['h_arranque']) if not is_st else (0.0, "N/A")
                h_par_val, f_h_par = d(info['h_paro']) if not is_st else (0.0, "N/A")
                h_arr_fmt = formato_hora(h_arr_val)
                h_par_fmt = formato_hora(h_par_val)
                v = [d(t) for t in info['voltajes_l']] if not is_st else [(0.0, "N/A")]*3
                a = [d(t) for t in info['amperajes_l']] if not is_st else [(0.0, "N/A")]*3

                id_p_limpio = str(id_p).strip().upper()
                id_p_con_guion = re.sub(r'^([A-Z]+)(\d+)([A-Z]*)$', r'\1-\2\3', id_p_limpio)
                id_p_sin_guion = id_p_limpio.replace('-', '')
                
                tiene_incidencia_activa = (
                    id_p_limpio in dic_incidencias_activas or 
                    id_p_con_guion in dic_incidencias_activas or 
                    id_p_sin_guion in dic_incidencias_activas
                )

                rol_actual = st.session_state.get('rol', 'usuario')
                nombre_codificado = urllib.parse.quote(id_p)
                url_pozo_graf = f"?graficar_pozo={id_p}&nombre={nombre_codificado}&access=granted&role={rol_actual}"

                html_popup = f"""
            <div style="background: #050505; color: white; padding: 15px; border-radius: 12px; width: 380px; border: 1px solid {info['color_final']}; font-family: sans-serif;">
                <div style="display: flex; justify-content: space-between; border-bottom: 1px solid #333; padding-bottom: 8px; margin-bottom: 10px;">
                    <b style="color: #00d4ff; font-size: 16px;">POZO {id_p}</b>
                    <span style="font-size: 10px; background: {info['color_final']}; color: black; padding: 2px 8px; border-radius: 4px; font-weight: bold;">{info['status_label']}</span>
                </div>
                
                <div style="margin-bottom: 12px;">
                    <div style="font-size: 10px; color: #888; margin-bottom: 4px;">HIDRÁULICA</div>
                    <div style="display: flex; align-items: baseline; font-size: 11px; margin-bottom: 3px;">
                        <span>💧 Caudal: <b>{q:.2f} L/s</b></span>
                        <span style="color: #FFFF00; font-size: 8px; margin-left: auto;">{f_q}</span>
                    </div>
                    <div style="display: flex; align-items: baseline; font-size: 11px;">
                        <span>🚀 Presión: <b>{p:.2f} kg</b></span>
                        <span style="color: #FFFF00; font-size: 8px; margin-left: auto;">{f_p}</span>
                    </div>
                </div>

                <div style="margin-bottom: 12px;">
                    <div style="font-size: 10px; color: #888; margin-bottom: 4px;">NIVELES</div>
                    <div style="display: flex; align-items: baseline; font-size: 11px; margin-bottom: 3px;">
                        <span>🔋 Nivel de Tanque:<b>{tanq:.2f} mts</b></span>
                        <span style="color: #FFFF00; font-size: 8px; margin-left: auto;">{f_t}</span>
                    </div>
                    <div style="display: flex; align-items: baseline; font-size: 11px; margin-bottom: 3px;">
                        <span>📉 Nivel Dinámico/Estatico: <b>{dinam:.2f} m</b></span>
                        <span style="color: #FFFF00; font-size: 8px; margin-left: auto;">{f_d}</span>
                    </div>
                    <div style="display: flex; align-items: baseline; font-size: 11px; margin-bottom: 3px;">
                        <span>📏 Sumergencia: <b>{sumer:.2f} m</b></span>
                        <span style="color: #FFFF00; font-size: 8px; margin-left: auto;">{f_s}</span>
                    </div>
                    <div style="display: flex; align-items: baseline; font-size: 11px;">
                        <span>🏗️ Longitud de Columna: <b>{col:.2f} m</b></span>
                        <span style="color: #FFFF00; font-size: 8px; margin-left: auto;">{f_col}</span>
                    </div>
                </div>

                <div style="margin-bottom: 12px;">
                    <div style="font-size: 10px; color: #888; margin-bottom: 4px;">ELÉCTRICO</div>
                    <table style="width: 100%; font-size: 10px; border-collapse: collapse; margin-bottom: 8px;">
                        <tr style="color: #00d4ff; border-bottom: 1px solid #333; text-align: left;">
                            <th style="padding: 4px;">Fase</th>
                            <th style="padding: 4px;">Voltaje / Act.</th>
                            <th style="padding: 4px;">Amp / Act.</th>
                        </tr>
                        <tr style="border-bottom: 1px solid #222;">
                            <td style="padding: 6px 4px;">L1-L2</td>
                            <td><b>{v[0][0]:.1f}V</b> <span style="color:#FFFF00; font-size:8px; margin-left:4px;">{v[0][1]}</span></td>
                            <td><b>{a[0][0]:.1f}A</b> <span style="color:#FFFF00; font-size:8px; margin-left:4px;">{a[0][1]}</span></td>
                        </tr>
                        <tr style="border-bottom: 1px solid #222;">
                            <td style="padding: 6px 4px;">L2-L3</td>
                            <td><b>{v[1][0]:.1f}V</b> <span style="color:#FFFF00; font-size:8px; margin-left:4px;">{v[1][1]}</span></td>
                            <td><b>{a[1][0]:.1f}A</b> <span style="color:#FFFF00; font-size:8px; margin-left:4px;">{a[1][1]}</span></td>
                        </tr>
                        <tr>
                            <td style="padding: 6px 4px;">L1-L3</td>
                            <td><b>{v[2][0]:.1f}V</b> <span style="color:#FFFF00; font-size:8px; margin-left:4px;">{v[2][1]}</span></td>
                            <td><b>{a[2][0]:.1f}A</b> <span style="color:#FFFF00; font-size:8px; margin-left:4px;">{a[2][1]}</span></td>
                        </tr>
                    </table>
                    <div style="font-size: 10px; color: #888; margin-bottom: 4px; border-top: 1px solid #222; paddingTop: 5px;">HORARIOS</div>
                    <div style="display: flex; align-items: baseline; font-size: 11px; margin-bottom: 3px;">
                        <span>▶️ Arranque: <b>{h_arr_fmt}</b></span>
                        <span style="color: #FFFF00; font-size: 8px; margin-left: auto;">{f_h_arr}</span>
                    </div>
                    <div style="display: flex; align-items: baseline; font-size: 11px;">
                        <span>⏹️ Paro: <b>{h_par_fmt}</b></span>
                        <span style="color: #FFFF00; font-size: 8px; margin-left: auto;">{f_h_par}</span>
                    </div>

                    <div style="border-top: 1px solid #333; padding-top: 10px;">
                    <a href="{url_pozo_graf}" target="_blank" style="text-decoration: none;">
                        <div style="background: #00d4ff; color: #050a10; text-align: center; padding: 10px; border-radius: 6px; font-weight: bold; font-size: 12px;">
                            📊 VER ANÁLISIS HISTÓRICO
                        </div>
                    </a>
                </div>
            </div>
            """

                folium.Marker(
                    location=info['coord'],
                    icon=folium.DivIcon(
                        icon_size=(150,36),
                        icon_anchor=(-12, 6),
                        html=f'<div style="font-size: 9px; font-weight: bold; color: {info["color_final"]}; white-space: nowrap; text-shadow: 1px 1px #000; pointer-events: none;">{id_p}</div>'
                    )
                ).add_to(fg_pozos)

                if tiene_incidencia_activa:
                    info_incidencia_pozo = (
                        dic_incidencias_activas.get(id_p_limpio) or
                        dic_incidencias_activas.get(id_p_con_guion) or
                        dic_incidencias_activas.get(id_p_sin_guion, {})
                    )
                    if isinstance(info_incidencia_pozo, dict):
                        diagnostico_falla = info_incidencia_pozo.get('diagnostico', info_incidencia_pozo.get('motivo', 'FALLA'))
                        estatus_inc_pozo = str(info_incidencia_pozo.get('estatus', info_incidencia_pozo.get('estado', ''))).strip().upper()
                    else:
                        diagnostico_falla = str(info_incidencia_pozo)
                        estatus_inc_pozo = ""

                    if "EN PROCESO" in estatus_inc_pozo:
                        color_texto_falla_pozo = "#ffff00"
                    elif "PENDIENTE" in estatus_inc_pozo:
                        color_texto_falla_pozo = "#ff4d4d"
                    else:
                        color_texto_falla_pozo = _obtener_color_estado_inc(info_incidencia_pozo, estatus_inc_pozo)

                    html_globo_incidencia = f"""
                    <style>
                        @keyframes parpadeoAlertaIncPozo {{
                            0%, 100% {{ opacity: 1; transform: scale(1); }}
                            50% {{ opacity: 0.2; transform: scale(0.92); }}
                        }}
                        .alerta-parpadeo-inc-pozo {{
                            display: inline-block;
                            font-size: 13px;
                            margin-left: 6px;
                            animation: parpadeoAlertaIncPozo 0.9s infinite ease-in-out;
                        }}
                    </style>
                    <div style="position: relative; width: 380px; height: 80px; pointer-events: none; font-family: sans-serif;">
                        <svg style="position: absolute; top: 0; left: 0; width: 100%; height: 100%; overflow: visible;">
                            <line x1="15" y1="65" x2="75" y2="35" stroke="#ff4d4d" stroke-width="2" />
                            <circle cx="15" cy="65" r="4" fill="#ffffff" stroke="#ff4d4d" stroke-width="2" />
                        </svg>
                        <div style="position: absolute; top: 0px; left: 75px; display: inline-flex; align-items: center; background: #000000; border: 2px solid #ff4d4d; border-radius: 6px; padding: 4px 8px; white-space: nowrap; box-shadow: 0 4px 8px rgba(0,0,0,0.6); pointer-events: auto;">
                            <span style="font-size: 14px; margin-right: 6px;">🛠️</span>
                            <span style="font-size: 11px; font-weight: bold; color: #ffffff; margin-right: 8px;">{id_p}</span>
                            <span style="font-size: 10px; font-weight: bold; color: {color_texto_falla_pozo};">{str(diagnostico_falla).upper()}</span>
                            <span class="alerta-parpadeo-inc-pozo">⚠️</span>
                        </div>
                    </div>
                    """
                    
                    folium.Marker(
                        location=info['coord'],
                        icon=folium.DivIcon(icon_size=(350, 80), icon_anchor=(15, 65), html=html_globo_incidencia),
                        popup=folium.Popup(html_popup, max_width=450),
                        tooltip=f"⚠️ POZO {id_p} - {diagnostico_falla}"
                    ).add_to(fg_pozos)
                    
                elif info.get('blink'):
                    folium.Marker(location=info['coord'], icon=folium.DivIcon(html=get_blink_icon(info['color_final'])), popup=folium.Popup(html_popup, max_width=450)).add_to(fg_pozos)
                else:
                    folium.CircleMarker(location=info['coord'], radius=3, color=info['color_final'], fill=True, fill_color=info['color_final'], fill_opacity=1, popup=folium.Popup(html_popup, max_width=450)).add_to(fg_pozos)

            fg_pozos.add_to(m)


# 9.8. RENDERIZADO DE TANQUES EN EL MAPA PRINCIPAL  -----------------------------------------------------------------------------------------------------------------------------------------------------------------
        if ver_tanques:
            for id_tq, info in mapa_tanques_dict.items():
                try:
                    val_nivel, fecha_tq = data_scada.get(info['tag_nivel'], (0, "N/A"))
                    url_grafico = f"?graficar_tanque={info['tag_nivel']}&nombre={info['nombre'].replace(' ', '%20')}&access=granted&role={st.session_state.get('rol', 'usuario')}"

                    html_popup_tq = f"""
                    <div style="background: #050505; color: white; padding: 12px; border-radius: 10px; width: 250px; border: 2px solid #00d4ff; font-family: sans-serif;">
                        <b style="color: #00d4ff; font-size: 14px;">TANQUE: {info['nombre']}</b><br>
                        <hr style="border: 0.5px solid #333;">
                        <div style="font-size: 12px; margin-bottom: 10px;">💧 Nivel Actual: <b>{val_nivel:.2f} m</b></div>
                        <div style="text-align: center;">
                            <a href="{url_grafico}" target="_blank" style="background-color: #00d4ff; color: black; padding: 10px; text-decoration: none; border-radius: 5px; font-weight: bold; font-size: 11px; display: inline-block; width: 90%; border: 1px solid #00d4ff;">📊 VER GRÁFICO HISTÓRICO</a>
                        </div>
                    </div>
                    """
                    folium.RegularPolygonMarker(location=info['coord'], number_of_sides=6, radius=5, color="#00d4ff", fill=True, fill_color="#00d4ff", popup=folium.Popup(html_popup_tq, max_width=300), tooltip=f"Tanque: {info['nombre']}").add_to(m)
                except: continue

# 9.9.  RENDERIZADO DE REBOMBEOS EN EL MAPA PRINCIPAL -----------------------------------------------------------------------------------------------------------------------------------------------------------------------------
        for id_rb, info in mapa_rebombeos_dict.items():
            id_rb_limpio = str(id_rb).strip().upper()
            id_rb_con_guion = re.sub(r'^([A-Z]+)-?(\d+)([A-Z]*)$', r'\1-\2\3', id_rb_limpio)
            id_rb_sin_guion = id_rb_limpio.replace('-', '')

            tiene_incidencia_rb = (
                id_rb_limpio in dic_incidencias_activas or
                id_rb_con_guion in dic_incidencias_activas or
                id_rb_sin_guion in dic_incidencias_activas
            )

            # Si no está activada la capa de rebombeos y tampoco tiene incidencia activa, se omite
            if not ver_rebombeos and not tiene_incidencia_rb:
                continue

            try:
                d = lambda tag: data_scada.get(tag, (0, "N/A"))
                is_st = (info.get('status_label') == 'SIN TELEMETRÍA')
                
                pres, f_p = d(info['presion']) if not is_st else (0.0, "N/A")
                ntq, f_t = d(info['nivel_tanque']) if not is_st else (0.0, "N/A")
                
                v_rb = [d(t) for t in info.get('voltajes_l', [])] if not is_st and info.get('voltajes_l') else [(0.0, "N/A")]*3
                a_rb = [d(t) for t in info.get('amperajes_l', [])] if not is_st and info.get('amperajes_l') else [(0.0, "N/A")]*3

                html_popup_rb = f"""
            <div style="background: #050505; color: white; padding: 12px; border-radius: 10px; width: 300px; border: 2px solid {info['color_final']}; font-family: sans-serif;">
                <div style="display: flex; justify-content: space-between;">
                    <b style="color: {info['color_final']}; font-size: 14px;">REBOMBEO: {id_rb}</b>
                    <span style="font-size: 10px; background: {info['color_final']}; color: black; padding: 2px 6px; border-radius: 4px; font-weight: bold;">{info['status_label']}</span>
                </div>
                <hr style="border: 0.5px solid #333; margin: 8px 0;">
                <div style="font-size: 11px; margin-bottom: 5px;">
                    🚀 Presión: <b>{pres:.2f} kg</b> <span style="color:#FFFF00; font-size:8px;">{f_p}</span><br>
                    🔋 Nivel Tanque: <b>{ntq:.2f} m</b> <span style="color:#FFFF00; font-size:8px;">{f_t}</span>
                </div>
                <table style="width: 100%; font-size: 9px; border-collapse: collapse; margin-top: 5px;">
                    <tr style="color: #00d4ff; border-bottom: 1px solid #333; text-align: left;">
                        <th>Fase</th><th>Voltaje</th><th>Amp</th>
                    </tr>
                    <tr><td>L1-L2</td><td>{v_rb[0][0]:.0f}V</td><td>{a_rb[0][0]:.1f}A</td></tr>
                    <tr><td>L2-L3</td><td>{v_rb[1][0]:.0f}V</td><td>{a_rb[1][0]:.1f}A</td></tr>
                    <tr><td>L1-L3</td><td>{v_rb[2][0]:.0f}V</td><td>{a_rb[2][0]:.1f}A</td></tr>
                </table>
            </div>
            """

                if ver_rebombeos:
                    folium.Marker(
                        location=info['coord'],
                        icon=folium.DivIcon(
                            icon_size=(150, 36),
                            icon_anchor=(-12, 6),
                            html=f'<div style="font-size: 9px; font-weight: bold; color: {info["color_final"]}; white-space: nowrap; text-shadow: 1px 1px #000; pointer-events: none;">{id_rb}</div>'
                        )
                    ).add_to(m)

                if tiene_incidencia_rb:
                    info_incidencia_rb = (
                        dic_incidencias_activas.get(id_rb_limpio) or
                        dic_incidencias_activas.get(id_rb_con_guion) or
                        dic_incidencias_activas.get(id_rb_sin_guion, {})
                    )
                    diagnostico_falla_rb = (
                        info_incidencia_rb.get('diagnostico', info_incidencia_rb.get('motivo', 'FALLA'))
                        if isinstance(info_incidencia_rb, dict)
                        else str(info_incidencia_rb)
                    )

                    estado_inc_rb = (
                        str(info_incidencia_rb.get('estado', info_incidencia_rb.get('estatus', info_incidencia_rb.get('status', '')))).strip().upper()
                        if isinstance(info_incidencia_rb, dict)
                        else ""
                    )
                    if "EN PROCESO" in estado_inc_rb:
                        color_texto_falla_rb = "#ffff00"
                    elif "PENDIENTE" in estado_inc_rb:
                        color_texto_falla_rb = "#ff4d4d"
                    else:
                        color_texto_falla_rb = "#ff4d4d"

                    html_globo_incidencia_rb = f"""
                    <style>
                        @keyframes parpadeoAlertaInc {{
                            0%, 100% {{ opacity: 1; transform: scale(1); }}
                            50% {{ opacity: 0.2; transform: scale(0.92); }}
                        }}
                        .alerta-parpadeo-inc {{
                            display: inline-block;
                            font-size: 13px;
                            margin-left: 6px;
                            animation: parpadeoAlertaInc 0.9s infinite ease-in-out;
                        }}
                    </style>
                    <div style="position: relative; width: 380px; height: 80px; pointer-events: none; font-family: sans-serif;">
                        <svg style="position: absolute; top: 0; left: 0; width: 100%; height: 100%; overflow: visible;">
                            <line x1="15" y1="65" x2="75" y2="35" stroke="#ff4d4d" stroke-width="2" />
                            <circle cx="15" cy="65" r="4" fill="#ffffff" stroke="#ff4d4d" stroke-width="2" />
                        </svg>
                        <div style="position: absolute; top: 0px; left: 75px; display: inline-flex; align-items: center; background: #000000; border: 2px solid #ff4d4d; border-radius: 6px; padding: 4px 8px; white-space: nowrap; box-shadow: 0 4px 8px rgba(0,0,0,0.6); pointer-events: auto;">
                            <span style="font-size: 14px; margin-right: 6px;">🛠️</span>
                            <span style="font-size: 11px; font-weight: bold; color: #ffffff; margin-right: 8px;">{id_rb}</span>
                            <span style="font-size: 10px; font-weight: bold; color: {color_texto_falla_rb};">{diagnostico_falla_rb.upper()}</span>
                            <span class="alerta-parpadeo-inc">⚠️</span>
                        </div>
                    </div>
                    """
                    
                    folium.Marker(
                        location=info['coord'],
                        icon=folium.DivIcon(icon_size=(350, 80), icon_anchor=(15, 65), html=html_globo_incidencia_rb),
                        popup=folium.Popup(html_popup_rb, max_width=350),
                        tooltip=f"⚠️ REBOMBEOS {id_rb} - {diagnostico_falla_rb}"
                    ).add_to(m)
                    
                elif ver_rebombeos:
                    if info.get('blink'):
                        folium.Marker(location=info['coord'], icon=folium.DivIcon(html=get_blink_icon(info['color_final'])), popup=folium.Popup(html_popup_rb, max_width=350)).add_to(m)
                    else:
                        folium.RegularPolygonMarker(location=info['coord'], number_of_sides=4, radius=6, color=info['color_final'], fill=True, fill_color=info['color_final'], popup=folium.Popup(html_popup_rb, max_width=350)).add_to(m)
            except:
                continue

# 9.10. RENDERIZADO DE MACROMEDIDORES EN EL MAPA PRINCIPAL ------------------------------------------------------------------------------------------------------------------------------------------------------------------------
        if ver_macromedidores:
            from datetime import datetime, timedelta
            datos_macromedidores = cargar_medidores_desde_db()
            fecha_limite = datetime.now() - timedelta(days=5)

            for id_mm, info in datos_macromedidores.items():
                # --- FILTRO ---
                if str(id_mm) == '1000' or info.get('nombre') == 'Sin instalar':
                    continue

                # --- LÓGICA DE ESTADO Y COLOR ---
                es_falla = info['ultima_fecha'] < fecha_limite
                
                color_borde = '#FF0000' if es_falla else '#B19CD9'
                color_relleno = '#8B0000' if es_falla else '#800080'
                color_popup = '#FF0000' if es_falla else '#800080'
                clase_animacion = "pulsante" if es_falla else ""

                try:
                    # Recuperamos la lógica completa del botón de gráfico
                    url_pestaña = f"?ver_grafico={id_mm}&nombre={info.get('nombre', 'Medidor').replace(' ', '%20')}&access=granted&role={st.session_state.get('rol', 'usuario')}"
                    
                    html_popup_mm = f"""
                    <div style="background: #050505; color: white; padding: 12px; border-radius: 10px; width: 220px; border: 2px solid {color_popup}; font-family: sans-serif;">
                        <b style="color: {color_popup}; font-size: 14px;">MACROMEDIDOR: {id_mm}</b>
                        <hr style="border: 0.5px solid #333; margin: 8px 0;">
                        <div style="font-size: 12px;">
                            📍 Nombre: <b>{info.get('nombre', 'N/A')}</b><br>
                            📡 Última transmisión: <b>{info['ultima_fecha'].strftime('%Y-%m-%d')}</b>
                        </div>
                        <div style="margin-top: 10px; text-align: center;">
                            <a href="{url_pestaña}" target="_blank" style="background-color: {color_popup}; color: white; padding: 8px; text-decoration: none; border-radius: 5px; font-weight: bold; font-size: 11px; display: inline-block; width: 90%;">📊 ABRIR GRÁFICO</a>
                        </div>
                    </div>
                    """
                    
                    # SVG con la clase de parpadeo (pulsante)
                    html_svg = f"""
                    <svg width="20" height="20" class="{clase_animacion}">
                        <circle cx="10" cy="10" r="6" stroke="{color_borde}" stroke-width="2" fill="{color_relleno}" fill-opacity="0.9" />
                    </svg>
                    """
                    
                    # Punto principal
                    folium.Marker(
                        location=info['coord'],
                        icon=folium.DivIcon(icon_size=(20, 20), icon_anchor=(10, 10), html=html_svg),
                        popup=folium.Popup(html_popup_mm, max_width=300)
                    ).add_to(m)
                    
                    # Texto combinado: ID y Nombre
                    color_texto = "#FF4C4C" if es_falla else "#FFFFFF"
                    html_etiqueta = f"""
                    <div style="font-size: 11px; font-weight: bold; color: {color_texto}; text-shadow: 1px 1px #000; white-space: nowrap;">
                        - {id_mm} {info.get('nombre', 'N/A')}
                    </div>
                    """
                    
                    folium.Marker(
                        location=info['coord'], 
                        icon=folium.DivIcon(icon_anchor=(-15, 10), html=html_etiqueta)
                    ).add_to(m)
                    
                except Exception as e:
                    continue

        folium.LayerControl(position='topright', collapsed=False).add_to(m)
        folium_static(m, width=None, height=650)

    st.markdown("##### 🗺️ % de Afectación en Sectores")
    col_l1, col_l2, col_l3, col_l4, col_l5 = st.columns(5)
    estilo_tarjeta = "background: linear-gradient(180deg, rgba(11, 26, 41, 0.95) 0%, rgba(0, 0, 0, 1) 100%); border: 1px solid #1f4068; padding: 10px 5px; border-radius: 10px; text-align: center; box-shadow: 0px 4px 10px rgba(0, 0, 0, 0.5);"

    with col_l1: st.markdown(f'<div style="{estilo_tarjeta}"><span style="color: #888888; font-size: 0.7rem; font-weight: bold; text-transform: uppercase; display: block; margin-bottom: 4px;">Rojo (Crítico)</span><span style="color: #FF0000; font-size: 1.1rem; font-weight: bold;">76% - 100%</span></div>', unsafe_allow_html=True)
    with col_l2: st.markdown(f'<div style="{estilo_tarjeta}"><span style="color: #888888; font-size: 0.7rem; font-weight: bold; text-transform: uppercase; display: block; margin-bottom: 4px;">Amarillo (Alto)</span><span style="color: #FFFF00; font-size: 1.1rem; font-weight: bold;">51% - 75%</span></div>', unsafe_allow_html=True)
    with col_l3: st.markdown(f'<div style="{estilo_tarjeta}"><span style="color: #888888; font-size: 0.7rem; font-weight: bold; text-transform: uppercase; display: block; margin-bottom: 4px;">Naranja (Moderado)</span><span style="color: #FFA500; font-size: 1.1rem; font-weight: bold;">31% - 50%</span></div>', unsafe_allow_html=True)
    with col_l4: st.markdown(f'<div style="{estilo_tarjeta}"><span style="color: #888888; font-size: 0.7rem; font-weight: bold; text-transform: uppercase; display: block; margin-bottom: 4px;">Azul Claro (Leve)</span><span style="color: #69ADDD; font-size: 1.1rem; font-weight: bold;">1% - 30%</span></div>', unsafe_allow_html=True)
    with col_l5: st.markdown(f'<div style="{estilo_tarjeta}"><span style="color: #888888; font-size: 0.7rem; font-weight: bold; text-transform: uppercase; display: block; margin-bottom: 4px;">Normal</span><span style="color: #3498DB; font-size: 1.1rem; font-weight: bold;">0%</span></div>', unsafe_allow_html=True)

# ==============================================================================
# PESTAÑA 2: INCIDENCIAS ACTIVAS Y DEL DÍA (CON MAPA DE CALOR Y TENDENCIA MENSUAL)
# ==============================================================================
elif tab_activa == "incidencias":
    st.markdown('<div class="titulo-superior">REGISTRO Y SEGUIMIENTO A EVENTOS OPERATIVOS </div>', unsafe_allow_html=True)
    
    tz_mx = pytz.timezone('America/Mexico_City')
    ahora_mx = datetime.now(tz_mx)

    def normalizar_id(valor):
        return str(valor).strip().upper()

    @st.cache_data(ttl=60)
    def get_geometries(num_pozo):
        if not num_pozo:
            return None
            
        id_busqueda = str(num_pozo).strip().upper()
        engine = get_mysql_telemetria_engine()
        if engine is None:
            return None
            
        try:
            query = """
                SELECT ST_AsText(geom) as geom_wkt, Pozos, Col_atl, Sector, Distrito, Supervisor 
                FROM Diccionario_sectores 
                WHERE Pozos = %s 
                   OR Pozos LIKE %s 
                   OR Pozos LIKE %s 
                   OR Pozos LIKE %s
            """
            p_exacto = id_busqueda
            p_comienza = f"{id_busqueda},%"
            p_medio = f"%, {id_busqueda},%"
            p_termina = f"%, {id_busqueda}"
            
            df = pd.read_sql(query, engine, params=(p_exacto, p_comienza, p_medio, p_termina))
            
            if not df.empty:
                def pozo_en_lista(cell_value):
                    if pd.isna(cell_value):
                        return False
                    pozos_en_celda = [p.strip().upper() for p in str(cell_value).replace(';', ',').split(',')]
                    return id_busqueda in pozos_en_celda

                df = df[df['Pozos'].apply(pozo_en_lista)]

            if not df.empty and 'geom_wkt' in df.columns and df['geom_wkt'].iloc[0] is not None:
                df['geometry'] = df['geom_wkt'].apply(wkt.loads)
                gdf = gpd.GeoDataFrame(df, geometry='geometry')
                gdf.set_crs(epsg=32613, inplace=True)
                return gdf.to_crs(epsg=4326)
                
        except Exception as e:
            st.error(f"Error en BD al obtener geometrías de colonias: {e}")
            
        return None

    @st.cache_data(ttl=60)
    def get_geometria_sector_completa(sector_nombre):
        if not sector_nombre or str(sector_nombre).strip().upper() in ['NAN', 'N/A', 'NONE', 'SIN SECTOR']:
            return None
            
        sec_busqueda = str(sector_nombre).strip()
        engine = get_mysql_telemetria_engine()
        if engine is None:
            return None
            
        try:
            query = """
                SELECT ST_AsText(geom) as geom_wkt, Sector, Col_atl, Pozos,
                       Pozo_1, Afectacion_1, Pozo_2, Afectacion_2,
                       Pozo_3, Afectacion_3, Pozo_4, Afectacion_4,
                       Pozo_5, Afectacion_5, Pozo_6, Afectacion_6,
                       Pozo_7, Afectacion_7, Pozo_8, Afectacion_8,
                       Pozo_9, Afectacion_9, Pozo_10, Afectacion_10,
                       Pozo_11, Afectacion_11, Pozo_12, Afectacion_12 
                FROM Diccionario_sectores 
                WHERE TRIM(Sector) = %s
            """
            df = pd.read_sql(query, engine, params=(sec_busqueda,))
            
            if not df.empty and 'geom_wkt' in df.columns and df['geom_wkt'].iloc[0] is not None:
                df['geometry'] = df['geom_wkt'].apply(wkt.loads)
                gdf = gpd.GeoDataFrame(df, geometry='geometry')
                gdf.set_crs(epsg=32613, inplace=True)
                return gdf.to_crs(epsg=4326)
                
        except Exception as e:
            st.error(f"Error en BD al obtener geometría completa del sector: {e}")
            
        return None

    @st.cache_data(ttl=300)
    def get_todas_las_colonias_diccionario():
        engine = get_mysql_telemetria_engine()
        if engine is None:
            return []
        try:
            query = "SELECT DISTINCT Col_atl FROM Diccionario_colonias WHERE Col_atl IS NOT NULL AND Col_atl != ''"
            df_cols = pd.read_sql(query, engine)
            if not df_cols.empty:
                lista = sorted([str(c).strip() for c in df_cols['Col_atl'].dropna().unique() if str(c).strip()])
                return lista
        except Exception:
            pass
        return []

    # Función auxiliar para obtener y ordenar alfabéticamente las colonias de un sector
    @st.cache_data(ttl=60)
    def get_colonias_del_sector_ordenadas(sec_nombre):
        if not sec_nombre or str(sec_nombre).strip().upper() in ['NAN', 'N/A', 'NONE', 'SIN SECTOR']:
            return []
        engine = get_mysql_telemetria_engine()
        if engine is None:
            return []
        try:
            q_sec = "SELECT Col_atl FROM Diccionario_sectores WHERE TRIM(Sector) = %s"
            df_s = pd.read_sql(q_sec, engine, params=(str(sec_nombre).strip(),))
            if not df_s.empty and 'Col_atl' in df_s.columns:
                val_col = df_s['Col_atl'].iloc[0]
                if pd.notnull(val_col) and str(val_col).strip():
                    # Dividimos por coma, limpiamos espacios y ordenamos alfabéticamente
                    lista_cruda = [c.strip() for c in str(val_col).split(',') if c.strip()]
                    return sorted(list(set(lista_cruda)))
        except Exception:
            pass
        return []

    @st.fragment
    def renderizar_bloque_incidencia(row, index, tipo):
        val = row['NUM_POZO']
        id_pozo_original = str(val).strip().upper() if pd.notna(val) else ""
        
        gdf_col = get_geometries(id_pozo_original) if id_pozo_original else None

        sector_nombre = "N/A"
        distrito_val = "N/A"
        if gdf_col is not None and not gdf_col.empty:
            if 'Sector' in gdf_col.columns and pd.notnull(gdf_col['Sector'].iloc[0]):
                sector_nombre = str(gdf_col['Sector'].iloc[0]).strip()
            if 'Distrito' in gdf_col.columns and pd.notnull(gdf_col['Distrito'].iloc[0]):
                distrito_val = str(gdf_col['Distrito'].iloc[0]).strip()

        gdf_sector = get_geometria_sector_completa(sector_nombre)

        st.markdown("""
            <style>
            [data-testid="column"] { padding-left: 0px !important; padding-right: 0px !important; }
            </style>
        """, unsafe_allow_html=True)        

        col1, col2 = st.columns([3, 2], gap="small")
        
        with col1:
            if gdf_sector is not None and not gdf_sector.empty:
                try:
                    lat, lon = gdf_sector.geometry.centroid.y.mean(), gdf_sector.geometry.centroid.x.mean()
                    
                    m = folium.Map(location=[lat, lon], zoom_start=13, tiles="CartoDB dark_matter", attribution_control=False)

                    api_key = "cb1_26ji_1_864817f3cb73c0bdbe0daccd"
                    folium.TileLayer(
                        tiles=f"https://{{s}}.basemaps.cartocdn.com/rastertiles/dark_all/{{z}}/{{x}}/{{y}}.png?key={api_key}",
                        name="Vista Nocturna",
                        attr='&copy; CARTO',
                        subdomains="abcd", max_zoom=20, overlay=False, control=True
                    ).add_to(m)
                    
                    r_sec = gdf_sector.iloc[0]
                    # Obtenemos las colonias ordenadas alfabéticamente para el mapa
                    cols_ordenadas_mapa = get_colonias_del_sector_ordenadas(sector_nombre)
                    col_atl_val = ", ".join(cols_ordenadas_mapa) if cols_ordenadas_mapa else str(r_sec.get('Col_atl', 'N/A'))
                    
                    df_todas_inc = get_data()
                    pozos_activos_dict = {}
                    if isinstance(df_todas_inc, pd.DataFrame) and not df_todas_inc.empty:
                        for _, r_inc_act in df_todas_inc.iterrows():
                            if str(r_inc_act.get('ESTATUS', '')).upper() in ['EN PROCESO', 'PENDIENTE']:
                                p_num = normalizar_id(r_inc_act.get('NUM_POZO'))
                                pozos_activos_dict[p_num] = str(r_inc_act.get('ESTATUS', '')).upper()

                    pozos_afectaciones_html = ""
                    for i in range(1, 11):
                        p_field = f'Pozo_{i}'
                        a_field = f'Afectacion_{i}'
                        if p_field in r_sec and pd.notnull(r_sec[p_field]) and str(r_sec[p_field]).strip():
                            p_val = str(r_sec[p_field]).strip()
                            p_val_norm = normalizar_id(p_val)
                            
                            raw_a = str(r_sec[a_field]) if a_field in r_sec and pd.notnull(r_sec[a_field]) else "0"
                            a_val = raw_a.replace('%', '').strip()
                            
                            estatus_pozo = pozos_activos_dict.get(p_val_norm, "")
                            if estatus_pozo == 'EN PROCESO':
                                color_pozo = "#f1c40f" # Amarillo
                                estado_txt = " (En Proceso)"
                            elif estatus_pozo == 'PENDIENTE':
                                color_pozo = "#e74c3c" # Rojo
                                estado_txt = " (Pendiente)"
                            else:
                                color_pozo = "#ffffff" # Blanco normal
                                estado_txt = ""

                            pozos_afectaciones_html += f"""
                                <div style="margin-bottom: 2px; color: {color_pozo};">
                                    • <b>{p_val}:</b> {a_val}% <span style="font-size: 9px; opacity: 0.8;">{estado_txt}</span>
                                </div>
                            """
                    
                    if not pozos_afectaciones_html:
                        pozos_afectaciones_html = f"<div>{str(r_sec.get('Pozos', 'N/A'))}</div>"

                    html_tooltip = f"""
                    <div style="background: rgba(13, 27, 42, 0.95); color: #ffffff; padding: 10px 14px; border: 1px solid #00d4ff; font-size: 11px; border-radius: 6px; width: 290px; max-width: 290px; word-wrap: break-word; overflow-wrap: break-word; box-shadow: 0 4px 12px rgba(0,0,0,0.7);">
                        <b style="color: #00d4ff; font-size: 12px;">Sector: {sector_nombre}</b>
                        <hr style="margin: 6px 0; border-color: #1f3a5f;">
                        <div style="margin-bottom: 6px;">
                            <b>Colonias:</b> 
                            <div style="white-space: normal; color: #b0c4de; background: rgba(0,0,0,0.3); padding: 5px 8px; border-radius: 4px; margin-top: 3px; border: 1px solid #1b2a38; line-height: 1.3;">
                                {col_atl_val}
                            </div>
                        </div>
                        <div style="margin-bottom: 4px;"><b>Pozos y Afectación:</b></div>
                        {pozos_afectaciones_html}
                    </div>
                    """

                    folium.GeoJson(
                        gdf_sector, 
                        style_function=lambda x: {'fillColor': '#00d4ff', 'color': '#ffffff', 'weight': 1.5, 'fillOpacity': 0.35},
                        tooltip=folium.Tooltip(html_tooltip, sticky=True)
                    ).add_to(m)
                    
                    for _, r in gdf_sector.iterrows():
                        if r.geometry:
                            c = r.geometry.centroid
                            destino = [c.y + 0.001, c.x + 0.001]
                            folium.CircleMarker([c.y, c.x], radius=3, color="#00d4ff", fill=True, fill_color="#00d4ff").add_to(m)
                            folium.PolyLine(locations=[[c.y, c.x], destino], color="#00d4ff", weight=1).add_to(m)
                            folium.CircleMarker(destino, radius=3, color="#00d4ff", fill=True, fill_color="#00d4ff").add_to(m)
                            folium.Marker(
                                location=destino,
                                icon=folium.DivIcon(
                                    icon_size=(220, 30),
                                    html=f'<div style="background: rgba(0, 0, 0, 0.9); color: #00d4ff; padding: 3px 8px; border: 1px solid #00d4ff; font-size: 10px; font-weight: bold; border-radius: 4px; white-space: nowrap; margin-left: 5px;">Sector: {sector_nombre}</div>'
                                )
                            ).add_to(m)
                    
                    Fullscreen(position='topright').add_to(m)
                    st_folium(m, use_container_width=True, height=400, key=f"map_sector_{id_pozo_original}_{index}")
                except Exception as e:
                    st.error(f"Error al renderizar el mapa del sector: {e}")
            else:
                st.warning(f"Sin geometría de sector disponible para '{sector_nombre}'.")

        with col2:
            st.subheader("Tiempo de Atención")
            estatus = str(row.get('ESTATUS', '')).upper()
            inicio = pd.to_datetime(row['FECHA_HORA_INICIO']).tz_localize(None).tz_localize(tz_mx)
            valor_raw = row.get('TIEMPO_ESTIMADO_ATENCION')
            
            if pd.notnull(valor_raw):
                try:
                    estimado = float(valor_raw)
                    hora_limite = inicio + pd.Timedelta(hours=estimado)
                except ValueError:
                    hora_limite = inicio
            else:
                hora_limite = inicio
            
            total_seg = (hora_limite - inicio).total_seconds()
            porcentaje = min(max(0, (ahora_mx - inicio).total_seconds()) / total_seg, 1.0) if total_seg > 0 else 1.0
            st.progress(porcentaje)
            
            data = pd.DataFrame({
                'Evento': ['Inicio', 'Ahora', 'Límite'], 
                'Tiempo': [inicio, ahora_mx, hora_limite], 
                'Color': ['#00CC96', '#1f77b4', '#FF4B4B']
            })
            chart = alt.Chart(data).mark_point(shape='triangle-up', size=300).encode(
                x='Tiempo:T', y=alt.value(0), color=alt.Color('Color', scale=None)
            ).properties(height=50)
            st.altair_chart(chart, use_container_width=True)
            
            restante = hora_limite - ahora_mx
            if estatus == 'CERRADA':
                st.info("✅ Incidencia Cerrada")
            elif ahora_mx > hora_limite:
                st.error("🔴 Restante: Excedido")
            else:
                st.success(f"✅ Restante: {int(restante.total_seconds()//3600)}h {int((restante.total_seconds()%3600)//60)}m")
            
            transcurrido = ahora_mx - inicio
            dias = transcurrido.days
            horas = transcurrido.seconds // 3600
            minutos = (transcurrido.seconds % 3600) // 60
            st.markdown(f"⏱️ **Duración del evento:** {dias}d {horas}h {minutos}m")

            responsable_val = row.get('RESPONSABLE', 'N/A')
            col_sec, col_dis, col_res = st.columns(3)
            with col_sec: st.markdown(f"📍 **Sector:** {sector_nombre}")
            with col_dis: st.markdown(f"🏢 **Distrito:** {distrito_val}")
            with col_res: st.markdown(f"👤 **Responsable:** {responsable_val}")

    # --- CARGA Y FILTRADO DE DATOS BASE ---
    df_incidencias = get_data()

    if isinstance(df_incidencias, pd.DataFrame) and not df_incidencias.empty:
        df_incidencias['FECHA_HORA_INICIO'] = pd.to_datetime(df_incidencias['FECHA_HORA_INICIO'])
        df_incidencias['FECHA_HORA_FIN'] = pd.to_datetime(df_incidencias['FECHA_HORA_FIN'], errors='coerce')
        df_final = df_incidencias.sort_values(by='FECHA_HORA_INICIO', ascending=False)
        
        hoy = pd.Timestamp.now(tz=pytz.timezone('America/Mexico_City')).normalize().tz_localize(None)
        f_inicio_norm = df_final['FECHA_HORA_INICIO'].dt.tz_localize(None).dt.normalize()
        f_fin_norm = df_final['FECHA_HORA_FIN'].dt.tz_localize(None).dt.normalize()
        
        mask_activas = df_final['ESTATUS'].str.upper().isin(['EN PROCESO', 'PENDIENTE'])
        mask_cerradas_hoy = (df_final['ESTATUS'].str.upper() == 'CERRADA') & ((f_inicio_norm == hoy) | (f_fin_norm == hoy))
        
        df_actual = df_final[mask_activas | mask_cerradas_hoy]
        df_historial = df_final[(df_final['ESTATUS'].str.upper() == 'CERRADA') & (f_fin_norm < hoy) & (f_inicio_norm < hoy)].copy()

        # --- ESTRUCTURA EN DOS COLUMNAS PRINCIPALES (SUPERIOR) ---
        col_panel_izq, col_panel_der = st.columns([1.1, 2.7], gap="medium")

        # ==============================================================================
        # COLUMNA IZQUIERDA: SELECTOR DE COLONIAS Y TARJETAS HUD
        # ==============================================================================
        with col_panel_izq:
            st.markdown('<div style="color: #00d4ff; font-weight: bold; font-size: 14px; margin-bottom: 8px; letter-spacing: 1px;">// Colonias Afectadas por incidencias</div>', unsafe_allow_html=True)

            todas_las_colonias_dict = get_todas_las_colonias_diccionario()
            opciones_selectbox = ["🔍"] + todas_las_colonias_dict

            colonia_seleccionada = st.selectbox("Seleccionar o buscar colonia:", opciones_selectbox, key="select_colonia_hud")
            
            filtrar_por_colonia = None if colonia_seleccionada == "🔍" else colonia_seleccionada.strip().upper()

            st.markdown("""
                <style>
                .hud-card {
                    background: linear-gradient(180deg, rgba(13, 27, 42, 0.95) 0%, rgba(6, 14, 24, 1) 100%);
                    border: 1px solid #1f3a5f;
                    border-radius: 8px;
                    padding: 8px 10px;
                    margin-bottom: 8px;
                    box-shadow: 0 3px 10px rgba(0,0,0,0.5);
                }
                .colonias-box-hud {
                    background-color: rgba(0, 0, 0, 0.4);
                    border: 1px solid #1b2a38;
                    border-radius: 5px;
                    padding: 5px 8px;
                    max-height: 75px;
                    overflow-y: auto;
                    font-size: 10px;
                    color: #b0c4de;
                    margin-top: 3px;
                    line-height: 1.2;
                    white-space: normal;
                    word-wrap: break-word;
                }
                .colonias-box-hud::-webkit-scrollbar { width: 3px; }
                .colonias-box-hud::-webkit-scrollbar-thumb { background: #00d4ff; border-radius: 3px; }
                </style>
            """, unsafe_allow_html=True)

            gdf_sec_geo = get_todos_los_sectores_geo()
            sectores_agrupados = {}

            for _, r_inc in df_actual.iterrows():
                id_p_inc = normalizar_id(r_inc.get('NUM_POZO'))
                inicio_inc = pd.to_datetime(r_inc.get('FECHA_HORA_INICIO')).tz_localize(None).tz_localize(tz_mx)
                estatus_inc = str(r_inc.get('ESTATUS', '')).upper()
                fin_inc = r_inc.get('FECHA_HORA_FIN')

                if estatus_inc == 'CERRADA' and pd.notnull(fin_inc):
                    fin_dt = pd.to_datetime(fin_inc).tz_localize(None).tz_localize(tz_mx)
                    duracion_delta = fin_dt - inicio_inc
                else:
                    duracion_delta = ahora_mx - inicio_inc

                segundos_fuera = duracion_delta.total_seconds()
                
                dias = duracion_delta.days
                horas = duracion_delta.seconds // 3600
                minutos = (duracion_delta.seconds % 3600) // 60
                
                if dias > 0:
                    tiempo_str = f"{dias}d {horas}h"
                elif horas > 0:
                    tiempo_str = f"{horas}h {minutos}m" if minutos > 0 else f"{horas}h"
                else:
                    tiempo_str = f"{minutos}m"
                
                gdf_r = get_geometries(id_p_inc)
                
                if gdf_r is not None and not gdf_r.empty:
                    sector_nombre = str(gdf_r['Sector'].iloc[0]).strip()
                    nombres_cols = get_colonias_del_sector_ordenadas(sector_nombre)
                else:
                    sector_nombre = "Sin Sector"
                    nombres_cols = []

                if sector_nombre not in sectores_agrupados:
                    props_sec = {}
                    if gdf_sec_geo is not None and not gdf_sec_geo.empty:
                        matched = gdf_sec_geo[gdf_sec_geo['Sector'].astype(str).str.strip() == sector_nombre]
                        if not matched.empty:
                            props_sec = matched.iloc[0].to_dict()

                    color_afec, val_afec = calcular_color_sector(props_sec, dic_incidencias_activas)
                    
                    if estatus_inc in ['EN PROCESO', 'PENDIENTE'] and val_afec == 0:
                        val_afec = 100.0
                        color_afec = '#FF0000'

                    sectores_agrupados[sector_nombre] = {
                        'pozo_tiempos': [(id_p_inc, tiempo_str)],
                        'max_segundos': segundos_fuera,
                        'colonias': set(nombres_cols),
                        'color_badge': color_afec,
                        'val_afectacion': val_afec,
                        'tiene_activa': (estatus_inc in ['EN PROCESO', 'PENDIENTE'])
                    }
                else:
                    sec = sectores_agrupados[sector_nombre]
                    sec['pozo_tiempos'].append((id_p_inc, tiempo_str))
                    if segundos_fuera > sec['max_segundos']:
                        sec['max_segundos'] = segundos_fuera
                    sec['colonias'].update(nombres_cols)
                    if estatus_inc in ['EN PROCESO', 'PENDIENTE']:
                        sec['tiene_activa'] = True
                        if sec['val_afectacion'] == 0:
                            sec['val_afectacion'] = 100.0
                            sec['color_badge'] = '#FF0000'

            sectores_ordenados = sorted(sectores_agrupados.items(), key=lambda x: x[1]['max_segundos'], reverse=True)

            with st.container(height=780, border=False):
                tarjetas_renderizadas = 0
                if sectores_ordenados:
                    for sec_name, sec_data in sectores_ordenados:
                        # Usamos get_colonias_del_sector_ordenadas para asegurar orden alfabético estricto
                        lista_cols_validas = get_colonias_del_sector_ordenadas(sec_name)
                        if not lista_cols_validas:
                            lista_cols_validas = sorted([c for c in sec_data['colonias'] if c])
                        
                        if not lista_cols_validas:
                            continue

                        if filtrar_por_colonia:
                            coincide = any(filtrar_por_colonia in col.upper() for col in lista_cols_validas)
                            if not coincide:
                                continue

                        tarjetas_renderizadas += 1
                        
                        desglose_pozos = []
                        for p_id, t_str in sec_data['pozo_tiempos']:
                            desglose_pozos.append(f"{p_id}: <b style='color:#ffff00;'>{t_str}</b>")
                        
                        tiempos_str = " | ".join(desglose_pozos)
                        colonias_str = ", ".join(lista_cols_validas)
                        
                        pct_val = int(sec_data['val_afectacion']) if sec_data['val_afectacion'] > 0 else 0
                        
                        if sec_data.get('tiene_activa', False):
                            if pct_val == 0:
                                pct_val = 100
                            pct_str = f"{pct_val}% AFECTACIÓN"
                            if pct_val >= 76:
                                bg_badge = "#FF0000"
                            elif pct_val >= 51:
                                bg_badge = "#FFFF00"
                            elif pct_val >= 31:
                                bg_badge = "#FFA500"
                            else:
                                bg_badge = "#69ADDD"
                        else:
                            if pct_val > 0:
                                pct_str = f"{pct_val}% AFECTACIÓN"
                                if pct_val >= 76:
                                    bg_badge = "#FF0000"
                                elif pct_val >= 51:
                                    bg_badge = "#FFFF00"
                                elif pct_val >= 31:
                                    bg_badge = "#FFA500"
                                else:
                                    bg_badge = "#69ADDD"
                            else:
                                pct_str = "EN RECUPERACIÓN"
                                bg_badge = "#8E44AD"

                        if bg_badge == "#8E44AD":
                            text_color = "#FFFFFF"
                        else:
                            text_color = "#000000"

                        st.markdown(f"""
                            <div class="hud-card">
                                <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px;">
                                    <span style="color: #ffffff; font-weight: bold; font-size: 12px;">Sector: <b style="color: #00d4ff;">{sec_name}</b> &nbsp;&nbsp;|&nbsp;&nbsp; Fuera de op: {tiempos_str}</span>
                                    <span style="background-color: {bg_badge}; color: {text_color}; font-size: 11px; font-weight: 800; padding: 3px 8px; border-radius: 5px; white-space: nowrap; letter-spacing: 0.5px; box-shadow: 0 2px 4px rgba(0,0,0,0.3);">{pct_str}</span>
                                </div>
                                <div style="font-size: 11px; color: #a0aec0;">
                                    <div style="margin-top: 2px;"><b>COLONIAS:</b></div>
                                    <div class="colonias-box-hud">{colonias_str}</div>
                                </div>
                            </div>
                        """, unsafe_allow_html=True)
                    
                    if tarjetas_renderizadas == 0:
                        if filtrar_por_colonia:
                            st.warning(f"No hay incidencias activas ni recientes para '{colonia_seleccionada}'.")
                        else:
                            st.info("No hay sectores con colonias registradas afectadas actualmente.")
                else:
                    st.info("No hay sectores con incidencias activas.")

        # ==============================================================================
        # COLUMNA DERECHA: INDICADORES SUPERIORES Y LISTADO DE ACTIVAS
        # ==============================================================================
        with col_panel_der:
            st.markdown('<h3 style="color:white; font-size: 20px; font-weight:bold; margin-bottom:10px;">📋 Incidencias Activas y del día</h3>', unsafe_allow_html=True)
            
            total_en_proceso = len(df_actual[df_actual['ESTATUS'].str.upper() == 'EN PROCESO'])
            total_pendientes = len(df_actual[df_actual['ESTATUS'].str.upper() == 'PENDIENTE'])
            total_cerradas_hoy = len(df_actual[df_actual['ESTATUS'].str.upper() == 'CERRADA'])
            total_activas_y_dia = len(df_actual)

            m1, m2, m3, m4 = st.columns(4)
            with m1:
                st.markdown(f'<div style="background-color: #111418; border: 1px solid #d4ac0d; border-radius: 8px; padding: 10px; text-align: center;"><div style="font-size: 10px; font-weight: bold; color: #f1c40f;">EN PROCESO</div><div style="font-size: 20px; font-weight: bold; color: white;">{total_en_proceso}</div></div>', unsafe_allow_html=True)
            with m2:
                st.markdown(f'<div style="background-color: #111418; border: 1px solid #c0392b; border-radius: 8px; padding: 10px; text-align: center;"><div style="font-size: 10px; font-weight: bold; color: #e74c3c;">PENDIENTES</div><div style="font-size: 20px; font-weight: bold; color: white;">{total_pendientes}</div></div>', unsafe_allow_html=True)
            with m3:
                st.markdown(f'<div style="background-color: #111418; border: 1px solid #196f3d; border-radius: 8px; padding: 10px; text-align: center;"><div style="font-size: 10px; font-weight: bold; color: #2ecc71;">CERRADAS</div><div style="font-size: 20px; font-weight: bold; color: white;">{total_cerradas_hoy}</div></div>', unsafe_allow_html=True)
            with m4:
                st.markdown(f'<div style="background-color: #111418; border: 1px solid #2e4053; border-radius: 8px; padding: 10px; text-align: center;"><div style="font-size: 10px; font-weight: bold; color: #bdc3c7;">TOTAL ACTIVAS</div><div style="font-size: 20px; font-weight: bold; color: white;">{total_activas_y_dia}</div></div>', unsafe_allow_html=True)

            st.markdown('<div style="margin-top: 15px;"></div>', unsafe_allow_html=True)

            for index, row in df_actual.iterrows():
                estatus = str(row.get('ESTATUS', 'N/A')).upper()
                diag = str(row.get('DIAGNOSTICO_FALLA', 'N/A'))
                inicio_raw = pd.to_datetime(row.get('FECHA_HORA_INICIO')).tz_localize(None).tz_localize(tz_mx)
                fin_raw = row.get('FECHA_HORA_FIN', None)
                
                inicio_str = inicio_raw.strftime('%H:%M %d de %B de %Y')
                
                if pd.notnull(fin_raw):
                    fin_dt = pd.to_datetime(fin_raw).tz_localize(None).tz_localize(tz_mx)
                    fin_str = fin_dt.strftime('%H:%M %d de %B de %Y')
                    delta = fin_dt - inicio_raw
                else:
                    fin_str = "Activa (Sin cierre)"
                    delta = ahora_mx - inicio_raw
                    
                duracion_str = f"{delta.days}d {delta.seconds//3600}h {(delta.seconds//60)%60}m"
                ind = "🟢" if estatus == 'CERRADA' else ("🔴" if estatus == 'PENDIENTE' else "🟡")
                
                titulo = f"{ind}  **Sitio: {row.get('NUM_POZO', 'N/A')}** | ⏱️ Inicio: {inicio_str} | 🏁 Cierre: {fin_str} | ⚠️ Falla: {diag} | ⏳ Duración: {duracion_str} | 🛠️ Estado: {estatus}"
                
                with st.expander(titulo):
                    renderizar_bloque_incidencia(row, index, "act")

        # ==============================================================================
        # SECCIÓN INFERIOR A ANCHO COMPLETO: HISTORIAL Y FILTROS EN UNA SOLA HILERA DE 4
        # ==============================================================================
        st.markdown("---")
        
        df_historial['FECHA_HORA_INICIO'] = pd.to_datetime(df_historial['FECHA_HORA_INICIO'])
        df_historial['FECHA_HORA_FIN'] = pd.to_datetime(df_historial['FECHA_HORA_FIN'], errors='coerce')
        df_historial['MES_AÑO'] = df_historial['FECHA_HORA_INICIO'].dt.strftime('%B %Y').str.capitalize()
        df_historial['PERIODO'] = df_historial['FECHA_HORA_INICIO'].dt.to_period('M')
        
        periodos_hist = sorted(df_historial['PERIODO'].unique(), reverse=True)
        meses = [p.strftime('%B %Y').capitalize() for p in periodos_hist]
        
        if meses:
            mes_actual = datetime.now().strftime('%B %Y').capitalize()
            default_index = meses.index(mes_actual) if mes_actual in meses else 0
            
            col_f1, col_f2, col_f3, col_f4 = st.columns(4, gap="medium")
            
            with col_f1:
                mes_sel = st.selectbox("Seleccionar mes:", meses, index=default_index, key="select_mes_historial")
            
            with col_f2:
                todas_cols_hist = ["Todas las colonias"] + get_todas_las_colonias_diccionario()
                colonia_sel = st.selectbox("Filtrar por colonia:", todas_cols_hist, key="select_colonia_historial")

            with col_f3:
                lista_pozos_global = sorted([str(p).strip().upper() for p in df_historial['NUM_POZO'].dropna().unique() if str(p).strip()])
                opciones_pozos_hist = ["Todos los pozos"] + lista_pozos_global
                pozo_hist_sel = st.selectbox("Filtrar por Pozo:", opciones_pozos_hist, key="select_pozo_historial")

            if pozo_hist_sel != "Todos los pozos":
                datos_trabajo = df_historial[df_historial['NUM_POZO'].astype(str).str.strip().str.upper() == pozo_hist_sel].copy()
                modo_pozo_activo = True
            else:
                datos_trabajo = df_historial[df_historial['MES_AÑO'] == mes_sel].copy()
                modo_pozo_activo = False

            if colonia_sel != "Todas las colonias":
                pozos_validos_col = []
                for _, rh in datos_trabajo.iterrows():
                    jp = normalizar_id(rh['NUM_POZO'])
                    gdf_th = get_geometries(jp)
                    if gdf_th is not None and not gdf_th.empty and 'Col_atl' in gdf_th.columns:
                        cols_h = [str(c).strip().upper() for c in gdf_th['Col_atl'].dropna().unique()]
                        if any(colonia_sel.strip().upper() in ch for ch in cols_h):
                            pozos_validos_col.append(jp)
                datos_trabajo = datos_trabajo[datos_trabajo['NUM_POZO'].astype(str).str.strip().str.upper().isin(pozos_validos_col)]

            total_registros_calc = len(datos_trabajo)

            with col_f4:
                if modo_pozo_activo:
                    st.markdown(f"<div style='background-color: rgba(0,212,255,0.1); border: 1px solid #00d4ff; padding: 6px; border-radius: 4px; text-align: center; color: #00d4ff; font-size: 11px; margin-top: 24px; font-weight: bold;'>Modo global pozo (Sin paginación)</div>", unsafe_allow_html=True)
                    pagina_actual = 1
                else:
                    tamanio_pagina = 10
                    total_paginas = max(1, (total_registros_calc + tamanio_pagina - 1) // tamanio_pagina)
                    if total_paginas > 1:
                        pagina_actual = st.number_input(f"Página (Total: {total_registros_calc})", min_value=1, max_value=total_paginas, step=1, key="num_pagina_historial")
                    else:
                        st.markdown(f"<div style='font-size:11px; color:#8fa4c0; margin-top: 28px;'>Registros en mes: <b>{total_registros_calc}</b></div>", unsafe_allow_html=True)
                        pagina_actual = 1

            st.markdown(f"""
                <style>
                .historial-header-container {{
                    background: linear-gradient(90deg, rgba(13, 27, 42, 0.9) 0%, rgba(6, 14, 24, 0.4) 100%);
                    border-left: 4px solid #00d4ff;
                    padding: 10px 15px;
                    border-radius: 6px;
                    margin-top: 15px;
                    margin-bottom: 15px;
                    display: flex;
                    justify-content: space-between;
                    align-items: center;
                }}
                [data-testid="stDataFrame"] {{
                    border: 1px solid #1f3a5f !important;
                    border-radius: 8px !important;
                    box-shadow: 0 4px 15px rgba(0,0,0,0.4);
                }}
                </style>
                <div class="historial-header-container">
                    <div>
                        <h3 style="color:white; font-size: 20px; font-weight:bold; margin: 0; letter-spacing: 0.5px;">📜 Historial de Incidencias Cerradas</h3>
                        <p style="color:#8fa4c0; font-size: 11px; margin: 2px 0 0 0;">Registro detallado y consulta de eventos operativos finalizados</p>
                    </div>
                    <div style="background-color: rgba(0, 212, 255, 0.1); border: 1px solid #00d4ff; padding: 4px 12px; border-radius: 20px; color: #00d4ff; font-size: 12px; font-weight: bold; white-space: nowrap;">
                        Registros Totales: {total_registros_calc}
                    </div>
                </div>
            """, unsafe_allow_html=True)

            if modo_pozo_activo:
                datos_pagina = datos_trabajo.copy()
            else:
                tamanio_pagina = 10
                total_paginas = max(1, (total_registros_calc + tamanio_pagina - 1) // tamanio_pagina)
                inicio_idx = (pagina_actual - 1) * tamanio_pagina
                fin_idx = min(inicio_idx + tamanio_pagina, total_registros_calc)
                datos_pagina = datos_trabajo.iloc[inicio_idx:fin_idx].copy()

            # ==============================================================================
            # FILA 1 DE GRÁFICOS: TOP TIPOS DE FALLA Y TOP 5 PEORES SECTORES
            # ==============================================================================
            st.markdown('<div style="margin-top: 20px;"></div>', unsafe_allow_html=True)
            col_g1, col_g2 = st.columns(2, gap="medium")

            with col_g1:
                with st.container(border=True):
                    st.markdown(f"""
                        <div style="color: white; font-weight: bold; font-size: 15px; margin-bottom: 10px; display: flex; align-items: center; gap: 8px;">
                            <span>🔺</span> Top Tipos de Falla
                        </div>
                    """, unsafe_allow_html=True)

                    if not datos_trabajo.empty and 'DIAGNOSTICO_FALLA' in datos_trabajo.columns:
                        df_tipos_temp = datos_trabajo.copy()
                        df_tipos_temp['DIAGNOSTICO_FALLA'] = df_tipos_temp['DIAGNOSTICO_FALLA'].fillna('N/A').astype(str).str.strip().str.upper()
                        
                        fallas_a_agrupar = ['ALTA DEMANDA', 'EMBOBINADO ABIERTO', 'BOMBA DAÑADA', 'EQUIPO ATERRIZADO', 'DESGASTE MECANICO']
                        df_tipos_temp['DIAGNOSTICO_FALLA'] = df_tipos_temp['DIAGNOSTICO_FALLA'].apply(
                            lambda x: 'EQUIPO DE BOMBEO DAÑADO' if x in fallas_a_agrupar else x
                        )
                        
                        df_tipos_mes = df_tipos_temp['DIAGNOSTICO_FALLA'].value_counts().reset_index()
                        df_tipos_mes.columns = ['Tipo', 'Cantidad']
                        df_tipos_mes = df_tipos_mes.head(5)
                    else:
                        df_tipos_mes = pd.DataFrame({'Tipo': ['Sin datos'], 'Cantidad': [0]})

                    base_tipos = alt.Chart(df_tipos_mes).encode(
                        x=alt.X('Tipo:N', sort='-y', title=None, axis=alt.Axis(labelAngle=-25, labelColor='white', labelLimit=180)),
                        y=alt.Y('Cantidad:Q', title=None, axis=alt.Axis(gridColor='#1f3a5f', labelColor='white'))
                    )
                    bars_tipos = base_tipos.mark_bar(cornerRadiusTopLeft=6, cornerRadiusTopRight=6, color='#00d4ff')
                    text_tipos = base_tipos.mark_text(align='center', baseline='bottom', dy=-4, color='white', fontSize=11).encode(text='Cantidad:Q')
                    
                    chart_tipos_mes = (bars_tipos + text_tipos).properties(height=220).configure_view(stroke=None).configure(background='transparent')

                    st.altair_chart(chart_tipos_mes, use_container_width=True)

            with col_g2:
                with st.container(border=True):
                    st.markdown(f"""
                        <div style="color: white; font-weight: bold; font-size: 15px; margin-bottom: 10px; display: flex; align-items: center; gap: 8px;">
                            <span>📊</span> Top 5 PEORES Sectores con Incidencias
                        </div>
                    """, unsafe_allow_html=True)

                    sectores_mes_conteo = {}
                    for _, r_h in datos_trabajo.iterrows():
                        id_ph = normalizar_id(r_h.get('NUM_POZO'))
                        gdf_hm = get_geometries(id_ph)
                        if gdf_hm is not None and not gdf_hm.empty and 'Sector' in gdf_hm.columns:
                            sec_val = str(gdf_hm['Sector'].iloc[0]).strip()
                            if sec_val and sec_val.upper() not in ['SIN SECTOR', 'NAN', 'N/A', 'NONE']:
                                sectores_mes_conteo[sec_val] = sectores_mes_conteo.get(sec_val, 0) + 1

                    if sectores_mes_conteo:
                        df_sectores_mes = pd.DataFrame(list(sectores_mes_conteo.items()), columns=['Sector', 'Total'])
                        df_sectores_mes = df_sectores_mes.sort_values(by='Total', ascending=False).head(5)
                    else:
                        df_sectores_mes = pd.DataFrame({'Sector': ['Sin datos'], 'Total': [0]})
                    
                    fig_treemap = px.treemap(
                        df_sectores_mes,
                        path=['Sector'],
                        values='Total',
                        color='Sector',
                        color_discrete_map={
                            'COBANO': '#FF4B4B',
                            'JESUS TERAN': '#2ECC71',
                            'DC18': '#F1C40F',
                            'DO16-DO18': '#00d4ff',
                            'DS02B': '#9B59B6'
                        }
                    )

                    fig_treemap.update_layout(
                        margin=dict(t=10, l=10, r=10, b=10),
                        paper_bgcolor='rgba(0,0,0,0)',
                        plot_bgcolor='rgba(0,0,0,0)',
                        font=dict(color='white', family='sans-serif'),
                        height=220
                    )

                    fig_treemap.update_traces(
                        marker=dict(line=dict(width=2, color='#0b1a29')),
                        textfont=dict(size=14, color='white')
                    )

                    st.plotly_chart(fig_treemap, use_container_width=True)

            # ==============================================================================
            # FILA 2 DE GRÁFICOS: MAPA DE CALOR 2026 + TENDENCIA
            # ==============================================================================
            st.markdown('<div style="margin-top: 15px;"></div>', unsafe_allow_html=True)
            col_g3, col_g4 = st.columns(2, gap="medium")

            with col_g3:
                with st.container(border=True):
                    st.markdown("""
                        <div style="color: white; font-weight: bold; font-size: 15px; margin-bottom: 10px; display: flex; align-items: center; gap: 8px;">
                            <span>🔥</span> Mapa de calor 2026
                        </div>
                    """, unsafe_allow_html=True)

                    df_2026_calor = df_historial[df_historial['FECHA_HORA_INICIO'].dt.year == 2026].copy()

                    if not df_2026_calor.empty and 'NUM_POZO' in df_2026_calor.columns:
                        df_2026_calor['Pozo'] = df_2026_calor['NUM_POZO'].fillna('N/A').astype(str).str.strip().str.upper()
                        
                        meses_es_corto = {1: 'Ene', 2: 'Feb', 3: 'Mar', 4: 'Abr', 5: 'May', 6: 'Jun', 7: 'Jul', 8: 'Ago', 9: 'Sep', 10: 'Oct', 11: 'Nov', 12: 'Dic'}
                        df_2026_calor['Mes_Num'] = df_2026_calor['FECHA_HORA_INICIO'].dt.month
                        df_2026_calor['Mes'] = df_2026_calor['Mes_Num'].map(meses_es_corto)

                        df_heatmap_data = df_2026_calor.groupby(['Pozo', 'Mes_Num', 'Mes']).size().reset_index(name='Eventos')
                        df_heatmap_data = df_heatmap_data[df_heatmap_data['Eventos'] > 4]

                        pozos_validos = df_heatmap_data['Pozo'].unique().tolist()
                        df_heatmap_data = df_heatmap_data[df_heatmap_data['Pozo'].isin(pozos_validos)]

                        df_totales_anuales = df_heatmap_data.groupby('Pozo')['Eventos'].sum().reset_index(name='Total_Anual')
                        df_totales_anuales = df_totales_anuales.sort_values(by='Total_Anual', ascending=False)
                        orden_pozos = df_totales_anuales['Pozo'].tolist()
                    else:
                        df_heatmap_data = pd.DataFrame(columns=['Pozo', 'Mes_Num', 'Mes', 'Eventos'])
                        orden_pozos = []

                    if not df_heatmap_data.empty:
                        chart_heatmap = alt.Chart(df_heatmap_data).mark_rect(cornerRadius=3, stroke='#0b1a29', strokeWidth=1).encode(
                            x=alt.X('Mes:N', sort=['Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dec'], title=None, axis=alt.Axis(labelAngle=0, labelColor='white')),
                            y=alt.Y('Pozo:N', sort=orden_pozos, title=None, axis=alt.Axis(labelColor='white')),
                            color=alt.Color('Eventos:Q', scale=alt.Scale(range=['#2ecc71', '#f1c40f', '#e74c3c']), legend=alt.Legend(title="Eventos", labelColor='white', titleColor='white')),
                            tooltip=['Pozo', 'Mes', 'Eventos']
                        ).properties(height=280).configure_view(stroke=None).configure(background='transparent')
                    else:
                        chart_heatmap = alt.Chart(pd.DataFrame({'Mensaje': ['No hay registros con más de 4 incidencias por mes']})).mark_text(color='white').encode(text='Mensaje:N').properties(height=280).configure(background='transparent')

                    st.altair_chart(chart_heatmap, use_container_width=True)

            with col_g4:
                with st.container(border=True):
                    st.markdown("""
                        <div style="color: white; font-weight: bold; font-size: 15px; margin-bottom: 10px; display: flex; align-items: center; gap: 8px;">
                            <span>📅</span> Incidencias por Mes - Año en Curso (2026)
                        </div>
                    """, unsafe_allow_html=True)

                    df_2026 = df_historial[df_historial['FECHA_HORA_INICIO'].dt.year == 2026].copy()

                    if not df_2026.empty:
                        nombres_meses_es = {1: 'Enero', 2: 'Febrero', 3: 'Marzo', 4: 'Abril', 5: 'Mayo', 6: 'Junio', 7: 'Julio', 8: 'Agosto', 9: 'Septiembre', 10: 'Octubre', 11: 'Noviembre', 12: 'Diciembre'}
                        df_2026['Mes_Num'] = df_2026['FECHA_HORA_INICIO'].dt.month
                        df_2026['Mes_Nombre'] = df_2026['Mes_Num'].map(nombres_meses_es)
                        
                        df_meses_2026 = df_2026.groupby(['Mes_Num', 'Mes_Nombre']).size().reset_index(name='Cantidad')
                        df_meses_2026 = df_meses_2026.sort_values('Mes_Num')
                    else:
                        df_meses_2026 = pd.DataFrame({'Mes_Nombre': ['Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio', 'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre'], 'Cantidad': [0]*12})

                    base_mensual = alt.Chart(df_meses_2026).encode(
                        x=alt.X('Mes_Nombre:N', sort=None, title=None, axis=alt.Axis(labelAngle=-30, labelColor='white')),
                        y=alt.Y('Cantidad:Q', title=None, axis=alt.Axis(gridColor='#1f3a5f', labelColor='white'))
                    )
                    line_mensual = base_mensual.mark_line(color='#00d4ff', strokeWidth=3)
                    points_mensual = base_mensual.mark_circle(color='#ff4b4b', size=70)
                    text_mensual = base_mensual.mark_text(align='center', baseline='bottom', dy=-8, color='white', fontSize=10).encode(text='Cantidad:Q')

                    chart_mensual = (line_mensual + points_mensual + text_mensual).properties(height=280).configure_view(stroke=None).configure(background='transparent')

                    st.altair_chart(chart_mensual, use_container_width=True)
                    
            # ==============================================================================
            # TABLA DE HISTORIAL DE INCIDENCIAS CERRADAS
            # ==============================================================================
            if datos_pagina.empty:
                st.info("No hay registros para los filtros seleccionados.")
            else:
                df_tabla = pd.DataFrame()
                df_tabla['Sitio'] = datos_pagina.get('NUM_POZO', 'N/A')
                df_tabla['Inicio'] = datos_pagina['FECHA_HORA_INICIO'].dt.strftime('%H:%M %d/%m/%Y')
                df_tabla['Diagnóstico de Falla'] = datos_pagina.get('DIAGNOSTICO_FALLA', 'N/A')
                df_tabla['Cierre'] = datos_pagina['FECHA_HORA_FIN'].dt.strftime('%H:%M %d/%m/%Y')
                
                duraciones = []
                for _, row_t in datos_pagina.iterrows():
                    if pd.notnull(row_t['FECHA_HORA_FIN']):
                        delta = row_t['FECHA_HORA_FIN'] - row_t['FECHA_HORA_INICIO']
                        duraciones.append(f"{delta.days}d {delta.seconds//3600}h {(delta.seconds//60)%60}m")
                    else:
                        duraciones.append("N/A")
                df_tabla['Duración'] = duraciones
                df_tabla['Estatus'] = datos_pagina.get('ESTATUS', 'CERRADA').str.upper()
                df_tabla['Responsable'] = datos_pagina.get('RESPONSABLE', 'N/A')
                
                colonias_por_fila = []
                for _, r_hist in datos_pagina.iterrows():
                    id_p = normalizar_id(r_hist['NUM_POZO'])
                    gdf_h = get_geometries(id_p)
                    if gdf_h is not None and not gdf_h.empty and 'Col_atl' in gdf_h.columns:
                        cols_unicas = sorted(gdf_h['Col_atl'].dropna().unique().tolist())
                        colonias_por_fila.append(", ".join(map(str, cols_unicas)))
                    else:
                        colonias_por_fila.append("")
                
                df_tabla['Colonias Afectadas'] = colonias_por_fila
                
                st.dataframe(df_tabla.reset_index(drop=True), use_container_width=True, hide_index=True)
                    
# ==============================================================================
# PESTAÑA 3: MIAA TANQUES (INTEGRACIÓN NATIVA Y COMPLETA)
# ==============================================================================
elif tab_activa == "tanques":
    st.markdown('<div class="titulo-superior">SEGUIMIENTO Y MONITOREO A TANQUES PRINCIPALES </div>', unsafe_allow_html=True)
    import numpy as np
    import pandas as pd
    import plotly.graph_objects as go
    from html import escape

    TIMEZONE = "America/Mexico_City"
    DEFAULT_LOAD_DAYS = 7  # Optimizado para carga rápida
    MAX_AGE_MINUTES = 120
    EXPECTED_INTERVAL_MINUTES = 5
    MIN_COMMUNICATION_PCT = 5
    CATEGORY_COLUMN = "Distrito"

    # Estilos CSS específicos del tablero de tanques
    st.markdown(
        """
        <style>
        @keyframes tqPulseIcon {
            0%, 100% { transform: scale(1); opacity: 0.95; }
            50% { transform: scale(1.12); opacity: 1; }
        }
        @keyframes tqAlertBlink {
            0%, 100% { transform: translateY(0px) scale(1); opacity: 1; }
            50% { transform: translateY(-1.5px) scale(1.14); opacity: 0.55; }
        }
        @keyframes tqWaveSignal {
            0%, 100% { transform: scale(1); filter: drop-shadow(0 0 2px rgba(0, 229, 255, 0.45)); }
            50% { transform: scale(1.10); filter: drop-shadow(0 0 6px rgba(0, 229, 255, 0.85)); }
        }
        @keyframes tqFloatLevel {
            0%, 100% { transform: translateY(1px); }
            50% { transform: translateY(-2px); }
        }
        .tq-kpi-card {
            background: linear-gradient(160deg, rgba(10, 22, 36, 0.96) 0%, rgba(5, 11, 20, 0.98) 100%);
            border: 1px solid rgba(0, 212, 255, 0.24);
            border-top: 2px solid rgba(0, 229, 255, 0.55);
            border-radius: 12px;
            padding: 11px 13px;
            box-shadow: 0 8px 20px rgba(0, 0, 0, 0.45), inset 0 1px 0 rgba(255, 255, 255, 0.04);
            transition: transform 0.2s ease, border-color 0.2s ease, box-shadow 0.2s ease;
        }
        .tq-kpi-card:hover {
            transform: translateY(-2px);
            border-color: rgba(0, 229, 255, 0.65);
            box-shadow: 0 10px 24px rgba(0, 0, 0, 0.6), 0 0 12px rgba(0, 229, 255, 0.16);
        }
        .tq-kpi-top {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 8px;
            margin-bottom: 4px;
        }
        .tq-eyebrow {
            color: #8fa9c2;
            letter-spacing: .12em;
            font-size: .64rem;
            font-weight: 700;
            text-transform: uppercase;
            line-height: 1.2;
        }
        .tq-kpi-icon-wrap {
            width: 26px;
            height: 26px;
            border-radius: 8px;
            background: rgba(0, 212, 255, 0.1);
            border: 1px solid rgba(0, 229, 255, 0.28);
            display: inline-flex;
            align-items: center;
            justify-content: center;
            flex-shrink: 0;
            color: #00e5ff;
        }
        .tq-anim-pulse { animation: tqPulseIcon 2.2s infinite ease-in-out; }
        .tq-anim-alert { animation: tqAlertBlink 1.1s infinite ease-in-out; color: #ff4d4d; }
        .tq-anim-signal { animation: tqWaveSignal 1.8s infinite ease-in-out; }
        .tq-anim-float { animation: tqFloatLevel 2.0s infinite ease-in-out; }
        .tq-kpi-value {
            color: #f4f9ff;
            font-size: clamp(1.25rem, 1.55vw, 1.85rem);
            font-weight: 750;
            font-variant-numeric: tabular-nums;
            white-space: nowrap;
            margin: 2px 0 4px;
            line-height: 1.15;
            text-shadow: 0 0 14px rgba(0, 212, 255, 0.14);
        }
        .tq-kpi-caption {
            color: #7d99b5;
            font-size: 0.74rem;
            line-height: 1.2;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }
        .tm-card-title { color: #ffffff; font-size: 1.08rem; font-weight: 700; overflow-wrap: anywhere; line-height: 1.2; }
        .tm-card-title b { margin-right: 6px; color: #00d4ff; font-weight: 800; }
        .tm-card-sub { color: #8fa9c2; font-size: 0.78rem; margin: 2px 0 10px; font-variant-numeric: tabular-nums; }
        .tm-hero-row { display: flex; align-items: stretch; gap: 10px; margin: 4px 0 10px; flex-wrap: nowrap; }
        .tm-hero-box {
            min-width: 155px;
            flex: 1.15 1 0;
            background: rgba(11, 22, 34, 0.88);
            border: 1px solid rgba(56, 86, 114, 0.55);
            border-radius: 10px;
            padding: 8px 11px;
            display: flex;
            flex-direction: column;
            justify-content: center;
            gap: 2px;
            font-size: 0.82rem;
            line-height: 1.28;
            color: #c7d8e8;
        }
        .tm-hero-line { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
        .tm-hero-line strong { color: #f0f7ff; font-weight: 700; font-variant-numeric: tabular-nums; }
        .tm-hero-age { color: #8fa9c2; font-size: 0.73rem; margin-top: 2px; font-variant-numeric: tabular-nums; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
        .tm-side-metrics {
            display: grid;
            grid-template-columns: repeat(3, minmax(0, 1fr));
            gap: 6px;
            flex: 1.45 1 0;
            min-width: 0;
        }
        .tm-side-metrics .tm-metric {
            background: rgba(11, 22, 34, 0.82);
            border: 1px solid rgba(56, 86, 114, 0.5);
            border-radius: 9px;
            padding: 7px 8px;
            display: flex;
            flex-direction: column;
            justify-content: space-between;
            min-width: 0;
        }
        .tm-side-metrics .tm-metric span { color: #9ab2c9; font-size: .7rem; line-height: 1.2; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
        .tm-side-metrics .tm-metric strong { color: #f0f7ff; font-size: .84rem; font-weight: 700; font-variant-numeric: tabular-nums; margin-top: 4px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
        </style>
        """,
        unsafe_allow_html=True
    )

    # 1. Funciones auxiliares internas de soporte
    def _number(value: float, unit: str = "", decimals: int = 0) -> str:
        if pd.isna(value):
            return "—"
        return f"{value:,.{decimals}f}{unit}"

    def _obtener_color_tanquesito(porcentaje) -> str:
        if pd.isna(porcentaje):
            return "#ff4d4d"
        try:
            val = float(porcentaje)
        except (TypeError, ValueError):
            return "#ff4d4d"
        val = max(0.0, min(100.0, val))
        if val <= 25.0:
            return "#ff4d4d"
        elif val < 50.0:
            return "#ffd000"
        else:
            return "#38b86b"

    def _render_tanquesito_html(porcentaje) -> str:
        sin_dato = pd.isna(porcentaje)
        if sin_dato:
            val = 0.0
            texto_pct = "—"
        else:
            try:
                val = float(porcentaje)
            except (TypeError, ValueError):
                val = 0.0
            val = max(0.0, min(100.0, val))
            texto_pct = f"{int(round(val))}%"

        color_llenado = _obtener_color_tanquesito(val)
        borde_cian = "#00e5ff"
        glow_cian = "0 0 8px rgba(0, 229, 255, 0.35)"

        return (
            f'<div style="position: relative; width: 58px; height: 74px; flex-shrink: 0; '
            f'display: flex; flex-direction: column; align-items: center;">'
            f'<div style="width: 22px; height: 6px; background: #04111a; '
            f'border: 2.5px solid {borde_cian}; border-bottom: none; border-radius: 5px 5px 0 0; '
            f'box-shadow: {glow_cian};"></div>'
            f'<div style="position: relative; width: 100%; flex: 1; '
            f'background: #04111a; border: 2.5px solid {borde_cian}; border-radius: 11px; '
            f'overflow: hidden; box-shadow: {glow_cian};">'
            f'<div style="position: absolute; left: 0; right: 0; bottom: 0; height: {val:.2f}%; '
            f'background: {color_llenado}; transition: height 0.25s ease;"></div>'
            f'<div style="position: relative; z-index: 2; width: 100%; height: 100%; '
            f'display: flex; align-items: center; justify-content: center; '
            f'color: #ffffff; font-family: sans-serif; font-size: 14px; font-weight: 800; '
            f'text-shadow: 0 1px 3px rgba(0,0,0,0.95), 0 0 5px rgba(0,0,0,0.95);">{escape(texto_pct)}</div>'
            f'</div>'
            f'</div>'
        )

    def _render_kpi_icon_html(icon_key: str, accent_color: str = "#00e5ff", anim_class: str = "tq-anim-pulse") -> str:
        icons = {
            "tanks": (
                f'<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="{accent_color}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">'
                f'<rect x="4" y="5" width="16" height="15" rx="3"/><path d="M9 5V3h6v2"/><path d="M4.5 13h15"/>'
                f'</svg>'
            ),
            "alert": (
                f'<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="{accent_color}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">'
                f'<path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/>'
                f'<line x1="12" y1="9" x2="12" y2="13"/><circle cx="12" cy="17" r="1" fill="{accent_color}"/>'
                f'</svg>'
            ),
            "wifi": (
                f'<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="{accent_color}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">'
                f'<path d="M5 12.55a11 11 0 0 1 14.08 0"/><path d="M8.53 16.11a6 6 0 0 1 6.95 0"/><circle cx="12" cy="19.5" r="1.2" fill="{accent_color}"/>'
                f'</svg>'
            ),
            "capacity": (
                f'<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="{accent_color}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">'
                f'<ellipse cx="12" cy="6" rx="8" ry="3"/><path d="M4 6v12c0 1.66 3.58 3 8 3s8-1.34 8-3V6"/><path d="M4 12c0 1.66 3.58 3 8 3s8-1.34 8-3"/>'
                f'</svg>'
            ),
            "volume": (
                f'<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="{accent_color}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">'
                f'<path d="M12 2.69l5.66 5.66a8 8 0 1 1-11.31 0z"/>'
                f'</svg>'
            ),
            "storage": (
                f'<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="{accent_color}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">'
                f'<path d="M3 15c2.48 0 4.5-1.57 4.5-3.5S5.48 8 3 8"/><rect x="3" y="4" width="18" height="16" rx="3"/><path d="M12 18V9"/><path d="M9 12l3-3 3 3"/>'
                f'</svg>'
            ),
        }
        svg_markup = icons.get(icon_key, icons["tanks"])
        border_style = f"border-color: {accent_color}55; background: {accent_color}18;"
        return (
            f'<div class="tq-kpi-icon-wrap" style="{border_style}">'
            f'<span class="{escape(anim_class)}" style="display: inline-flex; align-items: center; justify-content: center;">{svg_markup}</span>'
            f'</div>'
        )

    def _render_filters(data, key, catalog, available_start=None, available_end=None):
        first = available_start if available_start is not None else data["timestamp"].min()
        last = available_end if available_end is not None else data["timestamp"].max()

        if pd.isna(first) or pd.isna(last):
            first = pd.Timestamp.now(tz=TIMEZONE).tz_localize(None) - pd.Timedelta(days=7)
            last = pd.Timestamp.now(tz=TIMEZONE).tz_localize(None)

        quick_key = f"{key}_quick"
        dates_key = f"{key}_dates"
        periods = {"24 h": 1, "7 días": 7, "30 días": 30}

        state = st.session_state
        state.setdefault(quick_key, "7 días")

        def use_custom_dates():
            state[quick_key] = None

        quick = state[quick_key]
        if quick in periods:
            start = max(first, last - pd.Timedelta(days=periods[quick]))
            state[dates_key] = (start.date(), last.date())
        elif dates_key not in state:
            state[dates_key] = (first.date(), last.date())

        categories = sorted(catalog[CATEGORY_COLUMN].dropna().unique().tolist())
        if not categories:
            categories = ["GENERAL"]
            catalog[CATEGORY_COLUMN] = "GENERAL"

        category_key = f"{key}_category"
        if state.get(category_key) not in categories:
            state[category_key] = categories[0]

        with st.container(border=True):
            date_column, quick_column, category_column = st.columns(
                [2, 2, 4], gap="medium", vertical_alignment="bottom"
            )
            with date_column:
                st.date_input(
                    "Periodo",
                    min_value=first.date(),
                    max_value=last.date(),
                    format="DD/MM/YYYY",
                    key=dates_key,
                    on_change=use_custom_dates,
                )
            with quick_column:
                st.segmented_control(
                    "Acceso rápido",
                    options=list(periods),
                    key=quick_key,
                    width="stretch",
                )
            with category_column:
                st.segmented_control(
                    "Distrito",
                    options=categories,
                    selection_mode="single",
                    required=True,
                    key=category_key,
                    width="stretch",
                )

        dates = state[dates_key]
        if len(dates) != 2:
            return None

        start = pd.Timestamp(dates[0])
        end = pd.Timestamp(dates[1]) + pd.Timedelta(days=1) - pd.Timedelta(seconds=1)
        if pd.notna(last) and dates[1] == last.date():
            end = max(end, last)
        return start, end, state[category_key]

    def _summarize(data, catalog, start, end, max_age_minutes, expected_interval_minutes=5, min_communication_pct=80):
        interval = pd.Timedelta(minutes=expected_interval_minutes)
        expected_readings = int((end - start) // interval)
        if expected_readings < 1:
            expected_readings = 1

        valid = data.loc[data["level_m"].ge(0)]
        latest = valid.groupby("tank_id", sort=False).tail(1).set_index("tank_id")
        statistics = data.groupby("tank_id")["level_m"].agg(min_period="min", max_period="max")

        summary = catalog.join(latest[["timestamp", "level_m"]]).join(statistics)
        usable_geometry = summary["capacity_m3"].gt(0) & summary["max_level_m"].gt(0)

        capacity = summary["capacity_m3"].where(usable_geometry)
        max_level = summary["max_level_m"].where(usable_geometry)
        area_m2 = capacity / max_level

        summary["volume_m3"] = area_m2 * summary["level_m"]
        summary["storage_pct"] = 100 * summary["volume_m3"] / capacity

        coverage_end = start + expected_readings * interval
        received = data.loc[
            data["timestamp"].ge(start) & data["timestamp"].lt(coverage_end) & data["level_m"].notna(),
            ["tank_id", "timestamp"],
        ].copy()

        if not received.empty:
            received["interval_id"] = (received["timestamp"] - start) // interval
            received_counts = received.groupby("tank_id")["interval_id"].nunique()
        else:
            received_counts = pd.Series(dtype=int)

        summary["expected_readings"] = expected_readings
        summary["received_readings"] = received_counts.reindex(summary.index, fill_value=0).astype(int)
        summary["communication_pct"] = 100 * summary["received_readings"] / summary["expected_readings"]
        summary["communication_ok"] = summary["communication_pct"].ge(min_communication_pct)

        return summary

    def _render_summary(summary, end):
        available = summary.loc[summary["volume_m3"].notna() & summary["capacity_m3"].gt(0)]
        capacity = available["capacity_m3"].sum(min_count=1)
        volume = available["volume_m3"].sum(min_count=1)
        percent = 100 * volume / capacity if capacity > 0 else np.nan

        insufficient_count = int((~summary["communication_ok"]).sum())
        communicating = summary.loc[summary["communication_ok"]]
        expected_total = communicating["expected_readings"].sum()
        communication_pct = (
            100 * communicating["received_readings"].sum() / expected_total
            if expected_total > 0
            else np.nan
        )

        color_alerta = "#ff4d4d" if insufficient_count > 0 else "#38b86b"
        anim_alerta = "tq-anim-alert" if insufficient_count > 0 else "tq-anim-pulse"
        color_pct = _obtener_color_tanquesito(percent) if pd.notna(percent) else "#00e5ff"

        kpis = [
            ("TANQUES TOTALES", str(len(summary)), "Registrados", "tanks", "#00e5ff", "tq-anim-pulse", "#f4f9ff"),
            ("COMUNICACIÓN <5%", str(insufficient_count), "Sin reporte activo", "alert", color_alerta, anim_alerta, color_alerta),
            ("% COMUNICACIÓN", _number(communication_pct, " %", 1), "Promedio global", "wifi", "#00e5ff", "tq-anim-signal", "#f4f9ff"),
            ("CAPACIDAD REGULACIÓN", _number(capacity, " m³"), "Capacidad instalada", "capacity", "#63b9df", "tq-anim-pulse", "#f4f9ff"),
            ("VOLUMEN REGULACIÓN", _number(volume, " m³"), "Volumen actual", "volume", "#00e5ff", "tq-anim-float", "#f4f9ff"),
            ("% ALMACENAMIENTO", _number(percent, " %", 1), "Nivel de reserva", "storage", color_pct, "tq-anim-float", color_pct),
        ]

        cols = st.columns(6)
        for col, (title, value, caption, icon_key, icon_color, anim_cls, val_color) in zip(cols, kpis):
            with col:
                icon_html = _render_kpi_icon_html(icon_key, icon_color, anim_cls)
                card_html = (
                    f'<div class="tq-kpi-card" style="border-top-color: {icon_color}88;">'
                    f'<div class="tq-kpi-top">'
                    f'<div class="tq-eyebrow">{escape(title)}</div>'
                    f'{icon_html}'
                    f'</div>'
                    f'<div class="tq-kpi-value" style="color: {val_color};">{escape(value)}</div>'
                    f'<div class="tq-kpi-caption">{escape(caption)}</div>'
                    f'</div>'
                )
                st.markdown(card_html, unsafe_allow_html=True)

        st.caption(f"Corte de información: {end:%d/%m/%Y %H:%M}")

    def _build_level_chart(level_data, tank_info, start, end, gap_minutes=60):
        df_plot = level_data.dropna(subset=["timestamp", "level_m"]).sort_values("timestamp").copy()
        fig = go.Figure()

        if not df_plot.empty:
            breaks = (
                df_plot["timestamp"].diff().gt(pd.Timedelta(minutes=gap_minutes))
                | df_plot["level_m"].shift().isna()
            )
            filas = []
            for idx, row in df_plot.iterrows():
                if idx != df_plot.index[0] and bool(breaks.loc[idx]):
                    filas.append({
                        "timestamp": row["timestamp"] - pd.Timedelta(seconds=1),
                        "level_m": np.nan,
                    })
                filas.append({
                    "timestamp": row["timestamp"],
                    "level_m": float(row["level_m"]),
                })

            df_merged = pd.DataFrame(filas)
            fig.add_trace(
                go.Scatter(
                    x=df_merged["timestamp"],
                    y=df_merged["level_m"],
                    mode="lines+markers",
                    line={"color": "#00d4ff", "width": 1.6},
                    marker={"color": "#45e3ff", "size": 3.5, "symbol": "circle", "opacity": 0.85},
                    fill="tozeroy",
                    fillcolor="rgba(0, 212, 255, 0.24)",
                    name="Nivel TQ",
                    connectgaps=False,
                    hovertemplate="<b>%{y:.2f} m</b><extra></extra>",
                )
            )

        max_lvl = pd.to_numeric(tank_info.get("max_level_m"), errors="coerce")
        if pd.notna(max_lvl):
            fig.add_hline(
                y=float(max_lvl),
                line_color="#ffd18a",
                line_dash="dash",
                line_width=1.2,
            )

        fig.update_layout(
            yaxis_title="Niv/Tq",
            template="plotly_dark",
            height=220,
            margin={"l": 46, "r": 10, "t": 8, "b": 25},
            plot_bgcolor="rgba(0,0,0,0)",
            paper_bgcolor="rgba(0,0,0,0)",
            font={"color": "#e4edf7", "size": 11},
            showlegend=False,
            hovermode="x unified",
            hoverlabel={
                "bgcolor": "rgba(6, 12, 20, 0.95)",
                "bordercolor": "rgba(0, 229, 255, 0.5)",
                "font": {"color": "#f0f7ff", "size": 11},
            },
        )
        fig.update_xaxes(
            range=[start, end],
            gridcolor="rgba(35, 55, 74, 0.6)",
            zerolinecolor="rgba(35, 55, 74, 0.6)",
            showspikes=True,
            spikemode="across",
            spikesnap="cursor",
            spikedash="dot",
            spikecolor="rgba(0, 229, 255, 0.45)",
            spikethickness=1,
        )
        fig.update_yaxes(
            gridcolor="rgba(35, 55, 74, 0.6)",
            zerolinecolor="rgba(35, 55, 74, 0.6)",
            showspikes=False,
        )
        return fig

    def _render_tank(data, tank, start, end, gap_minutes, key):
        nombre_tq_raw = str(tank.get("Nombre_tq") or tank.get("name") or "").strip()
        tank_id = str(tank.name).strip()

        if nombre_tq_raw.startswith(tank_id):
            nombre_texto = nombre_tq_raw[len(tank_id) :].lstrip(" -")
        else:
            nombre_texto = nombre_tq_raw

        if not nombre_texto:
            nombre_texto = nombre_tq_raw

        timestamp = tank["timestamp"]
        if pd.notna(timestamp):
            ts_dt = pd.Timestamp(timestamp)
            lectura_txt = ts_dt.strftime("%d/%m %H:%M")
            elapsed_minutes = max(0, int((end - ts_dt).total_seconds() / 60 + 0.5))
            days, rem = divmod(elapsed_minutes, 1440)
            hours, minutes = divmod(rem, 60)
            parts = []
            if days: parts.append(f"{days}d")
            if hours: parts.append(f"{hours}h")
            if minutes or not parts: parts.append(f"{minutes}m")
            elapsed_text = " ".join(parts)
        else:
            lectura_txt = "Sin lectura"
            elapsed_text = "Sin datos"

        tanquesito_html = _render_tanquesito_html(tank.get("storage_pct"))
        color_estado = _obtener_color_tanquesito(tank.get("storage_pct"))

        nivel_actual_txt = escape(_number(tank.get("level_m"), " m", 2))
        nivel_max_txt = escape(_number(tank.get("max_level_m"), " m", 2))
        volumen_txt = escape(_number(tank.get("volume_m3"), " m³", 1))
        max_per_txt = escape(_number(tank.get("max_period"), " m", 2))
        min_per_txt = escape(_number(tank.get("min_period"), " m", 2))
        com_pct_txt = escape(_number(tank.get("communication_pct"), " %", 1))

        card_top_html = (
            f'<div class="tm-card-title"><b>{escape(tank_id)}</b> {escape(nombre_texto)}</div>'
            f'<div class="tm-card-sub">Lectura: {escape(lectura_txt)}</div>'
            f'<div class="tm-hero-row">'
            f'{tanquesito_html}'
            f'<div class="tm-hero-box">'
            f'<div class="tm-hero-line">Nivel actual: <strong style="color: {color_estado};">{nivel_actual_txt}</strong></div>'
            f'<div class="tm-hero-line">Nivel máx.: <strong>{nivel_max_txt}</strong></div>'
            f'<div class="tm-hero-line">Volumen: <strong>{volumen_txt}</strong></div>'
            f'<div class="tm-hero-age">Antigüedad de lectura: {escape(elapsed_text)}</div>'
            f'</div>'
            f'<div class="tm-side-metrics">'
            f'<div class="tm-metric"><span>Máx. per.</span><strong>{max_per_txt}</strong></div>'
            f'<div class="tm-metric"><span>Mín. per.</span><strong>{min_per_txt}</strong></div>'
            f'<div class="tm-metric"><span>% Com.</span><strong>{com_pct_txt}</strong></div>'
            f'</div>'
            f'</div>'
        )
        st.markdown(card_top_html, unsafe_allow_html=True)

        if data["level_m"].notna().any():
            figure = _build_level_chart(data, tank, start, end, gap_minutes)
            st.plotly_chart(figure, use_container_width=True, theme=None, key=key, config={"displaylogo": False, "displayModeBar": "hover"})
        else:
            st.info("Sin niveles disponibles.")

    # 2. Capa de datos optimizada utilizando tus motores existentes
    @st.cache_data(ttl=60, show_spinner=False)
    def _cargar_datos_tanques_nativo(start_ts_ms, end_ts_ms):
        engine_telemetria = get_mysql_telemetria_engine()
        engine_scada = get_mysql_scada_engine()
        
        if not engine_telemetria or not engine_scada:
            return pd.DataFrame(), pd.DataFrame()

        try:
            df = pd.read_sql("SELECT * FROM Diccionario_de_tanques", engine_telemetria)
            df_selected = df.copy()
            df_selected["nivel_tanque"] = df_selected["nivel_tanque"].astype("string").str.strip()
            df_selected["Nombre_tq"] = df_selected["Nombre_tq"].astype("string").str.strip()

            df_full_tanks = pd.read_sql("SELECT ID_tanque, Sector, Distrito, Tipo, Vol_util FROM TANQUES", engine_telemetria)

            tanks = df_selected[["TQ", "Nombre_tq", "Nivel_max"]].merge(
                df_full_tanks, left_on="TQ", right_on="ID_tanque", how="left"
            ).rename(columns={
                "TQ": "tank_id",
                "Nivel_max": "max_level_m",
                "Vol_util": "capacity_m3",
            }).assign(name=lambda d: d["Nombre_tq"]).drop(columns=["ID_tanque"], errors="ignore")

            tanks["max_level_m"] = pd.to_numeric(tanks["max_level_m"], errors="coerce")
            tanks["capacity_m3"] = pd.to_numeric(tanks["capacity_m3"], errors="coerce")

            tank_tags = df_selected.set_index("TQ")["nivel_tanque"].to_dict()
            tags_list = [t for t in tank_tags.values() if t and t != "N/A"]

            if not tags_list:
                return pd.DataFrame(columns=["timestamp", "tank_id", "level_m"]), tanks

            tags_string = "','".join(tags_list)
            tag_to_tank = {v: k for k, v in tank_tags.items()}

            query_hist = f"""
                SELECT h.TIME AS raw_time, t.NAME AS tag_name, h.VALUE AS level_m
                FROM vfitagnumhistory h
                JOIN VfiTagRef t ON h.GATEID = t.GATEID
                WHERE t.NAME IN ('{tags_string}')
                  AND h.TIME >= {start_ts_ms}
                  AND h.TIME <= {end_ts_ms}
                ORDER BY h.TIME ASC;
            """
            df_readings = pd.read_sql(query_hist, engine_scada)

            if df_readings.empty:
                return pd.DataFrame(columns=["timestamp", "tank_id", "level_m"]), tanks

            ts_utc = pd.to_datetime(df_readings["raw_time"], unit="ms", utc=True, errors="coerce")
            df_readings["timestamp"] = ts_utc.dt.tz_convert(TIMEZONE).dt.tz_localize(None)
            df_readings["tank_id"] = df_readings["tag_name"].map(tag_to_tank)

            return df_readings[["timestamp", "tank_id", "level_m"]].dropna(subset=["tank_id"]), tanks
        except Exception as e:
            st.error(f"Error al consultar la base de datos de tanques: {e}")
            return pd.DataFrame(), pd.DataFrame()

    # 3. Fragmento principal aislado para renderizado fluido
    @st.fragment
    def renderizar_pestana_tanques():
        now_local = pd.Timestamp.now(tz=TIMEZONE)
        now_naive = now_local.tz_localize(None)
        cutoff = now_naive.floor("5min")
        window_start = cutoff - pd.Timedelta(days=DEFAULT_LOAD_DAYS)

        start_ts_ms = int(window_start.tz_localize(TIMEZONE).tz_convert("UTC").timestamp() * 1000)
        end_ts_ms = int((now_local + pd.Timedelta(hours=6)).tz_convert("UTC").timestamp() * 1000)

        with st.spinner("Cargando módulos de tanques..."):
            readings, tanks = _cargar_datos_tanques_nativo(start_ts_ms, end_ts_ms)

        if tanks.empty:
            st.warning("No se encontró información en el catálogo de tanques.")
            return

        data = readings.copy()
        catalog = tanks.copy()
        catalog["tank_id"] = catalog["tank_id"].astype(str).str.strip()
        data["tank_id"] = data["tank_id"].astype(str).str.strip()

        for col in ["capacity_m3", "max_level_m"]:
            catalog[col] = pd.to_numeric(catalog[col], errors="coerce")

        data["timestamp"] = pd.to_datetime(data["timestamp"], errors="coerce")
        data["level_m"] = pd.to_numeric(data["level_m"], errors="coerce")
        data = data.drop_duplicates(["tank_id", "timestamp"], keep="last").sort_values(["tank_id", "timestamp"]).reset_index(drop=True)
        catalog = catalog.set_index("tank_id")

        if CATEGORY_COLUMN not in catalog.columns:
            catalog[CATEGORY_COLUMN] = "GENERAL"

        max_data_ts = data["timestamp"].max() if not data.empty else now_naive
        available_end = max(now_naive, max_data_ts) if pd.notna(max_data_ts) else now_naive

        period_filters = _render_filters(data, "tq_internal_tab", catalog.reset_index(), window_start, available_end)
        if period_filters is None:
            return

        start, end, category = period_filters
        catalog_filtered = catalog.loc[catalog[CATEGORY_COLUMN].eq(category)].copy()
        filtered = data.loc[
            data["timestamp"].between(start, end) & data["tank_id"].isin(catalog_filtered.index)
        ].copy()

        summary = _summarize(
            data=filtered,
            catalog=catalog_filtered,
            start=start,
            end=end,
            max_age_minutes=MAX_AGE_MINUTES,
            expected_interval_minutes=EXPECTED_INTERVAL_MINUTES,
            min_communication_pct=MIN_COMMUNICATION_PCT,
        )

        _render_summary(summary, available_end)

        st.markdown("### Detalle por tanque")

        tank_ids = catalog_filtered.index.tolist()
        columns = 3
        for offset in range(0, len(tank_ids), columns):
            row_columns = st.columns(columns)
            for column, tank_id in zip(row_columns, tank_ids[offset : offset + columns]):
                with column, st.container(border=True):
                    try:
                        _render_tank(
                            data=filtered.loc[filtered["tank_id"].eq(tank_id)],
                            tank=summary.loc[tank_id],
                            start=start,
                            end=available_end,
                            gap_minutes=90,
                            key=f"tq_chart_tab_{tank_id}",
                        )
                    except Exception:
                        st.error(f"No fue posible mostrar el tanque {tank_id}.")

    renderizar_pestana_tanques()    
    
# ==============================================================================
# PESTAÑA 4: SECTORES HIDRÁULICOS (CÓDIGO COMPLETO CON DISEÑO DINÁMICO CRUZADO)
# ==============================================================================

elif tab_activa == "sectores":
    st.markdown("""
        <style>
            :root { color-scheme: dark; }
            .stApp { background: #081421; color: #e4edf7; }
            header[data-testid="stHeader"] { background: #081421; }
            [data-testid="stSidebar"] { background: #0c1c2c; border-right: 1px solid #203348; }
            .block-container { padding: 3.5rem 2rem 1.4rem; max-width: 1920px; }
            h1 { font-size: 1.9rem !important; font-weight: 650 !important; letter-spacing: -0.045rem; padding-top: .2rem !important; }
            h3 { font-size: 1.03rem !important; font-weight: 600 !important; padding: .1rem 0 !important; }
            [data-testid="stVerticalBlockBorderWrapper"] > div { border-color: #22384d !important; border-radius: 10px !important; background: #0b1a29; }
            [data-testid="stCaptionContainer"] { color: #91a8bf; font-size: .78rem; }
            
            @keyframes pulse-glow {
                0% { transform: scale(1); filter: drop-shadow(0 0 2px rgba(71,175,208,0.4)); }
                50% { transform: scale(1.12); filter: drop-shadow(0 0 8px rgba(71,175,208,0.9)); }
                100% { transform: scale(1); filter: drop-shadow(0 0 2px rgba(71,175,208,0.4)); }
            }
            @keyframes radar-spin {
                from { transform: rotate(0deg); }
                to { transform: rotate(360deg); }
            }
            @keyframes water-flow {
                0% { stroke-dashoffset: 24; }
                100% { stroke-dashoffset: 0; }
            }
            @keyframes float-up {
                0%, 100% { transform: translateY(0); }
                50% { transform: translateY(-3px); }
            }
            .anim-pulse { animation: pulse-glow 2.5s infinite ease-in-out; transform-origin: center; }
            .anim-spin { animation: radar-spin 8s infinite linear; transform-origin: center; }
            .anim-flow { stroke-dasharray: 6; animation: water-flow 1.5s infinite linear; }
            .anim-float { animation: float-up 3s infinite ease-in-out; }

            .label-inline {
                font-size: 0.95rem;
                font-weight: 600;
                color: #c1d3e5;
                display: flex;
                align-items: center;
                justify-content: flex-end;
                height: 100%;
                padding-top: 0.5rem;
                padding-right: 8px;
            }

            .card-indicador {
                background: linear-gradient(135deg, #122c42 0%, #0b1c2d 100%);
                border: 1px solid #27445e;
                border-top: 2px solid #47afd0;
                border-radius: 10px;
                padding: 14px 16px;
                min-height: 115px;
                display: flex;
                flex-direction: column;
                justify-content: space-between;
            }
            .label-indicador { font-size: 0.82rem; color: #9ab0c7; margin: 0; font-weight: 500; }
            .value-indicador { font-size: 1.6rem; color: #f0f7ff; font-weight: 700; margin: 4px 0 0 0; font-variant-numeric: tabular-nums; }
            .sub-indicador { font-size: 1.12rem; color: #73b3d8; margin: 0; }

            .st-key-dma_operational table { width: 100%; }
            .st-key-dma_operational td { border-bottom: 1px solid #23374a; padding: .52rem .5rem; vertical-align: middle; font-size: .8rem; width: 33.33%; color: #c1d3e5; font-variant-numeric: tabular-nums; }
            iframe { border-radius: 8px; }
        </style>
    """, unsafe_allow_html=True)

    st.markdown('<div class="titulo-superior">Monitoreo de sectores</div>', unsafe_allow_html=True)

    lista_nombres_sectores = sorted([str(s['sector']) for s in sectores]) if sectores else []
    
    indice_por_defecto = 0
    for idx, nombre_sec in enumerate(lista_nombres_sectores):
        if "DS08B" in str(nombre_sec).upper() or "S-023" in str(nombre_sec).upper() or "DN06" in str(nombre_sec).upper():
            indice_por_defecto = idx + 1
            break

    col_bloque_sec, col_bloque_per = st.columns([1, 1], gap="large")
    
    with col_bloque_sec:
        sub_c1, sub_c2 = st.columns([0.12, 0.88], gap="small")
        with sub_c1:
            st.markdown('<div class="label-inline">Sector</div>', unsafe_allow_html=True)
        with sub_c2:
            sector_elegido = st.selectbox(
                "Sector", 
                options=[""] + lista_nombres_sectores, 
                index=indice_por_defecto if indice_por_defecto > 0 else (1 if lista_nombres_sectores else 0), 
                key="select_sector_tab_principal",
                label_visibility="collapsed"
            )
            
    with col_bloque_per:
        sub_c3, sub_c4 = st.columns([0.12, 0.88], gap="small")
        with sub_c3:
            st.markdown('<div class="label-inline">Periodo</div>', unsafe_allow_html=True)
        with sub_c4:
            opciones_periodo = [
                "Hoy", "Ayer", "Últimas 24 horas", "Últimas 48 horas", 
                "Esta semana", "Últimos 7 días", "Este Mes", 
                "Último mes", "Últimos 3 meses", "Últimos 6 meses", "Personalizado"
            ]
            opcion_periodo_tab = st.selectbox(
                "Periodo",
                opciones_periodo,
                index=2,
                key="f_sector_periodo_tab",
                label_visibility="collapsed"
            )

    st.write("")

    if sector_elegido and sector_elegido != "":
        sec_id = str(sector_elegido).split('.')[0].strip()
        sec_id_clean = re.sub(r'^[^\d]*', '', sec_id)
        datos_s = next((s for s in sectores if str(s['sector']).strip() == sec_id), None)

        if datos_s:
            hoy_dt = datetime.now()
            medianoche = hoy_dt.replace(hour=0, minute=0, second=0, microsecond=0)
            f_fin_h = hoy_dt

            if opcion_periodo_tab == "Hoy":
                f_ini_h = medianoche
            elif opcion_periodo_tab == "Ayer":
                f_ini_h = medianoche - timedelta(days=1)
                f_fin_h = medianoche - timedelta(seconds=1)
            elif opcion_periodo_tab == "Últimas 24 horas":
                f_ini_h = hoy_dt - timedelta(hours=24)
            elif opcion_periodo_tab == "Últimas 48 horas":
                f_ini_h = hoy_dt - timedelta(hours=48)
            elif opcion_periodo_tab == "Esta semana":
                f_ini_h = medianoche - timedelta(days=medianoche.weekday())
            elif opcion_periodo_tab == "Últimos 7 días":
                f_ini_h = medianoche - timedelta(days=7)
            elif opcion_periodo_tab == "Este Mes":
                f_ini_h = hoy_dt.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            elif opcion_periodo_tab == "Último mes":
                f_ini_h = medianoche - timedelta(days=30)
            elif opcion_periodo_tab == "Últimos 3 meses":
                f_ini_h = medianoche - timedelta(days=90)
            elif opcion_periodo_tab == "Últimos 6 meses":
                f_ini_h = medianoche - timedelta(days=180)
            else:
                f_ini_h = medianoche - timedelta(days=7)

            def coincide_sector(item_dict):
                val_sec = str(item_dict.get('Sector') or item_dict.get('sector') or '').strip()
                return val_sec == str(sec_id).strip() or (sec_id_clean and sec_id_clean in val_sec)

            dict_reg_all = cargar_puntos_de_control_desde_db() 
            dict_reg = {k: v for k, v in dict_reg_all.items() if coincide_sector(v)}
            
            dict_vrp_all = cargar_vrp_desde_db()
            dict_vrp_sec = {k: v for k, v in dict_vrp_all.items() if coincide_sector(v)}

            mapa_pc_all = cargar_puntos_criticos_desde_db()
            dict_pc_sec = {k: v for k, v in mapa_pc_all.items() if coincide_sector(v)}

            ids_p = [str(p).strip() for p in datos_s.get('Pozos_Sector', '').split(',')] if datos_s.get('Pozos_Sector') else []

            mapa_series_nombres = {}
            for k, r in dict_reg.items():
                s_val = r.get('Serie') or r.get('dispositivo') or k
                if s_val and str(s_val).strip().lower() not in ['none', 'n/a', 'null', '0']:
                    mapa_series_nombres[str(s_val).strip()] = r.get('nombre', f"Punto Control ({s_val})")

            for k, v in dict_vrp_sec.items():
                s_val = v.get('Serie') or k
                if s_val and str(s_val).strip().lower() not in ['none', 'n/a', 'null', '0']:
                    mapa_series_nombres[str(s_val).strip()] = v.get('nombre', f"VRP ({s_val})")

            for k, pc in dict_pc_sec.items():
                s_val = pc.get('Serie') or k
                if s_val and str(s_val).strip().lower() not in ['none', 'n/a', 'null', '0']:
                    mapa_series_nombres[str(s_val).strip()] = pc.get('Domicilio', f"Punto Crítico ({s_val})")

            tags_para_scada = []
            tags_caudal_pozos = []
            tags_agregados_set = set()
            
            for id_p in ids_p:
                if id_p in mapa_pozos_dict:
                    p_info = mapa_pozos_dict[id_p]
                    t_pz_q = p_info.get('caudal')
                    if t_pz_q and str(t_pz_q).strip().lower() not in ['0', 'none', 'n/a', 'null']:
                        if str(t_pz_q) not in tags_agregados_set:
                            tags_para_scada.append(str(t_pz_q))
                            tags_agregados_set.add(str(t_pz_q))
                        tags_caudal_pozos.append(str(t_pz_q))
                    for kt in ['presion', 'nivel_tanque']:
                        t_val = p_info.get(kt)
                        if t_val and str(t_val).strip().lower() not in ['0', 'none', 'n/a', 'null']:
                            if str(t_val) not in tags_agregados_set:
                                tags_para_scada.append(str(t_val))
                                tags_agregados_set.add(str(t_val))

            scada_res_reg = cargar_datos_scada([str(t) for t in set(tags_para_scada) if t])

            ultimos_valores_mapa = {}
            if mapa_series_nombres:
                try:
                    engine_tel = get_mysql_telemetria_engine()
                    series_in_sql = "', '".join(list(mapa_series_nombres.keys()))
                    q_ultimos_directo = f"""
                        SELECT DISPOSITIVO, VARIABLE, VALOR, FECHA_HORA_LOGGER 
                        FROM BD_MADRE 
                        WHERE (DISPOSITIVO, FECHA_HORA_LOGGER) IN (
                            SELECT DISPOSITIVO, MAX(FECHA_HORA_LOGGER) 
                            FROM BD_MADRE 
                            WHERE DISPOSITIVO IN ('{series_in_sql}') 
                            GROUP BY DISPOSITIVO, VARIABLE
                        )
                    """
                    df_ultimos = pd.read_sql(q_ultimos_directo, engine_tel)
                    if not df_ultimos.empty:
                        for _, row in df_ultimos.iterrows():
                            dev = str(row['DISPOSITIVO']).strip()
                            var = str(row['VARIABLE']).strip()
                            if dev not in ultimos_valores_mapa:
                                ultimos_valores_mapa[dev] = {}
                            ultimos_valores_mapa[dev][var] = {'valor': row['VALOR'], 'fecha': row['FECHA_HORA_LOGGER']}
                except Exception:
                    pass

            caudal_promedio_pozos = 0.0
            if tags_caudal_pozos:
                try:
                    engine_h = get_mysql_scada_engine()
                    tags_q_pozos_in = "', '".join([str(t) for t in set(tags_caudal_pozos) if t])
                    if tags_q_pozos_in:
                        q_prom_pozos_query = f"""
                            SELECT AVG(suma_instante) as PROMEDIO_TOTAL FROM (
                                SELECT h.FECHA, SUM(h.VALUE) as suma_instante 
                                FROM vfitagnumhistory h 
                                JOIN VfiTagRef r ON h.GATEID = r.GATEID 
                                WHERE r.NAME IN ('{tags_q_pozos_in}') AND h.FECHA BETWEEN '{f_ini_h}' AND '{f_fin_h}'
                                GROUP BY h.FECHA
                            ) t
                        """
                        df_prom_p = pd.read_sql(q_prom_pozos_query, engine_h)
                        if not df_prom_p.empty and df_prom_p['PROMEDIO_TOTAL'].iloc[0] is not None:
                            caudal_promedio_pozos = float(df_prom_p['PROMEDIO_TOTAL'].iloc[0])
                except Exception:
                    caudal_promedio_pozos = 0.0

            volumen_medido_val = datos_s.get('Vol_Medid', 0.0)
            demanda_estimada_val = datos_s.get('Cons_m3', 0.0)

            def fmt_miles(val):
                try:
                    return f"{float(val):,.0f}".replace(",", ", ")
                except:
                    return "0"

            demanda_fmt = fmt_miles(demanda_estimada_val)

            texto_nivel_tq = "Sin registro de nivel TQ"
            for id_p in ids_p:
                if id_p in mapa_pozos_dict:
                    p_info = mapa_pozos_dict[id_p]
                    t_niv = p_info.get('nivel_tanque')
                    if t_niv and str(t_niv).strip().lower() not in ['0', 'none', 'n/a', 'null']:
                        val_niv, fec_niv = scada_res_reg.get(str(t_niv), (0.0, "N/A"))
                        fec_str = fec_niv.strftime('%d/%m %H:%M') if hasattr(fec_niv, 'strftime') else str(fec_niv)
                        texto_nivel_tq = f"Nivel TQ • {val_niv:,.2f} m ({fec_str})"
                        break

            c1, c2, c3, c4, c5, c6 = st.columns(6)
            with c1:
                st.markdown(f'''<div class="card-indicador">
                    <div style="display: flex; align-items: center; justify-content: center; gap: 8px;">
                        <svg class="anim-flow" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#47afd0" stroke-width="2"><path d="M12 2v4m0 12v4M4.93 4.93l2.83 2.83m8.48 8.48l2.83 2.83"></path></svg>
                        <p class="label-indicador" style="font-size: 13px; margin:0;">Caudal de ingreso</p>
                    </div>
                    <p class="value-indicador" style="font-size: 1.35rem; text-align: center;">{caudal_promedio_pozos:,.1f} <span style="font-size:0.8rem; font-weight:normal;">L/s</span></p>
                    <p class="sub-indicador" style="font-size: 11px; text-align: center;">Promedio del periodo (Pozos)</p>
                </div>''', unsafe_allow_html=True)
            with c2:
                st.markdown(f'''<div class="card-indicador">
                    <div style="display: flex; align-items: center; justify-content: center; gap: 8px;">
                        <svg class="anim-float" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#47afd0" stroke-width="2"><path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"></path></svg>
                        <p class="label-indicador" style="font-size: 13px; margin:0;">Volumen medido</p>
                    </div>
                    <p class="value-indicador" style="font-size: 1.35rem; text-align: center;">{volumen_medido_val:,.0f} <span style="font-size:0.8rem; font-weight:normal;">m³</span></p>
                    <p class="sub-indicador" style="font-size: 11px; text-align: center;">Tabla sectores_hidr (Vol_Medid)</p>
                </div>''', unsafe_allow_html=True)
            with c3:
                st.markdown(f'''<div class="card-indicador">
                    <div style="display: flex; align-items: center; justify-content: center; gap: 8px;">
                        <svg class="anim-pulse" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#47afd0" stroke-width="2"><polyline points="23 6 13.5 15.5 8.5 10.5 1 18"></polyline><polyline points="17 6 23 6 23 12"></polyline></svg>
                        <p class="label-indicador" style="font-size: 13px; margin:0;">Demanda estimada</p>
                    </div>
                    <p class="value-indicador" style="font-size: 1.35rem; text-align: center;">{demanda_fmt} <span style="font-size:0.8rem; font-weight:normal;">L/s</span></p>
                    <p class="sub-indicador" style="font-size: 11px; text-align: center;">Tabla sectores_hidr (Cons_m3)</p>
                </div>''', unsafe_allow_html=True)
            with c4:
                st.markdown(f'''<div class="card-indicador">
                    <div style="display: flex; align-items: center; justify-content: center; gap: 8px;">
                        <svg class="anim-float" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#47afd0" stroke-width="2"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"></path><circle cx="9" cy="7" r="4"></circle></svg>
                        <p class="label-indicador" style="font-size: 13px; margin:0;">Población estimada</p>
                    </div>
                    <p class="value-indicador" style="font-size: 1.35rem; text-align: center;">{datos_s.get("Poblacion", 28450):,.0f}</p>
                    <p class="sub-indicador" style="font-size: 11px; text-align: center;">Referencia del catálogo</p>
                </div>''', unsafe_allow_html=True)
            with c5:
                st.markdown(f'''<div class="card-indicador">
                    <div style="display: flex; align-items: center; justify-content: center; gap: 8px;">
                        <svg class="anim-pulse" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#47afd0" stroke-width="2"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"></path></svg>
                        <p class="label-indicador" style="font-size: 13px; margin:0;">Mínimo nocturno</p>
                    </div>
                    <p class="value-indicador" style="font-size: 1.35rem; text-align: center;">32,5 <span style="font-size:0.8rem; font-weight:normal;">L/s</span></p>
                    <p class="sub-indicador" style="font-size: 11px; text-align: center;">Mín. observado • 02:00 - 04:00</p>
                </div>''', unsafe_allow_html=True)
            with c6:
                st.markdown(f'''<div class="card-indicador">
                    <div style="display: flex; align-items: center; justify-content: center; gap: 8px;">
                        <svg class="anim-spin" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#47afd0" stroke-width="2"><circle cx="12" cy="12" r="10"></circle><path d="M12 6v6l4 2"></path></svg>
                        <p class="label-indicador" style="font-size: 13px; margin:0;">Presión de ingreso</p>
                    </div>
                    <p class="value-indicador" style="font-size: 1.35rem; text-align: center;">2.35 <span style="font-size:0.8rem; font-weight:normal;">Kg/cm²</span></p>
                    <p class="sub-indicador" style="font-size: 11px; text-align: center;">Promedio del periodo</p>
                </div>''', unsafe_allow_html=True)
            st.write("")

            col_izq, col_der = st.columns([1.0, 1.0])
            
            with col_izq:
                st.markdown(f"""
                    <div style="background: #0b1a29; border: 1px solid #1f4068; padding: 10px 15px; border-radius: 8px 8px 0 0; margin-bottom: 0px;">
                        <p style="color: #ffffff; font-size: 1.05rem; font-weight: bold; margin: 0;">Sector y puntos de medición</p>
                        <p style="color: #888888; font-size: 0.78rem; margin: 2px 0 0 0;">{sector_elegido} - Distrito {datos_s.get('Distrito', 'Oriente')}</p>
                    </div>
                """, unsafe_allow_html=True)

                m_sec = folium.Map(location=[21.8820, -102.2800], zoom_start=12, tiles=None, height=360)
                
                folium.TileLayer(tiles='https://mt1.google.com/vt/lyrs=y&x={x}&y={y}&z={z}', attr='Google', name='Vista Satélite', overlay=False).add_to(m_sec)
                
                api_key = "cb1_26ji_1_864817f3cb73c0bdbe0daccd"
                folium.TileLayer(
                    tiles=f"https://{{s}}.basemaps.cartocdn.com/rastertiles/dark_all/{{z}}/{{x}}/{{y}}.png?key={api_key}",
                    name="Vista Nocturna",
                    attr='&copy; CARTO',
                    subdomains="abcd", max_zoom=20, overlay=False, control=True
                ).add_to(m_sec)

                capa_sector = folium.FeatureGroup(name="Límite del sector", overlay=True, control=True).add_to(m_sec)
                capa_control = folium.FeatureGroup(name="Puntos de control", overlay=True, control=True).add_to(m_sec)
                capa_criticos = folium.FeatureGroup(name="Puntos críticos", overlay=True, control=True).add_to(m_sec)
                capa_vrp = folium.FeatureGroup(name="VRP", overlay=True, control=True).add_to(m_sec)
                capa_pozos = folium.FeatureGroup(name="Pozos", overlay=True, control=True).add_to(m_sec)

                if datos_s and datos_s.get('geo'):
                    try:
                        geo_data = json.loads(datos_s['geo'])
                        folium_geo = folium.GeoJson(
                            geo_data, 
                            style_function=lambda x: {'fillColor': '#00d4ff', 'color': '#ffffff', 'weight': 2, 'fillOpacity': 0.15},
                            name="Límite del sector"
                        ).add_to(capa_sector)
                        m_sec.fit_bounds(folium_geo.get_bounds(), padding=(30, 30), max_zoom=15)
                    except: 
                        pass

                for r_k, r in dict_reg.items():
                    serie_reg = str(r.get('Serie', r_k)).strip()
                    vals_dev = ultimos_valores_mapa.get(serie_reg, {})
                    
                    html_vars_detalle = ""
                    for var_name, info_v in vals_dev.items():
                        val_bruto = info_v.get('valor')
                        try:
                            val_num = float(val_bruto) if val_bruto is not None else 0.0
                        except (ValueError, TypeError):
                            val_num = 0.0

                        unidad_v = "L/s" if "CAUDAL" in var_name.upper() else ("Kg/cm²" if "PRESION" in var_name.upper() else ("V" if "VOLT" in var_name.upper() else ""))
                        html_vars_detalle += f"&bull; {var_name}: <b>{val_num:.2f} {unidad_v}</b><br>"
                    
                    if not html_vars_detalle:
                        html_vars_detalle = "Sin registros recientes<br>"

                    html_popup_reg = f"""
                        <div style="background:#000; color:white; padding:10px; border-radius:8px; border:1px solid #00FFFF; width:230px;">
                            <b style="color:#00FFFF;">{r.get('nombre', 'Punto de Control')}</b><br>
                            <small style="color:#aaa;">SN: {serie_reg}</small><hr style="border-color:#333; margin:6px 0;">
                            {html_vars_detalle}
                        </div>
                    """
                    icon_html = """<div style="position: relative; width: 26px; height: 26px;"><div style="width: 18px; height: 18px; background: radial-gradient(circle at 30% 30%, #66ccff, #007bff, #003366); border-radius: 50%; box-shadow: 2px 3px 5px rgba(0,0,0,0.6); position: absolute; top: 0; left: 4px; z-index: 2;"></div></div>"""
                    folium.Marker(location=r['coord'], icon=folium.DivIcon(icon_size=(26, 30), icon_anchor=(13, 25), html=icon_html), popup=folium.Popup(html_popup_reg, max_width=250)).add_to(capa_control)
                    folium.Marker(location=r['coord'], icon=folium.features.DivIcon(icon_size=(250,30), icon_anchor=(-12, 30), html=f'<div style="font-size: 8.5pt; color: #00FFFF; font-weight: bold; text-shadow: 1px 1px 3px #000; background: rgba(0,0,0,0.65); padding: 1px 6px; border-radius: 4px; border: 1px solid rgba(0,255,255,0.4);">SN: {serie_reg} • Registrador</div>')).add_to(capa_control)

                for id_pc, pc in dict_pc_sec.items():
                    domicilio_texto = pc.get('Domicilio', 'S/D')
                    serie_pc = str(pc.get('Serie', id_pc)).strip()
                    vals_pc = ultimos_valores_mapa.get(serie_pc, {})
                    
                    html_vars_pc = ""
                    for var_name, info_v in vals_pc.items():
                        val_bruto = info_v.get('valor')
                        try:
                            val_num = float(val_bruto) if val_bruto is not None else 0.0
                        except (ValueError, TypeError):
                            val_num = 0.0
                        unidad_v = "Kg/cm²" if "PRESION" in var_name.upper() else ("V" if "VOLT" in var_name.upper() else "")
                        html_vars_pc += f"&bull; {var_name}: <b>{val_num:.2f} {unidad_v}</b><br>"
                    
                    if not html_vars_pc:
                        html_vars_pc = "Sin registros recientes<br>"

                    html_pc = f"""
                        <div style="background:#000; color:white; padding:10px; border-radius:8px; border:1px solid #FF00FF; width:200px;">
                            <b style="color:#FF00FF;">PUNTO CRÍTICO</b><br><small>{domicilio_texto}</small><hr style="border-color:#333; margin:6px 0;">
                            {html_vars_pc}
                        </div>
                    """
                    icon_html_pc = """<div style="position: relative; width: 26px; height: 26px;"><div style="width: 18px; height: 18px; background: radial-gradient(circle at 30% 30%, #ff4d4d, #ff0000, #800000); border-radius: 50%; box-shadow: 2px 3px 5px rgba(0,0,0,0.6); position: absolute; top: 0; left: 4px; z-index: 2;"></div></div>"""
                    folium.Marker(location=pc['coord'], icon=folium.DivIcon(icon_size=(26, 30), icon_anchor=(13, 25), html=icon_html_pc), popup=folium.Popup(html_pc, max_width=250)).add_to(capa_criticos)
                    folium.Marker(location=pc['coord'], icon=folium.features.DivIcon(icon_size=(250,30), icon_anchor=(-12, 30), html=f'<div style="font-size: 8.5pt; color: #FF00FF; font-weight: bold; text-shadow: 1px 1px 3px #000; background: rgba(0,0,0,0.65); padding: 1px 6px; border-radius: 4px; border: 1px solid rgba(255,0,255,0.4);">NS: {serie_pc} • Punto critico</div>')).add_to(capa_criticos)

                for id_vrp, vrp in dict_vrp_sec.items():
                    serie_vrp = str(vrp.get('Serie', id_vrp)).strip()
                    vals_vrp = ultimos_valores_mapa.get(serie_vrp, {})
                    
                    html_vars_vrp = ""
                    for var_name, info_v in vals_vrp.items():
                        val_bruto = info_v.get('valor')
                        try:
                            val_num = float(val_bruto) if val_bruto is not None else 0.0
                        except (ValueError, TypeError):
                            val_num = 0.0
                        unidad_v = "L/s" if "CAUDAL" in var_name.upper() else ("Kg/cm²" if "PRESION" in var_name.upper() else ("V" if "VOLT" in var_name.upper() else ""))
                        html_vars_vrp += f"&bull; {var_name}: <b>{val_num:.2f} {unidad_v}</b><br>"
                    
                    if not html_vars_vrp:
                        html_vars_vrp = "Sin registros recientes<br>"

                    html_vrp = f"""
                        <div style="background:#000; color:white; padding:10px; border-radius:8px; border:1px solid #00FFCC; width:220px;">
                            <b style="color:#00FFCC;">VALVULA VRP</b><br><small>{vrp.get('nombre', 'VRP')}</small><br><small style="color:#aaa;">SN: {serie_vrp}</small><hr style="border-color:#333; margin:6px 0;">
                            {html_vars_vrp}
                        </div>
                    """
                    icon_html_vrp = """<div style="position: relative; width: 26px; height: 26px;"><div style="width: 18px; height: 18px; background: radial-gradient(circle at 30% 30%, #a1ffce, #28a745, #004d1a); border-radius: 50%; box-shadow: 2px 3px 5px rgba(0,0,0,0.6); position: absolute; top: 0; left: 4px; z-index: 2;"></div></div>"""
                    folium.Marker(location=vrp['coord'], icon=folium.DivIcon(icon_size=(26, 30), icon_anchor=(13, 25), html=icon_html_vrp), popup=folium.Popup(html_vrp, max_width=250)).add_to(capa_vrp)
                    folium.Marker(location=vrp['coord'], icon=folium.features.DivIcon(icon_size=(250,30), icon_anchor=(-12, 30), html=f'<div style="font-size: 8.5pt; color: #00FFCC; font-weight: bold; text-shadow: 1px 1px 3px #000; background: rgba(0,0,0,0.65); padding: 1px 6px; border-radius: 4px; border: 1px solid rgba(0,255,204,0.4);">SN: {serie_vrp} • Vrp</div>')).add_to(capa_vrp)

                tags_bomba_mapa = []
                for id_p in ids_p:
                    if id_p in mapa_pozos_dict:
                        p_info = mapa_pozos_dict[id_p]
                        t_bomba = p_info.get('bomba')
                        if t_bomba and str(t_bomba).strip().lower() not in ['0', 'none', 'n/a', 'null']:
                            if str(t_bomba).strip().lower() != 'sin telemetria':
                                if str(t_bomba) not in tags_bomba_mapa:
                                    tags_bomba_mapa.append(str(t_bomba))

                scada_res_bombas = cargar_datos_scada([str(t) for t in set(tags_bomba_mapa) if t]) if tags_bomba_mapa else {}

                for id_p in ids_p:
                    if id_p in mapa_pozos_dict:
                        p_info = mapa_pozos_dict[id_p]
                        coord_pz = p_info.get('coord')
                        if coord_pz:
                            val_bomba_str = str(p_info.get('bomba', '')).strip()
                            t_pz_q = p_info.get('caudal')
                            val_q_pz, _ = scada_res_reg.get(str(t_pz_q), (0.0, "N/A")) if t_pz_q else (0.0, "N/A")

                            if val_bomba_str.lower() == 'sin telemetria' or not val_bomba_str or val_bomba_str.lower() in ['none', 'n/a', 'null', '0']:
                                color_pz = "#808080"
                                estado_txt = "Sin Telemetría"
                            else:
                                val_bomba_scada, _ = scada_res_bombas.get(val_bomba_str, (0.0, "N/A"))
                                es_encendido = val_bomba_scada > 0.5
                                color_pz = "#00ff00" if es_encendido else "#ff4d4d"
                                estado_txt = 'Encendido' if es_encendido else 'Apagado'
                            
                            # Normalización correcta:
                            id_p_limpio = str(id_p).strip()
                            if id_p_limpio.upper().startswith('PR'):
                                id_p_limpio = 'R' + id_p_limpio[2:]  # PR059A -> R059A
                            elif id_p_limpio.upper().startswith('PP'):
                                id_p_limpio = id_p_limpio[1:]       # PP097A -> P097A
                            elif not id_p_limpio.upper().startswith('P') and not id_p_limpio.upper().startswith('R'):
                                id_p_limpio = 'P' + id_p_limpio      # Si no tiene letra, se la agregamos

                            html_popup_pz = f"""<div style="background:#000; color:white; padding:10px; border-radius:8px; border:1px solid {color_pz}; width:200px;"><b style="color:{color_pz};">POZO {id_p_limpio}</b><br>Estado Bomba: {estado_txt}<br>Caudal: {val_q_pz:.2f} L/s</div>"""
                            icon_html_pz = f"""<div style="position: relative; width: 26px; height: 26px;"><div style="width: 16px; height: 16px; background: {color_pz}; border-radius: 50%; box-shadow: 0 0 8px {color_pz}; position: absolute; top: 5px; left: 5px; z-index: 2;"></div></div>"""
                            folium.Marker(location=coord_pz, icon=folium.DivIcon(icon_size=(26, 26), icon_anchor=(13, 13), html=icon_html_pz), popup=folium.Popup(html_popup_pz, max_width=250)).add_to(capa_pozos)
                            folium.Marker(location=coord_pz, icon=folium.features.DivIcon(icon_size=(200,30), icon_anchor=(-12, 15), html=f'<div style="font-size: 8.5pt; color: {color_pz}; font-weight: bold; text-shadow: 1px 1px 3px #000; background: rgba(0,0,0,0.65); padding: 1px 6px; border-radius: 4px; border: {color_pz};">{id_p_limpio}</div>')).add_to(capa_pozos)

                folium.LayerControl(collapsed=True).add_to(m_sec)
                Fullscreen(position='topleft').add_to(m_sec)
                folium_static(m_sec, width=None, height=360)
                
            with col_der:
                st.markdown(f"""
                    <div style="background: #0b1a29; border: 1px solid #1f4068; padding: 10px 15px; border-radius: 8px 8px 0 0; margin-bottom: 0px;">
                        <p style="color: #ffffff; font-size: 1.05rem; font-weight: bold; margin: 0;">Comportamiento hidráulico</p>
                        <p style="color: #888888; font-size: 0.78rem; margin: 2px 0 0 0;">Caudal a la izquierda • Presión a la derecha • Franja nocturna 02:00 - 04:00</p>
                    </div>
                """, unsafe_allow_html=True)

                fig = go.Figure()

                dias_es = {0: 'Lun', 1: 'Mar', 2: 'Mié', 3: 'Jue', 4: 'Vie', 5: 'Sáb', 6: 'Dom'}
                meses_es = {1: 'Ene', 2: 'Feb', 3: 'Mar', 4: 'Abr', 5: 'May', 6: 'Jun', 7: 'Jul', 8: 'Ago', 9: 'Sep', 10: 'Oct', 11: 'Nov', 12: 'Dic'}

                f_ini_dia = f_ini_h.replace(hour=0, minute=0, second=0, microsecond=0)
                f_fin_dia = f_fin_h.replace(hour=23, minute=59, second=59, microsecond=0)
                fechas_lineas = pd.date_range(start=f_ini_dia, end=f_fin_dia, freq='D')
                num_dias = len(fechas_lineas)
                paso = 1 if num_dias <= 15 else (2 if num_dias <= 30 else 5)
                ticks_filtrados = fechas_lineas[::paso]

                etiquetas_filtradas = [
                    f"{d.strftime('%H:%M')}<br>{dias_es[d.dayofweek]} {d.day}-{meses_es[d.month]}-{d.year}"
                    for d in ticks_filtrados
                ]

                idx_q = 0
                idx_p = 0
                colores_azules_pc = ["#8acbf5", "#0088ff", "#3399ff", "#1a75ff"]
                colores_verdes_pc = ["#73e6b0", "#00ffaa", "#00cc66", "#33ff99"]

                series_puntos_control = [str(r.get('Serie', k)).strip() for k, r in dict_reg.items() if r.get('Serie') or k]
                if series_puntos_control:
                    try:
                        engine_tel = get_mysql_telemetria_engine()
                        series_in_sql = "', '".join(series_puntos_control)
                        q_madre_sector = f"""
                            SELECT FECHA_HORA_LOGGER AS Fecha, DISPOSITIVO AS Serie, VARIABLE, VALOR 
                            FROM BD_MADRE 
                            WHERE DISPOSITIVO IN ('{series_in_sql}')
                              AND VARIABLE != 'Volt_bateria'
                              AND FECHA_HORA_LOGGER BETWEEN '{f_ini_h}' AND '{f_fin_h}'
                            ORDER BY FECHA_HORA_LOGGER ASC
                        """
                        df_madre_sector = pd.read_sql(q_madre_sector, engine_tel)
                        
                        if not df_madre_sector.empty:
                            df_madre_sector['FECHA'] = pd.to_datetime(df_madre_sector['Fecha'])
                            df_madre_sector['Serie_str'] = df_madre_sector['Serie'].astype(str).str.strip()

                            for r_k, r_info in dict_reg.items():
                                serie_raw = str(r_info.get('Serie', r_k)).strip()
                                nombre_reg = r_info.get('nombre', f"SN:{serie_raw}")
                                df_temp_s = df_madre_sector[df_madre_sector['Serie_str'] == serie_raw]

                                if not df_temp_s.empty:
                                    for var_name, df_v_group in df_temp_s.groupby('VARIABLE'):
                                        df_v_group = df_v_group.sort_values('FECHA')
                                        if df_v_group['VALOR'].notna().any():
                                            is_caudal = 'CAUDAL' in str(var_name).upper()
                                            
                                            if is_caudal:
                                                color_q = colores_azules_pc[idx_q % len(colores_azules_pc)]
                                                idx_q += 1
                                                fig.add_trace(go.Scatter(
                                                    x=df_v_group['FECHA'], y=df_v_group['VALOR'],
                                                    name=f"{nombre_reg} - {var_name}",
                                                    yaxis="y1", mode='lines+markers',
                                                    line=dict(width=2, color=color_q),
                                                    marker=dict(size=3, symbol='circle'),
                                                    fill='tozeroy',
                                                    fillcolor="rgba(138, 203, 245, 0.15)",
                                                    hovertemplate='<b>%{fullData.name}</b>: %{y:.2f} L/s<extra></extra>'
                                                ))
                                            else:
                                                color_p = colores_verdes_pc[idx_p % len(colores_verdes_pc)]
                                                idx_p += 1
                                                fig.add_trace(go.Scatter(
                                                    x=df_v_group['FECHA'], y=df_v_group['VALOR'],
                                                    name=f"{nombre_reg} - {var_name}",
                                                    yaxis="y2", mode='lines+markers',
                                                    line=dict(width=2, color=color_p),
                                                    marker=dict(size=3, symbol='circle'),
                                                    hovertemplate='<b>%{fullData.name}</b>: %{y:.2f} Kg/cm²<extra></extra>'
                                                ))
                    except Exception:
                        pass

                tags_pozos_visualizar = []
                mapeo_pozos_config = {}
                for id_p in ids_p:
                    if id_p in mapa_pozos_dict:
                        p_info = mapa_pozos_dict[id_p]
                        conf_pz = [
                            ('caudal', f"Pozo {id_p} - Q", False),
                            ('presion', f"Pozo {id_p} - P", True),
                            ('nivel_tanque', "Nivel TQ", True)
                        ]
                        for key_t, lb, sec in conf_pz:
                            tag_v = p_info.get(key_t)
                            if tag_v and str(tag_v).strip().lower() not in ['0', 'none', 'n/a', 'null']:
                                if str(tag_v) not in tags_pozos_visualizar:
                                    tags_pozos_visualizar.append(str(tag_v))
                                    mapeo_pozos_config[str(tag_v)] = {'label': lb, 'sec': sec}

                if tags_pozos_visualizar:
                    try:
                        engine_h = get_mysql_scada_engine()
                        tags_unicos_query = "', '".join([str(t) for t in set(tags_pozos_visualizar) if t])
                        if tags_unicos_query:
                            q_hist = f"SELECT h.FECHA, h.VALUE, r.NAME as TAG FROM vfitagnumhistory h JOIN VfiTagRef r ON h.GATEID = r.GATEID WHERE r.NAME IN ('{tags_unicos_query}') AND h.FECHA BETWEEN '{f_ini_h}' AND '{f_fin_h}' ORDER BY h.FECHA ASC"
                            df_h = pd.read_sql(q_hist, engine_h)

                            if not df_h.empty:
                                df_h['FECHA'] = pd.to_datetime(df_h['FECHA'])
                                for tag_name in tags_pozos_visualizar:
                                    df_tag = df_h[df_h['TAG'] == tag_name].sort_values('FECHA')
                                    if not df_tag.empty:
                                        cfg = mapeo_pozos_config[tag_name]
                                        es_caudal = not cfg['sec']
                                        label_u = cfg['label'].upper()

                                        if es_caudal: unidad_pc = "L/s"
                                        elif "NIVEL" in label_u or "TANQUE" in label_u or "MTS" in label_u: unidad_pc = "m"
                                        else: unidad_pc = "Kg/cm²"

                                        if "NIVEL" in label_u or "TANQUE" in label_u:
                                            color_base = "#d400ff"
                                        elif es_caudal:
                                            color_base = "#00d4ff"
                                        else:
                                            color_base = "#00ff00"

                                        fig.add_trace(go.Scatter(
                                            x=df_tag['FECHA'], y=df_tag['VALUE'], name=cfg['label'], 
                                            yaxis="y2" if cfg['sec'] else "y1", mode='lines+markers',
                                            line=dict(width=2, color=color_base),
                                            marker=dict(size=3, symbol='circle'),
                                            fill='tozeroy' if es_caudal else None,
                                            fillcolor="rgba(0, 212, 255, 0.15)" if es_caudal else None,
                                            hovertemplate='<b>%{fullData.name}</b>: %{y:.2f} ' + unidad_pc + '<extra></extra>'
                                        ))
                    except Exception:
                        pass

                delta = pd.Timedelta(hours=1)
                for d in fechas_lineas:
                    es_lunes = (d.dayofweek == 0)
                    fig.add_vrect(x0=d - delta, x1=d + delta, fillcolor="gray", opacity=0.2, layer="below", line_width=0)
                    fig.add_vline(x=d, line_width=1.5, line_dash="dash", line_color="#fffb00" if es_lunes else "white", opacity=0.5, layer="above")

                fig.update_layout(
                    paper_bgcolor='rgba(11,26,41,1)', plot_bgcolor='rgba(11,26,41,1)', height=360, 
                    margin=dict(l=40, r=40, t=10, b=10), hovermode="x unified", 
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0.5, xanchor="center", font=dict(color="white", size=10)),
                    xaxis=dict(range=[f_ini_h, f_fin_h], color="#888888", showgrid=False, tickvals=ticks_filtrados, ticktext=etiquetas_filtradas, tickangle=0),
                    yaxis=dict(title="L/s", color="#00d4ff", showgrid=True, gridcolor="#16304a"),
                    yaxis2=dict(title="Kg/cm²", side="right", overlaying="y", color="#00ff00", showgrid=False)
                )
                st.plotly_chart(fig, use_container_width=True)

            # ==============================================================================
            # FILA INFERIOR: CONDICIONAL DINÁMICO CRUZADO (PUNTOS CRÍTICOS Y VRPs)
            # ==============================================================================
            
            tiene_datos_pc = False
            series_pc_list = [str(pc_info.get('Serie', pc_key)) for pc_key, pc_info in dict_pc_sec.items() if pc_info.get('Serie') or pc_key]
            
            if dict_pc_sec and series_pc_list:
                try:
                    engine_tel = get_mysql_telemetria_engine()
                    series_pc_in = "', '".join(series_pc_list)
                    q_check_pc = f"""
                        SELECT 1 FROM BD_MADRE 
                        WHERE DISPOSITIVO IN ('{series_pc_in}')
                          AND VARIABLE != 'Volt_bateria'
                          AND VARIABLE NOT LIKE '%CAUDAL%'
                          AND FECHA_HORA_LOGGER BETWEEN '{f_ini_h} 00:00:00' AND '{f_fin_h} 23:59:59'
                        LIMIT 1
                    """
                    df_chk_pc = pd.read_sql(q_check_pc, engine_tel)
                    if not df_chk_pc.empty:
                        tiene_datos_pc = True
                except Exception:
                    pass

            tiene_vrps_disponibles = False
            series_vrp_list = [str(v_info.get('Serie', v_key)) for v_key, v_info in dict_vrp_sec.items() if v_info.get('Serie') or v_key]
            
            if dict_vrp_sec and series_vrp_list:
                try:
                    engine_tel = get_mysql_telemetria_engine()
                    series_vrp_in = "', '".join(series_vrp_list)
                    q_check_vrp = f"""
                        SELECT 1 FROM BD_MADRE 
                        WHERE DISPOSITIVO IN ('{series_vrp_in}')
                          AND VARIABLE != 'Volt_bateria'
                          AND FECHA_HORA_LOGGER BETWEEN '{f_ini_h} 00:00:00' AND '{f_fin_h} 23:59:59'
                        LIMIT 1
                    """
                    df_chk_vrp = pd.read_sql(q_check_vrp, engine_tel)
                    if not df_chk_vrp.empty:
                        tiene_vrps_disponibles = True
                except Exception:
                    pass

            if tiene_datos_pc and tiene_vrps_disponibles:
                col_pc, col_vrp_g = st.columns([1.0, 1.0], gap="medium")
            elif tiene_datos_pc and not tiene_vrps_disponibles:
                col_pc = st.container()
                col_vrp_g = None
            elif not tiene_datos_pc and tiene_vrps_disponibles:
                col_pc = None
                col_vrp_g = st.container()
            else:
                col_pc, col_vrp_g = None, None

            if col_pc is not None:
                with col_pc:
                    st.markdown(f"""
                        <div style="background: #0b1a29; border: 1px solid #1f4068; padding: 10px 15px; border-radius: 8px 8px 0 0; margin-bottom: 0px;">
                            <p style="color: #ffffff; font-size: 1.05rem; font-weight: bold; margin: 0;">Puntos críticos</p>
                            <p style="color: #888888; font-size: 0.78rem; margin: 2px 0 0 0;">Presión real en los puntos críticos del sector (Diccionario_puntos_criticos)</p>
                        </div>
                    """, unsafe_allow_html=True)
                    
                    fig_pc = go.Figure()
                    if tiene_datos_pc:
                        try:
                            q_madre_pc = f"""
                                SELECT FECHA_HORA_LOGGER AS Fecha, DISPOSITIVO AS Serie, VARIABLE, VALOR 
                                FROM BD_MADRE 
                                WHERE DISPOSITIVO IN ('{series_pc_in}')
                                  AND VARIABLE != 'Volt_bateria'
                                  AND VARIABLE NOT LIKE '%CAUDAL%'
                                  AND FECHA_HORA_LOGGER BETWEEN '{f_ini_h} 00:00:00' AND '{f_fin_h} 23:59:59'
                                ORDER BY FECHA_HORA_LOGGER ASC
                            """
                            df_madre_pc = pd.read_sql(q_madre_pc, engine_tel)
                            if not df_madre_pc.empty:
                                df_madre_pc['FECHA'] = pd.to_datetime(df_madre_pc['Fecha'])
                                df_madre_pc['Serie_str'] = df_madre_pc['Serie'].astype(str).str.strip()

                                dias_es = {0: 'Lun', 1: 'Mar', 2: 'Mié', 3: 'Jue', 4: 'Vie', 5: 'Sáb', 6: 'Dom'}
                                meses_es = {1: 'Ene', 2: 'Feb', 3: 'Mar', 4: 'Abr', 5: 'May', 6: 'Jun', 7: 'Jul', 8: 'Ago', 9: 'Sep', 10: 'Oct', 11: 'Nov', 12: 'Dic'}

                                f_ini_dia = f_ini_h.replace(hour=0, minute=0, second=0, microsecond=0)
                                f_fin_dia = f_fin_h.replace(hour=23, minute=59, second=59, microsecond=0)
                                fechas_lineas_pc = pd.date_range(start=f_ini_dia, end=f_fin_dia, freq='D')
                                ticks_pc = fechas_lineas_pc[::1]
                                etiquetas_pc = [
                                    f"00:00<br>{dias_es[d.dayofweek]} {d.day}-{meses_es[d.month]}-{d.year}"
                                    for d in ticks_pc
                                ]

                                colores_azules = ["#00d4ff", "#8acbf5", "#3399ff", "#1a75ff"]
                                idx_pc_c = 0

                                for pc_key, pc_info in dict_pc_sec.items():
                                    serie_raw = str(pc_info.get('Serie', pc_key)).strip()
                                    domicilio_nombre = pc_info.get('Domicilio', pc_info.get('nombre', f'Serie {serie_raw}'))

                                    df_temp = df_madre_pc[df_madre_pc['Serie_str'] == serie_raw]
                                    if not df_temp.empty:
                                        for var_name, df_v_group in df_temp.groupby('VARIABLE'):
                                            df_v_group = df_v_group.sort_values('FECHA').dropna(subset=['VALOR'])
                                            
                                            if not df_v_group.empty:
                                                color_trace_pc = colores_azules[idx_pc_c % len(colores_azules)]
                                                idx_pc_c += 1

                                                fig_pc.add_trace(go.Scatter(
                                                    x=df_v_group['FECHA'], 
                                                    y=df_v_group['VALOR'], 
                                                    name=f"{domicilio_nombre} - {var_name}", 
                                                    mode='lines+markers',
                                                    connectgaps=False,
                                                    showlegend=True,
                                                    marker=dict(size=3.5, symbol='circle'), 
                                                    line=dict(width=2, color=color_trace_pc),
                                                    hovertemplate='<b>%{fullData.name}</b><br>Valor: %{y:.2f}<extra></extra>'
                                                ))

                                delta_h = pd.Timedelta(hours=1)
                                for d in fechas_lineas_pc:
                                    es_lunes = (d.dayofweek == 0)
                                    fig_pc.add_vrect(x0=d - delta_h, x1=d + delta_h, fillcolor="gray", opacity=0.18, layer="below", line_width=0)
                                    fig_pc.add_vline(x=d, line_width=1.5, line_dash="dash", line_color="#fffb00" if es_lunes else "white", opacity=0.4, layer="above")
                        except Exception:
                            pass

                    fig_pc.update_layout(
                        paper_bgcolor='rgba(11,26,41,1)', plot_bgcolor='rgba(11,26,41,1)', height=290, 
                        margin=dict(l=40, r=40, t=35, b=10), hovermode="x unified",
                        legend=dict(orientation="h", yanchor="bottom", y=1.12, x=0.5, xanchor="center", font=dict(color="white", size=9)),
                        xaxis=dict(range=[f_ini_h, f_fin_h], color="#888888", showgrid=False, tickvals=ticks_pc if 'ticks_pc' in locals() else None, ticktext=etiquetas_pc if 'etiquetas_pc' in locals() else None, tickangle=0),
                        yaxis=dict(tickformat=".2f", color="#8acbf5", showgrid=True, gridcolor="#16304a", title="Valor")
                    )
                    st.plotly_chart(fig_pc, use_container_width=True)

            if col_vrp_g is not None:
                with col_vrp_g:
                    st.markdown(f"""
                        <div style="background: #0b1a29; border: 1px solid #1f4068; padding: 10px 15px; border-radius: 8px 8px 0 0; margin-bottom: 0px;">
                            <p style="color: #ffffff; font-size: 1.05rem; font-weight: bold; margin: 0;">Válvulas reductoras de presión (VRP)</p>
                            <p style="color: #888888; font-size: 0.78rem; margin: 2px 0 0 0;">Variables registradas en BD_MADRE (Diccionario_vrp del sector)</p>
                        </div>
                    """, unsafe_allow_html=True)

                    fig_vrp = go.Figure()
                    if tiene_vrps_disponibles:
                        try:
                            series_vrp_in = "', '".join(series_vrp_list)
                            q_madre_vrp = f"""
                                SELECT FECHA_HORA_LOGGER AS Fecha, DISPOSITIVO AS Serie, VARIABLE, VALOR 
                                FROM BD_MADRE 
                                WHERE DISPOSITIVO IN ('{series_vrp_in}')
                                  AND VARIABLE != 'Volt_bateria'
                                  AND FECHA_HORA_LOGGER BETWEEN '{f_ini_h} 00:00:00' AND '{f_fin_h} 23:59:59'
                                ORDER BY FECHA_HORA_LOGGER ASC
                            """
                            df_madre_vrp = pd.read_sql(q_madre_vrp, engine_tel)
                            
                            if not df_madre_vrp.empty:
                                df_madre_vrp['FECHA'] = pd.to_datetime(df_madre_vrp['Fecha'])
                                df_madre_vrp['Serie_str'] = df_madre_vrp['Serie'].astype(str).str.strip()

                                dias_es = {0: 'Lun', 1: 'Mar', 2: 'Mié', 3: 'Jue', 4: 'Vie', 5: 'Sáb', 6: 'Dom'}
                                meses_es = {1: 'Ene', 2: 'Feb', 3: 'Mar', 4: 'Abr', 5: 'May', 6: 'Jun', 7: 'Jul', 8: 'Ago', 9: 'Sep', 10: 'Oct', 11: 'Nov', 12: 'Dic'}

                                f_ini_dia = f_ini_h.replace(hour=0, minute=0, second=0, microsecond=0)
                                f_fin_dia = f_fin_h.replace(hour=23, minute=59, second=59, microsecond=0)
                                fechas_lineas_vrp = pd.date_range(start=f_ini_dia, end=f_fin_dia, freq='D')
                                ticks_vrp = fechas_lineas_vrp[::1]
                                etiquetas_vrp = [
                                    f"00:00<br>{dias_es[d.dayofweek]} {d.day}-{meses_es[d.month]}-{d.year}"
                                    for d in ticks_vrp
                                ]

                                colores_vrp = ["#00ffcc", "#28a745", "#a1ffce", "#00cc66"]
                                idx_vrp_c = 0

                                for v_key, v_info in dict_vrp_sec.items():
                                    serie_raw = str(v_info.get('Serie', v_key)).strip()
                                    nombre_vrp = v_info.get('nombre', f'VRP {serie_raw}')

                                    df_temp = df_madre_vrp[df_madre_vrp['Serie_str'] == serie_raw]
                                    if not df_temp.empty:
                                        for var_name, df_v_group in df_temp.groupby('VARIABLE'):
                                            df_v_group = df_v_group.sort_values('FECHA').dropna(subset=['VALOR'])
                                            
                                            if not df_v_group.empty:
                                                color_trace_vrp = colores_vrp[idx_vrp_c % len(colores_vrp)]
                                                idx_vrp_c += 1

                                                fig_vrp.add_trace(go.Scatter(
                                                    x=df_v_group['FECHA'], 
                                                    y=df_v_group['VALOR'], 
                                                    name=f"{nombre_vrp} - {var_name}", 
                                                    mode='lines+markers',
                                                    connectgaps=False,
                                                    showlegend=True,
                                                    marker=dict(size=3.5, symbol='circle'), 
                                                    line=dict(width=2, color=color_trace_vrp),
                                                    hovertemplate='<b>%{fullData.name}</b><br>Valor: %{y:.2f}<extra></extra>'
                                                ))

                                delta_h = pd.Timedelta(hours=1)
                                for d in fechas_lineas_vrp:
                                    es_lunes = (d.dayofweek == 0)
                                    fig_vrp.add_vrect(x0=d - delta_h, x1=d + delta_h, fillcolor="gray", opacity=0.18, layer="below", line_width=0)
                                    fig_vrp.add_vline(x=d, line_width=1.5, line_dash="dash", line_color="#fffb00" if es_lunes else "white", opacity=0.4, layer="above")
                        except Exception:
                            pass

                    fig_vrp.update_layout(
                        paper_bgcolor='rgba(11,26,41,1)', plot_bgcolor='rgba(11,26,41,1)', height=290, 
                        margin=dict(l=40, r=40, t=35, b=10), hovermode="x unified",
                        legend=dict(orientation="h", yanchor="bottom", y=1.12, x=0.5, xanchor="center", font=dict(color="white", size=9)),
                        xaxis=dict(range=[f_ini_h, f_fin_h], color="#888888", showgrid=False, tickvals=ticks_vrp if 'ticks_vrp' in locals() else None, ticktext=etiquetas_vrp if 'etiquetas_vrp' in locals() else None, tickangle=0),
                        yaxis=dict(tickformat=".2f", color="#00ffcc", showgrid=True, gridcolor="#16304a", title="Valor")
                    )
                    st.plotly_chart(fig_vrp, use_container_width=True)

            st.write("")
            st.markdown(f"""
                <div style="background: #0b1a29; border: 1px solid #1f4068; padding: 10px 15px; border-radius: 8px 8px 0 0; margin-bottom: 0px;">
                    <p style="color: #ffffff; font-size: 1.05rem; font-weight: bold; margin: 0;">Datos operativos</p>
                    <p style="color: #888888; font-size: 0.78rem; margin: 2px 0 0 0;">Ficha técnica del sector y métricas operativas del catálogo</p>
                </div>
                <div class="st-key-dma_operational" style="background: #0b1a29; border: 1px solid #1f4068; border-top: none; border-radius: 0 0 8px 8px; padding: 15px;">
                    <table style="width: 100%;">
                        <tr>
                            <td>🏢 <b>Distrito:</b> Distrito {datos_s.get('Distrito', 'Oriente')}</td>
                            <td>🚰 <b>Cantidad de pozos:</b> {datos_s.get('Cantidad_Pozos', len(ids_p)):,.0f}</td>
                            <td>📐 <b>Superficie:</b> {datos_s.get('Superficie', 0.0):,.2f} ha</td>
                        </tr>
                        <tr>
                            <td>📏 <b>Longitud de red:</b> {datos_s.get('Long_Red', 42.6):,.1f} km</td>
                            <td>🏠 <b>Tomas domésticas:</b> {datos_s.get('U_Domesticos', 0):,.0f}</td>
                            <td>🏢 <b>Tomas no domésticas:</b> {datos_s.get('U_NoDom', 0):,.0f}</td>
                        </tr>
                        <tr>
                            <td>📦 <b>Volumen producido:</b> {datos_s.get('Vol_Prod', 0):,.0f} m³</td>
                            <td>📋 <b>Volumen facturado:</b> {datos_s.get('Vol_Fact', 0):,.0f} m³</td>
                            <td>⚖️ <b>Balance estimado:</b> {datos_s.get('Balance_Estimado', 0):,.1f}%</td>
                        </tr>
                        <tr>
                            <td colspan="3">🔵 <b>Nivel TQ asociado:</b> {texto_nivel_tq}</td>
                        </tr>
                    </table>
                </div>
            """, unsafe_allow_html=True)
        else:
            st.info("👆 Seleccione un sector en el menú desplegable superior para cargar el análisis integral.")
