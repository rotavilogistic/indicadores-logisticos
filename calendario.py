"""
Pestaña 3: Calendario de Devoluciones.

Módulo independiente. Recibe el mismo df_crudo que usan las pestañas 1 y 2
(ya filtrado por rutas 'CARRO' y con la bandera es_causal_ajena) y NO modifica
ningún dato de entrada. Todos sus filtros son propios (keys 'cal_*') y no
dependen de la barra lateral.

Reglas de cálculo (idénticas a la pestaña 1):
- Índice = valor devuelto / valor despachado. Meta 1,9 %.
- Se incluyen planillas C y P. La marca '*' de los días con planillas P es solo
  visual: no filtra ni cambia ninguna cifra.
- 'Excluir causales ajenas' quita solo filas de devolución con causal ajena.
"""

import calendar
import re
from datetime import date

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

META_DEVOLUCION = 1.9
DIAS_SEMANA = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb"]
MESES_LARGOS = {1: "ene", 2: "feb", 3: "mar", 4: "abr", 5: "may", 6: "jun",
                7: "jul", 8: "ago", 9: "sep", 10: "oct", 11: "nov", 12: "dic"}


# ------------------------------------------------------------------
# Utilidades
# ------------------------------------------------------------------
def formato_celda(valor):
    """Valor abreviado con palabras completas, legible para cualquier persona.
    Ejemplos: 1,8 millones · 1 millón · 697 mil · 850 · 0
    (Solo para el calendario; formato_kpi de dashboard.py no cambia.)"""
    if valor >= 999_500:
        millones = int(valor / 1e5 + 0.5) / 10   # redondeo comercial a 1 decimal
        if millones == 1:
            return "1 millón"
        texto = f"{millones:.1f}".replace('.', ',').replace(',0', '')
        return f"{texto} millones"
    elif valor >= 1e3:
        return f"{int(valor / 1e3 + 0.5)} mil"          # redondeo comercial, sin decimales
    return f"{valor:.0f}"


def unificar_carro(nombre):
    """Solo para el calendario: ' CARRO4' -> 'CARRO4' y 'CARRO1O' (letra O) -> 'CARRO1'."""
    nombre = str(nombre).strip().upper()
    if nombre == 'CARRO1O':
        return 'CARRO1'
    return nombre


def orden_carro(nombre):
    """Ordena CARRO1, CARRO2 ... CARRO10 (orden numérico, no alfabético)."""
    numeros = re.findall(r'\d+', nombre)
    return (int(numeros[0]) if numeros else 999, nombre)


def totales(df):
    despachado = df.loc[df['Estatus_Operacion'] == 'Despachado', 'Valor_Total'].sum()
    devuelto = df.loc[df['Estatus_Operacion'] == 'Devolucion', 'Valor_Total'].sum()
    indice = (devuelto / despachado) * 100 if despachado > 0 else 0
    return despachado, devuelto, indice


