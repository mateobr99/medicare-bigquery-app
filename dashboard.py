import os
import streamlit as st
import pandas as pd
from google.cloud import bigquery
from google.oauth2 import service_account
import plotly.express as px
import json

# ---------- CONFIGURACIÓN SEGURA DE CREDENCIALES ----------
def get_bigquery_client():
    # Opción 1: Variable de entorno con JSON completo (RECOMENDADO)
    credentials_json = os.getenv('BIGQUERY_CREDENTIALS_JSON')
    
    if credentials_json:
        # Para desarrollo local, puedes cargar desde archivo si la variable no existe
        try:
            credentials_info = json.loads(credentials_json)
            credentials = service_account.Credentials.from_service_account_info(credentials_info)
            return bigquery.Client(credentials=credentials, project=credentials_info.get('project_id'))
        except json.JSONDecodeError:
            st.error("Error al parsear las credenciales JSON")
            return None
    
    # Opción 2: Para desarrollo local con archivo (solo en local)
    elif os.path.exists('streamlit-bigquery-123456.json'):
        credentials = service_account.Credentials.from_service_account_file('streamlit-bigquery-123456.json')
        return bigquery.Client(credentials=credentials, project=credentials.project_id)
    
    else:
        st.error("No se encontraron credenciales de BigQuery")
        return None

# Inicializar cliente
client = get_bigquery_client()

if client is None:
    st.stop()

# -----------------------------
# Función para cargar datos
# -----------------------------
@st.cache_data(ttl=3600)  # Cache por 1 hora
def cargar_datos(query):
    try:
        query_job = client.query(query)
        return query_job.to_dataframe()
    except Exception as e:
        st.error(f"Error al ejecutar la consulta: {e}")
        return pd.DataFrame()

# -----------------------------
# Consultas de ejemplo
# -----------------------------
query_cargos = """
SELECT 
  provider_id,
  provider_state,
  drg_definition AS diagnostico,
  AVG(average_total_payments) AS avg_payment,
  AVG(average_covered_charges) AS avg_charge
FROM `bigquery-public-data.cms_medicare.inpatient_charges_2014`
GROUP BY provider_id, provider_state, diagnostico
LIMIT 5000
"""

query_hospitales = """
SELECT 
  provider_id,
  hospital_name,
  state,
  city,
  hospital_type,
  hospital_ownership
FROM `bigquery-public-data.cms_medicare.hospital_general_info`
"""

# -----------------------------
# Cargar datos con manejo de errores
# -----------------------------
try:
    cargos_df = cargar_datos(query_cargos)
    hospitales_df = cargar_datos(query_hospitales)
    
    if cargos_df.empty or hospitales_df.empty:
        st.warning("No se pudieron cargar los datos. Verifica la conexión a BigQuery.")
        st.stop()
        
    df = pd.merge(cargos_df, hospitales_df, how="left", left_on="provider_id", right_on="provider_id")
    
except Exception as e:
    st.error(f"Error al procesar los datos: {e}")
    st.stop()

# -----------------------------
# Dashboard
# -----------------------------
st.title("📊 Medicare Dashboard - BigQuery")
st.markdown("Análisis interactivo de costos hospitalarios y características de hospitales en EE.UU.")

# Selector de estado
if 'provider_state' in df.columns:
    estado = st.selectbox("Selecciona un estado:", df["provider_state"].dropna().unique())
    df_estado = df[df["provider_state"] == estado]
else:
    st.error("No se encuentra la columna 'provider_state' en los datos")
    st.stop()

# Gráficos (con verificación de datos)
if not df_estado.empty:
    # Gráfico 1
    fig1 = px.bar(df_estado.groupby("diagnostico")
                  .agg({"avg_payment":"mean"})
                  .reset_index()
                  .sort_values("avg_payment", ascending=False).head(15),
                  x="avg_payment", y="diagnostico",
                  orientation="h",
                  title=f"Pagos promedio por diagnóstico en {estado}")
    st.plotly_chart(fig1, use_container_width=True)

    # Gráfico 2
    fig2 = px.scatter(df_estado, x="avg_charge", y="avg_payment",
                      color="hospital_type",
                      hover_data=["hospital_name","city"],
                      title=f"Cargos vs Pagos en hospitales de {estado}")
    st.plotly_chart(fig2, use_container_width=True)

# Gráfico 3: Mapa nacional
mapa_df = df.groupby("provider_state").agg({"avg_payment":"mean"}).reset_index()
fig3 = px.choropleth(mapa_df, 
                     locations="provider_state", 
                     locationmode="USA-states",
                     color="avg_payment",
                     scope="usa",
                     title="Mapa de pagos promedio por estado (2014)")
st.plotly_chart(fig3, use_container_width=True)