# ------------------------------------------------------------------
# Capa de datos: un registro por día del mes (lunes a sábado)
# ------------------------------------------------------------------
def construir_celdas(df_mes, anio, mes):
    despacho = df_mes[df_mes['Estatus_Operacion'] == 'Despachado'].groupby('Fecha_Date')['Valor_Total'].sum()
    devol = df_mes[df_mes['Estatus_Operacion'] == 'Devolucion']
    devolucion = devol.groupby('Fecha_Date')['Valor_Total'].sum()
    facturas = devol.groupby('Fecha_Date')['Factura'].nunique()
    clientes = devol.groupby('Fecha_Date')['Codigo_Cliente'].nunique()
    causal_top = (devol.groupby(['Fecha_Date', 'Motivo_Detalle'])['Valor_Total'].sum()
                  .reset_index().sort_values('Valor_Total', ascending=False)
                  .drop_duplicates('Fecha_Date').set_index('Fecha_Date')['Motivo_Detalle'])
    planillas_p = df_mes[df_mes['Estado_Planilla'] == 'P'].groupby('Fecha_Date')['Planilla'].nunique()
    dias_con_datos = set(df_mes['Fecha_Date'].unique())

    filas = []
    for dia in range(1, calendar.monthrange(anio, mes)[1] + 1):
        f = date(anio, mes, dia)
        if f.weekday() == 6:          # domingo: no se dibuja (no hay operación)
            continue
        # Número de fila (semana dentro del mes, empezando en 0)
        fila = (f.day + date(anio, mes, 1).weekday() - 1) // 7
        operó = f in dias_con_datos
        desp = float(despacho.get(f, 0))
        dev = float(devolucion.get(f, 0))
        n_p = int(planillas_p.get(f, 0))
        if operó:
            texto = formato_celda(dev) + ("*" if n_p > 0 else "")
        else:
            texto = ""
        filas.append({
            'fecha': f, 'dia': dia, 'col': f.weekday(), 'fila': fila, 'opero': operó,
            'despachado': desp, 'devuelto': dev,
            'indice': (dev / desp * 100) if desp > 0 else np.nan,
            'facturas': int(facturas.get(f, 0)), 'clientes': int(clientes.get(f, 0)),
            'causal': causal_top.get(f, '—'), 'planillas_p': n_p, 'texto': texto,
        })
    celdas = pd.DataFrame(filas)
    # Si el mes empieza en domingo, la primera fila quedaría vacía: se corre hacia arriba
    celdas['fila'] = celdas['fila'] - celdas['fila'].min()
    return celdas


# ------------------------------------------------------------------
# Dibujo del calendario (Plotly, puntos clicables)
# ------------------------------------------------------------------
def color_texto():
    """Color del texto según el tema (oscuro por defecto)."""
    try:
        if st.context.theme.type == 'light':
            return '#31333F'
    except Exception:
        pass
    return '#FAFAFA'


def dibujar_calendario(celdas):
    n_filas = int(celdas['fila'].max()) + 1
    texto_color = color_texto()
    rojo = 'rgba(214, 39, 40, 1)'   # mismo rojo del dashboard, solo para el día seleccionado
    fig = go.Figure()
    linea = 'rgba(128,128,128,0.35)'

    # Rejilla (7 columnas: Lun-Sáb + Total semana)
    for fila in range(n_filas):
        for col in range(7):
            fig.add_shape(type='rect', x0=col - 0.5, x1=col + 0.5, y0=fila - 0.5, y1=fila + 0.5,
                          line=dict(color=linea, width=1),
                          fillcolor='rgba(128,128,128,0.10)' if col == 6 else 'rgba(0,0,0,0)',
                          layer='below')

    # Número del día (esquina superior izquierda)
    for _, c in celdas.iterrows():
        fig.add_annotation(x=c['col'] - 0.45, y=c['fila'] - 0.40, text=str(c['dia']),
                           showarrow=False, xanchor='left', yanchor='top',
                           font=dict(size=11, color='rgba(150,150,150,1)'))

    # Días (trazo 0): marcador casi invisible que cubre la celda para poder hacer clic
    def hover(c):
        if not c['opero']:
            return f"{c['fecha']:%d-%m-%Y}<br>Sin operación"
        indice = "—" if np.isnan(c['indice']) else f"{c['indice']:.2f}%"
        texto = (f"<b>{c['fecha']:%d-%m-%Y}</b><br>"
                 f"Despachado: ${c['despachado']:,.0f}<br>"
                 f"Devuelto: ${c['devuelto']:,.0f}<br>"
                 f"Índice: {indice}<br>"
                 f"Facturas con devolución: {c['facturas']}<br>"
                 f"Clientes con devolución: {c['clientes']}<br>"
                 f"Causal principal: {c['causal']}")
        if c['planillas_p'] > 0:
            texto += (f"<br><i>Planillas abiertas (P): {c['planillas_p']} — "
                      f"la cifra puede subir al cierre contable</i>")
        return texto

    fig.add_trace(go.Scatter(
        x=celdas['col'], y=celdas['fila'] + 0.12, mode='markers+text',
        text=celdas['texto'], textposition='middle center',
        textfont=dict(size=15, color=texto_color),
        selected=dict(textfont=dict(color=rojo), marker=dict(opacity=1)),
        unselected=dict(textfont=dict(color=texto_color), marker=dict(opacity=1)),
        marker=dict(symbol='square', size=80, color='rgba(128,128,128,0.001)',
                    line=dict(width=0)),
        hovertext=[hover(c) for _, c in celdas.iterrows()], hoverinfo='text',
        showlegend=False, name='dias',
    ))

    # Total semana (trazo 1): no se usa para seleccionar
    semanas = celdas.groupby('fila')['devuelto'].sum().reset_index()
    fig.add_trace(go.Scatter(
        x=[6] * len(semanas), y=semanas['fila'], mode='text',
        text=[f"<b>{formato_celda(v)}</b>" for v in semanas['devuelto']],
        textfont=dict(size=15, color=texto_color), hoverinfo='skip', showlegend=False, name='semanas',
        unselected=dict(textfont=dict(color=texto_color)),
    ))

    fig.update_layout(
        height=95 * n_filas + 60, margin=dict(t=40, b=10, l=10, r=10),
        plot_bgcolor='rgba(0,0,0,0)', paper_bgcolor='rgba(0,0,0,0)',
        xaxis=dict(range=[-0.5, 6.5], tickvals=list(range(7)),
                   ticktext=DIAS_SEMANA + ['Total semana'], side='top',
                   showgrid=False, zeroline=False, fixedrange=True),
        yaxis=dict(range=[n_filas - 0.5, -0.5], showticklabels=False,
                   showgrid=False, zeroline=False, fixedrange=True),
        dragmode=False, hoverlabel=dict(align='left'),
        clickmode='event+select',
    )
    return fig


# ------------------------------------------------------------------
# Pestaña
# ------------------------------------------------------------------
def mostrar_calendario(df_crudo):
    try:
        _mostrar_calendario(df_crudo)
    except Exception as e:
        st.error(f"Error en el calendario: {e}")


def _mostrar_calendario(df_crudo):
    st.markdown("<h1 style='font-size: 28px;'>Calendario de Devoluciones</h1>", unsafe_allow_html=True)
    st.markdown("---")

    # --- Meses disponibles: solo meses con despacho (excluye nov/dic-2025, que son solo devoluciones)
    meses = (df_crudo[df_crudo['Estatus_Operacion'] == 'Despachado'][['Mes_Sort', 'Mes_Texto']]
             .drop_duplicates().sort_values('Mes_Sort'))
    if meses.empty:
        st.info("No hay datos de despacho para mostrar.")
        return
    lista_meses = meses['Mes_Sort'].tolist()
    textos_mes = dict(zip(meses['Mes_Sort'], meses['Mes_Texto']))

    # --- Filtros propios (encadenados como en la pestaña 1)
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        mes_sel = st.selectbox("Mes", lista_meses, index=len(lista_meses) - 1,
                               format_func=lambda m: textos_mes[m], key="cal_mes")
    df_cal = df_crudo[df_crudo['Mes_Sort'] == mes_sel].copy()
    df_cal['Ruta_Cal'] = df_cal['Ruta'].apply(unificar_carro)

    with c4:
        st.write("")
        excluir = st.checkbox("Excluir causales ajenas", value=False, key="cal_excluir")
    if excluir:
        df_cal = df_cal[(df_cal['Estatus_Operacion'] != 'Devolucion') | (~df_cal['es_causal_ajena'])]

    with c2:
        carros = ["TODOS"] + sorted(df_cal['Ruta_Cal'].dropna().unique().tolist(), key=orden_carro)
        carro_sel = st.selectbox("Vehículo", carros, key="cal_carro")
    if carro_sel != "TODOS":
        df_cal = df_cal[df_cal['Ruta_Cal'] == carro_sel]

    with c3:
        asesores = ["TODOS"] + sorted(df_cal['Asesor'].dropna().unique().tolist())
        asesor_sel = st.selectbox("Asesor (zona)", asesores, key="cal_asesor")
    if asesor_sel != "TODOS":
        df_cal = df_cal[df_cal['Asesor'] == asesor_sel]

    st.caption("Esta pestaña usa solo sus propios filtros; los de la barra lateral no la afectan.")

    # --- Indicadores (mismo cálculo y formato que la pestaña 1)
    despachado, devuelto, indice = totales(df_cal)
    k1, k2, k3 = st.columns(3)
    k1.metric("Total Facturado / Despachado", f"${despachado:,.0f}")
    k2.metric("Total Devuelto", f"${devuelto:,.0f}")
    k3.metric("Índice de Devolución (Valor)", f"{indice:.2f}%",
              f"{indice - META_DEVOLUCION:+.2f}% vs Meta ({META_DEVOLUCION}%)", delta_color="inverse")

    if df_cal.empty:
        st.info("No hay operación para los filtros seleccionados en este mes.")
        return

    # --- Calendario
    anio, mes = int(mes_sel[:4]), int(mes_sel[5:7])
    celdas = construir_celdas(df_cal, anio, mes)
    domingo = df_cal[pd.to_datetime(df_cal['Fecha_Date']).dt.weekday == 6]
    if not domingo.empty:
        st.warning("Hay registros en domingo que no se ven en el calendario (sí se suman en los indicadores).")

    fig = dibujar_calendario(celdas)

    # Contador para poder limpiar la selección con el botón
    if 'cal_reinicio' not in st.session_state:
        st.session_state['cal_reinicio'] = 0
    llave = f"cal_graf_{mes_sel}_{carro_sel}_{asesor_sel}_{excluir}_{st.session_state['cal_reinicio']}"

    dia_sel = None
    try:
        evento = st.plotly_chart(fig, use_container_width=True, on_select="rerun",
                                 selection_mode="points", key=llave,
                                 config={'displayModeBar': False})
        puntos = evento.selection.points if evento and evento.selection else []
        for p in puntos:
            if p.get('curve_number') == 0:
                fila = celdas.iloc[p['point_index']]
                if fila['opero']:
                    dia_sel = fila['fecha']
                break
    except TypeError:
        # Respaldo para versiones de Streamlit sin selección en gráficos
        st.plotly_chart(fig, use_container_width=True, config={'displayModeBar': False})
        dias_op = celdas.loc[celdas['opero'], 'fecha'].tolist()
        opcion = st.selectbox("Ver causales del día:", ["Todo el mes"] + dias_op,
                              format_func=lambda d: d if isinstance(d, str) else f"{d:%d-%m-%Y}",
                              key="cal_dia_respaldo")
        dia_sel = None if opcion == "Todo el mes" else opcion

    st.caption("Vacío = sin operación · 0 = operó sin devoluciones · * = día con planillas abiertas (P), "
               "la cifra puede subir al cierre contable · Clic en un día = causales de ese día")

    # --- Resumen de causales (mes o día seleccionado)
    if dia_sel is not None:
        titulo = f"{dia_sel.day}-{MESES_LARGOS[dia_sel.month]}-{dia_sel.year}"
        base = df_cal[df_cal['Fecha_Date'] == dia_sel]
        if st.button("Ver todo el mes", key="cal_btn_mes"):
            st.session_state['cal_reinicio'] += 1
            st.rerun()
    else:
        titulo = textos_mes[mes_sel]
        base = df_cal

    st.markdown(f"<h2 style='font-size: 22px;'>Principales causales de devolución · {titulo}</h2>",
                unsafe_allow_html=True)
    devol = base[base['Estatus_Operacion'] == 'Devolucion']
    if devol.empty:
        st.info("No hay devoluciones para este periodo y filtros.")
        return

    causales = devol.groupby('Motivo_Detalle')['Valor_Total'].sum().sort_values(ascending=False).reset_index()
    total = causales['Valor_Total'].sum()
    tabla = pd.DataFrame({
        'Causal': causales['Motivo_Detalle'],
        'Valor': causales['Valor_Total'].apply(formato_celda),
        '%': (causales['Valor_Total'] / total * 100).map(lambda v: f"{v:.1f}%"),
    })
    tabla.loc[len(tabla)] = ['TOTAL', formato_celda(total), '100%']
    st.dataframe(tabla, hide_index=True, use_container_width=False)
