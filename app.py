import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
import sqlite3
import csv
import json
import io
import os

from database import get_connection, init_db, parse_id_list, encode_id_list, DB_PATH

st.set_page_config(page_title="Congruencia y Pertinencia Disciplinar", layout="wide")

init_db()


# ═══════════════════════════════════════════════════════════════════
# Helper functions
# ═══════════════════════════════════════════════════════════════════

def get_df(query, params=None):
    conn = get_connection()
    df = pd.read_sql_query(query, conn, params=params or [])
    conn.close()
    return df


def get_one(query, params=None):
    conn = get_connection()
    row = conn.execute(query, params or []).fetchone()
    conn.close()
    return row


def execute(query, params=None):
    conn = get_connection()
    conn.execute(query, params or [])
    conn.commit()
    conn.close()


def lookup_map(table, key_col='id', val_col='name'):
    conn = get_connection()
    rows = conn.execute(f"SELECT {key_col}, {val_col} FROM {table}").fetchall()
    conn.close()
    return {r[0]: r[1] for r in rows}


DEGREES = ['Lic.', 'Esp.', 'Maes.', 'Doc.']

RELEVANCE_RENAME = {
    'relevance_b': 'Pert. Lic.',
    'relevance_e': 'Pert. Esp.',
    'relevance_m': 'Pert. Maes.',
    'relevance_d': 'Pert. Doc.',
    'coherence': 'Coherencia',
}


def _safe_float(val):
    if val is None or val == '' or val == '[]':
        return 0.0
    try:
        return float(val)
    except (ValueError, TypeError):
        return 0.0


def crud_table(table_name, display_title, hide_cols=None, fk_maps=None,
               where_clause="", where_params=None):
    st.subheader(display_title)
    query = f"SELECT * FROM {table_name}"
    if where_clause:
        query += f" WHERE {where_clause}"
    df = get_df(query, where_params)
    if df.empty:
        st.info("No hay registros.")
    else:
        display_df = df.copy()
        if hide_cols:
            display_df = display_df.drop(columns=[c for c in hide_cols if c in display_df.columns], errors='ignore')
        if fk_maps:
            for col, lkp in fk_maps.items():
                if col in display_df.columns:
                    display_df[col] = display_df[col].map(lkp).fillna(display_df[col])
        display_df = display_df.rename(columns=RELEVANCE_RENAME)
        st.dataframe(display_df, use_container_width=True, hide_index=True)
    return df


# ═══════════════════════════════════════════════════════════════════
# Chart rendering functions
# ═══════════════════════════════════════════════════════════════════

def _render_polar_and_bar_charts(data_list, title=""):
    degrees = DEGREES
    col1, col2 = st.columns(2)

    fig1 = go.Figure()
    for d in data_list:
        fig1.add_trace(go.Scatterpolar(
            r=[d[deg] for deg in degrees], theta=degrees, fill='toself', name=d['name']))
    fig1.update_layout(polar=dict(radialaxis=dict(visible=True, range=[0, 100])),
                       title=title or "Pertinencia por entidad")
    col1.plotly_chart(fig1, use_container_width=True)

    fig2 = go.Figure()
    for d in data_list:
        fig2.add_trace(go.Barpolar(
            r=[d[deg] for deg in degrees], theta=degrees, name=d['name'], marker_opacity=0.9))
    fig2.update_layout(
        polar=dict(barmode="stack", bargap=0,
                   radialaxis=dict(ticksuffix="", angle=45),
                   angularaxis=dict(direction="clockwise")),
        title="Pertinencia Profesor/Materias")
    col2.plotly_chart(fig2, use_container_width=True)

    fig3 = go.Figure()
    for d in data_list:
        fig3.add_trace(go.Bar(x=degrees, y=[d[deg] for deg in degrees], name=d['name'], opacity=0.9))
    fig3.update_layout(barmode='group', title='Pertinencia Profesor/Materia')
    st.plotly_chart(fig3, use_container_width=True)


def _render_campus_charts(data_list):
    degrees = DEGREES
    names = [d['code'] for d in data_list]

    # Row 1: Scatter polar by campus & by degree
    col1, col2 = st.columns(2)
    fig1 = go.Figure()
    for d in data_list:
        fig1.add_trace(go.Scatterpolar(
            r=[d[deg] for deg in degrees], theta=degrees, fill='toself', name=d['name']))
    fig1.update_layout(polar=dict(radialaxis=dict(visible=True, range=[0, 100])), title="Pertinencia por DES")
    col1.plotly_chart(fig1, use_container_width=True)

    fig11 = go.Figure()
    for deg in degrees:
        fig11.add_trace(go.Scatterpolar(
            r=[d[deg] for d in data_list], theta=names, fill='toself', name=deg))
    fig11.update_layout(polar=dict(radialaxis=dict(visible=True, range=[0, 100])), title="Pertinencia por Grado")
    col2.plotly_chart(fig11, use_container_width=True)

    # Row 2: Bar polar
    col1, col2 = st.columns(2)
    fig2 = go.Figure()
    for d in data_list:
        fig2.add_trace(go.Barpolar(
            r=[d[deg] for deg in degrees], theta=degrees, name=d['name'], marker_opacity=0.9))
    fig2.update_layout(polar=dict(barmode="stack", bargap=0,
                                  radialaxis=dict(ticksuffix="", angle=45),
                                  angularaxis=dict(direction="clockwise")),
                       title="Pertinencia (polar barras) por DES")
    col1.plotly_chart(fig2, use_container_width=True)

    fig21 = go.Figure()
    for deg in degrees:
        fig21.add_trace(go.Barpolar(
            r=[d[deg] for d in data_list], theta=names, name=deg, marker_opacity=0.9))
    fig21.update_layout(polar=dict(barmode="stack", bargap=0,
                                   radialaxis=dict(ticksuffix="", angle=45),
                                   angularaxis=dict(direction="clockwise")),
                        title="Pertinencia (polar barras) por Grado")
    col2.plotly_chart(fig21, use_container_width=True)

    # Row 3: Grouped bar & stacked bar
    col1, col2 = st.columns(2)
    fig3 = go.Figure()
    for d in data_list:
        fig3.add_trace(go.Bar(x=degrees, y=[d[deg] for deg in degrees], name=d['name'], opacity=0.9))
    fig3.update_layout(barmode='group', title='Pertinencia por DES')
    col1.plotly_chart(fig3, use_container_width=True)

    fig31 = go.Figure()
    for deg in degrees:
        fig31.add_trace(go.Bar(x=names, y=[d[deg] for d in data_list], name=deg))
    fig31.update_layout(barmode='stack', title='Pertinencia por Grado')
    col2.plotly_chart(fig31, use_container_width=True)

    # Row 4: Coherence bar
    fig4 = go.Figure()
    fig4.add_trace(go.Bar(x=names, y=[d['coherence'] for d in data_list], name='Coherencia', opacity=0.9))
    fig4.update_layout(title='Coherencia de Profesores', xaxis_tickangle=45, barmode='stack')
    st.plotly_chart(fig4, use_container_width=True)

    # Row 5: Coherence vs Relevance scatter
    col1, col2 = st.columns(2)
    symbols = ['circle', 'square', 'diamond', 'cross']
    fig5 = go.Figure()
    for d in data_list:
        fig5.add_trace(go.Scatter(
            x=[d[deg] for deg in degrees], y=[d['coherence']] * 4,
            mode='markers', text=degrees, name=d['name'],
            marker=dict(size=12, symbol=symbols)))
    fig5.update_layout(xaxis=dict(range=[-5, 105]), yaxis=dict(range=[-5, 105]),
                       title='Coherencia vs Pertinencia (por DES)')
    col1.plotly_chart(fig5, use_container_width=True)

    fig51 = go.Figure()
    for deg in degrees:
        fig51.add_trace(go.Scatter(
            x=[d[deg] for d in data_list], y=[d['coherence'] for d in data_list],
            mode='markers', text=names, name=deg, marker=dict(size=12)))
    fig51.update_layout(xaxis=dict(range=[-5, 105]), yaxis=dict(range=[-5, 105]),
                        title='Coherencia vs Pertinencia (por Grado)')
    col2.plotly_chart(fig51, use_container_width=True)


# ═══════════════════════════════════════════════════════════════════
# Professor detail views
# ═══════════════════════════════════════════════════════════════════

def show_professor_subjects(professor_id):
    subj_map = {r[0]: r[1] for r in get_connection().execute("SELECT id, nombre FROM subject").fetchall()}
    df = get_df("SELECT * FROM professor_subject WHERE professor_id=?", [professor_id])
    if df.empty:
        st.info("No hay materias asignadas.")
        return
    display_df = df.copy()
    display_df["subject_id"] = display_df["subject_id"].map(subj_map)
    display_df = display_df.drop(columns=["relevance", "professor_id"], errors='ignore')
    display_df = display_df.rename(columns=RELEVANCE_RENAME)
    st.dataframe(display_df, use_container_width=True, hide_index=True)

    enabled_df = df[df["enabled"] == 1]
    if enabled_df.empty:
        return
    chart_data = []
    for _, row in enabled_df.iterrows():
        subj_name = subj_map.get(row["subject_id"], str(row["subject_id"]))
        chart_data.append({
            "name": subj_name,
            "Lic.": _safe_float(row["relevance_b"]),
            "Esp.": _safe_float(row["relevance_e"]),
            "Maes.": _safe_float(row["relevance_m"]),
            "Doc.": _safe_float(row["relevance_d"])
        })
    if chart_data:
        _render_polar_and_bar_charts(chart_data, "Pertinencia Profesor/Materias")


def show_professor_degrees(professor_id):
    deg_map = lookup_map("academic_degree", val_col="title")
    area_map = lookup_map("main_area")
    disc_map = lookup_map("discipline")
    df = get_df("SELECT * FROM professor_degree WHERE professor_id=?", [professor_id])
    if df.empty:
        st.info("No hay grados registrados.")
        return
    display_df = df.copy()
    display_df["academic_degree_id"] = display_df["academic_degree_id"].map(deg_map)
    display_df["main_area_id"] = display_df["main_area_id"].map(area_map)
    display_df["discipline_id"] = display_df["discipline_id"].map(disc_map)
    display_df = display_df.drop(columns=["professor_id"], errors='ignore')
    st.dataframe(display_df, use_container_width=True, hide_index=True)


def _show_professors_by_campus(campus_id):
    profs = get_df("SELECT * FROM professor WHERE campus_id=?", [campus_id])
    if profs.empty:
        st.info("No hay profesores en este campus.")
        return
    st.dataframe(profs.drop(columns=["relevance"], errors='ignore').rename(columns=RELEVANCE_RENAME),
                 use_container_width=True, hide_index=True)

    enabled_profs = profs[profs["enabled"] == 1]
    if not enabled_profs.empty:
        chart_data = []
        for _, prof in enabled_profs.iterrows():
            coh = prof["coherence"] if prof["coherence"] else 0
            chart_data.append({
                "name": prof["name"], "code": prof["name"],
                "Lic.": _safe_float(prof["relevance_b"]),
                "Esp.": _safe_float(prof["relevance_e"]),
                "Maes.": _safe_float(prof["relevance_m"]),
                "Doc.": _safe_float(prof["relevance_d"]),
                "coherence": coh
            })
        if chart_data:
            _render_campus_charts(chart_data)

    st.markdown("---")
    prof_options = {row["id"]: row["name"] for _, row in profs.iterrows()}
    prof_id = st.selectbox("Ver detalle de profesor", options=list(prof_options.keys()),
                           format_func=lambda x: prof_options[x], key="campus_prof_detail")
    t1, t2 = st.tabs(["Materias", "Grados"])
    with t1:
        show_professor_subjects(prof_id)
    with t2:
        show_professor_degrees(prof_id)


def _show_program_detail(program_id):
    """Detailed view of a single academic program: its metrics, professors, subjects, and charts."""
    prog = get_one("SELECT * FROM academic_program WHERE id=?", [program_id])
    if not prog:
        st.warning("Programa no encontrado.")
        return

    campus_name = get_one("SELECT name FROM campus WHERE id=?", [prog['campus_id']])
    campus_name = campus_name['name'] if campus_name else '—'

    # Program summary metrics
    col1, col2, col3, col4, col5 = st.columns(5)
    col1.metric("Coherencia", prog['coherence'] if prog['coherence'] else '—')
    col2.metric("Pert. Lic.", prog['relevance_b'] if prog['relevance_b'] and prog['relevance_b'] != '[]' else '—')
    col3.metric("Pert. Esp.", prog['relevance_e'] if prog['relevance_e'] and prog['relevance_e'] != '[]' else '—')
    col4.metric("Pert. Maes.", prog['relevance_m'] if prog['relevance_m'] and prog['relevance_m'] != '[]' else '—')
    col5.metric("Pert. Doc.", prog['relevance_d'] if prog['relevance_d'] and prog['relevance_d'] != '[]' else '—')

    tab_profs, tab_subjects, tab_heatmap = st.tabs(["Profesores", "Materias", "Mapa de calor"])

    # ── Professors in this program ──
    with tab_profs:
        profs = get_df("""
            SELECT DISTINCT p.id, p.name, p.coherence, p.relevance_b, p.relevance_e,
                   p.relevance_m, p.relevance_d, p.enabled
            FROM professor p
            JOIN professor_subject ps ON ps.professor_id = p.id
            JOIN subject s ON s.id = ps.subject_id
            WHERE s.academic_program_id = ? AND ps.enabled = 1
            ORDER BY p.name
        """, [program_id])

        if profs.empty:
            st.info("No hay profesores asignados a este programa.")
        else:
            st.dataframe(profs.rename(columns=RELEVANCE_RENAME), use_container_width=True, hide_index=True)

            enabled_profs = profs[profs["enabled"] == 1]
            if not enabled_profs.empty:
                chart_data = []
                for _, p in enabled_profs.iterrows():
                    coh = p["coherence"] if p["coherence"] else 0
                    chart_data.append({
                        "name": p["name"], "code": p["name"],
                        "Lic.": _safe_float(p["relevance_b"]),
                        "Esp.": _safe_float(p["relevance_e"]),
                        "Maes.": _safe_float(p["relevance_m"]),
                        "Doc.": _safe_float(p["relevance_d"]),
                        "coherence": coh
                    })

                # Polar chart per professor
                col1, col2 = st.columns(2)
                degrees = DEGREES
                fig_polar = go.Figure()
                for d in chart_data:
                    fig_polar.add_trace(go.Scatterpolar(
                        r=[d[deg] for deg in degrees], theta=degrees,
                        fill='toself', name=d['name']))
                fig_polar.update_layout(
                    polar=dict(radialaxis=dict(visible=True, range=[0, 100])),
                    title="Pertinencia por profesor")
                col1.plotly_chart(fig_polar, use_container_width=True)

                # Coherence bar per professor
                fig_coh = go.Figure()
                fig_coh.add_trace(go.Bar(
                    x=[d['name'] for d in chart_data],
                    y=[d['coherence'] for d in chart_data],
                    marker_color='indianred', opacity=0.9))
                fig_coh.update_layout(title='Coherencia por profesor',
                                      xaxis_tickangle=45, yaxis=dict(range=[0, 105]))
                col2.plotly_chart(fig_coh, use_container_width=True)

                # Grouped bar: pertinence by professor
                fig_bar = go.Figure()
                for deg in degrees:
                    fig_bar.add_trace(go.Bar(
                        x=[d['name'] for d in chart_data],
                        y=[d[deg] for d in chart_data], name=deg))
                fig_bar.update_layout(barmode='group', title='Pertinencia por profesor',
                                      xaxis_tickangle=45)
                st.plotly_chart(fig_bar, use_container_width=True)

                # Scatter: coherence vs avg pertinence per professor
                fig_sc = go.Figure()
                for d in chart_data:
                    vals = [d[deg] for deg in degrees if d[deg] > 0]
                    avg = np.mean(vals) if vals else 0
                    fig_sc.add_trace(go.Scatter(
                        x=[avg], y=[d['coherence']],
                        mode='markers+text', text=[d['name']],
                        textposition='top center', name=d['name'],
                        marker=dict(size=14)))
                fig_sc.update_layout(
                    title='Coherencia vs Pertinencia promedio por profesor',
                    xaxis=dict(title='Pertinencia promedio', range=[-5, 105]),
                    yaxis=dict(title='Coherencia', range=[-5, 105]),
                    showlegend=False)
                st.plotly_chart(fig_sc, use_container_width=True)

    # ── Subjects in this program ──
    with tab_subjects:
        subjects = get_df("SELECT * FROM subject WHERE academic_program_id=?", [program_id])
        if subjects.empty:
            st.info("No hay materias en este programa.")
        else:
            area_map = lookup_map("main_area")
            disc_map = lookup_map("discipline")
            display_subj = subjects.copy()
            display_subj["main_area_id"] = display_subj["main_area_id"].map(area_map)
            display_subj["discipline_id"] = display_subj["discipline_id"].map(disc_map)
            st.dataframe(display_subj, use_container_width=True, hide_index=True)

            # Per-subject pertinence: get average relevance across professors for each subject
            subj_chart = []
            for _, subj in subjects.iterrows():
                ps_rows = get_df("""
                    SELECT relevance_b, relevance_e, relevance_m, relevance_d
                    FROM professor_subject WHERE subject_id=? AND enabled=1
                """, [subj["id"]])
                if ps_rows.empty:
                    continue
                rb = ps_rows["relevance_b"].apply(_safe_float)
                re_ = ps_rows["relevance_e"].apply(_safe_float)
                rm = ps_rows["relevance_m"].apply(_safe_float)
                rd = ps_rows["relevance_d"].apply(_safe_float)
                subj_chart.append({
                    "name": subj["nombre"],
                    "Lic.": round(rb[rb > 0].mean(), 1) if (rb > 0).any() else 0,
                    "Esp.": round(re_[re_ > 0].mean(), 1) if (re_ > 0).any() else 0,
                    "Maes.": round(rm[rm > 0].mean(), 1) if (rm > 0).any() else 0,
                    "Doc.": round(rd[rd > 0].mean(), 1) if (rd > 0).any() else 0,
                })

            if subj_chart:
                st.markdown("**Pertinencia promedio por materia** (promedio entre profesores que la imparten)")
                fig_subj = go.Figure()
                degrees = DEGREES
                for deg in degrees:
                    fig_subj.add_trace(go.Bar(
                        x=[s['name'] for s in subj_chart],
                        y=[s[deg] for s in subj_chart], name=deg))
                fig_subj.update_layout(barmode='group',
                                       title='Pertinencia promedio por materia',
                                       xaxis_tickangle=45)
                st.plotly_chart(fig_subj, use_container_width=True)

    # ── Heatmap: professor × subject ──
    with tab_heatmap:
        ps_data = get_df("""
            SELECT ps.professor_id, ps.subject_id,
                   ps.relevance_b, ps.relevance_e, ps.relevance_m, ps.relevance_d,
                   p.name as prof_name, s.nombre as subj_name
            FROM professor_subject ps
            JOIN professor p ON p.id = ps.professor_id
            JOIN subject s ON s.id = ps.subject_id
            WHERE s.academic_program_id = ? AND ps.enabled = 1
            ORDER BY p.name, s.nombre
        """, [program_id])

        if ps_data.empty:
            st.info("No hay datos para generar el mapa de calor.")
        else:
            degree_select = st.selectbox("Nivel de grado", DEGREES, key="heatmap_deg")
            col_map = {"Lic.": "relevance_b", "Esp.": "relevance_e",
                       "Maes.": "relevance_m", "Doc.": "relevance_d"}
            val_col = col_map[degree_select]

            ps_data["value"] = ps_data[val_col].apply(_safe_float)
            pivot = ps_data.pivot_table(index="prof_name", columns="subj_name",
                                        values="value", aggfunc="max", fill_value=0)

            fig_hm = go.Figure(data=go.Heatmap(
                z=pivot.values,
                x=pivot.columns.tolist(),
                y=pivot.index.tolist(),
                colorscale='RdYlGn',
                zmin=0, zmax=100,
                text=pivot.values,
                texttemplate="%{text:.0f}",
                colorbar=dict(title="Pertinencia")
            ))
            fig_hm.update_layout(
                title=f'Pertinencia {degree_select}: Profesor × Materia',
                xaxis_tickangle=45,
                height=max(400, len(pivot.index) * 30 + 200))
            st.plotly_chart(fig_hm, use_container_width=True)


def _show_programs_by_campus(campus_id):
    programs = get_df("SELECT * FROM academic_program WHERE campus_id=?", [campus_id])
    if programs.empty:
        st.info("No hay programas académicos.")
        return
    st.dataframe(programs.drop(columns=["relevance"], errors='ignore').rename(columns=RELEVANCE_RENAME),
                 use_container_width=True, hide_index=True)

    # Charts for programs
    chart_data = []
    for _, prog in programs.iterrows():
        coh = prog["coherence"] if prog["coherence"] else 0
        chart_data.append({
            "name": prog["name"], "code": prog["name"],
            "Lic.": _safe_float(prog["relevance_b"]),
            "Esp.": _safe_float(prog["relevance_e"]),
            "Maes.": _safe_float(prog["relevance_m"]),
            "Doc.": _safe_float(prog["relevance_d"]),
            "coherence": coh
        })
    if chart_data and any(d["Lic."] or d["Esp."] or d["Maes."] or d["Doc."] for d in chart_data):
        _render_campus_charts(chart_data)

    st.markdown("---")
    prog_options = {row["id"]: row["name"] for _, row in programs.iterrows()}
    prog_id = st.selectbox("Ver materias del programa", options=list(prog_options.keys()),
                           format_func=lambda x: prog_options[x], key="campus_prog_detail")
    subjects = get_df("SELECT * FROM subject WHERE academic_program_id=?", [prog_id])
    if subjects.empty:
        st.info("No hay materias en este programa.")
    else:
        st.dataframe(subjects.rename(columns=RELEVANCE_RENAME), use_container_width=True, hide_index=True)


# ═══════════════════════════════════════════════════════════════════
# Metrics computation
# ═══════════════════════════════════════════════════════════════════

def compare_subdisciplina(a, b):
    ret_value = 0
    for k in range(0, 6, 2):
        if a[k:k+2] != b[k:k+2]:
            ret_value = (6 - k) / 2
            break
    return ret_value


def _compute_metrics():
    conn = get_connection()
    c = conn.cursor()
    professors = c.execute("SELECT * FROM professor").fetchall()
    des_dict = {}

    for professor in professors:
        prof_id = professor['id']
        campus_id = professor['campus_id']
        degrees = c.execute("SELECT * FROM professor_degree WHERE professor_id=?", [prof_id]).fetchall()
        degrees_dict = {}
        degrees_list = []

        if campus_id not in des_dict:
            des_dict[campus_id] = [[], [], [], [], []]

        for degree in degrees:
            subdiscipline_ids = parse_id_list(degree['subdiscipline_ids'])
            codes = []
            for sid in subdiscipline_ids:
                row = c.execute("SELECT code FROM subdiscipline WHERE id=?", [sid]).fetchone()
                if row:
                    codes.append(row['code'])
            degrees_list.append(codes)
            deg_id = degree['academic_degree_id']
            if deg_id in degrees_dict:
                degrees_dict[deg_id] = degrees_dict[deg_id] + [codes]
            else:
                degrees_dict[deg_id] = [codes]

        # Coherence
        l = len(degrees_list)
        matrix = np.ones((l, l))
        for i in range(l):
            for j in range(l):
                if i == j:
                    continue
                values = []
                for a in degrees_list[i]:
                    for b in degrees_list[j]:
                        values.append(compare_subdisciplina(a, b))
                if values:
                    matrix[i][j] = matrix[j][i] = (3.0 - min(values)) / 3.0

        coherence = round(float(f"{100.0 * matrix.mean():.1f}"), 1)
        c.execute("UPDATE professor SET coherence=? WHERE id=?", [coherence, prof_id])
        if professor['enabled']:
            des_dict[campus_id][4].append(100.0 * matrix.mean())

        # Relevance per professor-subject
        prof_subjects = c.execute(
            "SELECT * FROM professor_subject WHERE professor_id=? AND enabled=1", [prof_id]).fetchall()
        max_values = [[], [], [], []]

        for ps in prof_subjects:
            subject = c.execute("SELECT * FROM subject WHERE id=?", [ps['subject_id']]).fetchone()
            if not subject:
                continue
            subj_sub_ids = parse_id_list(subject['subdiscipline_ids'])
            code_list = []
            for sid in subj_sub_ids:
                row = c.execute("SELECT code FROM subdiscipline WHERE id=?", [sid]).fetchone()
                if row:
                    code_list.append(row['code'])

            values = [[], [], [], []]
            for a in code_list:
                for key, degree in degrees_dict.items():
                    for isolated_degree in degree:
                        for subdiscipline_degree in isolated_degree:
                            values[key - 1].append(
                                round(100.0 * (3.0 - compare_subdisciplina(a, subdiscipline_degree)) / 3.0, 1))

            rel_b = max(values[0]) if values[0] else None
            rel_e = max(values[1]) if values[1] else None
            rel_m = max(values[2]) if values[2] else None
            rel_d = max(values[3]) if values[3] else None

            c.execute("""UPDATE professor_subject
                        SET relevance=?, relevance_b=?, relevance_e=?, relevance_m=?, relevance_d=?
                        WHERE id=?""",
                      [str(values),
                       str(rel_b) if rel_b is not None else '[]',
                       str(rel_e) if rel_e is not None else '[]',
                       str(rel_m) if rel_m is not None else '[]',
                       str(rel_d) if rel_d is not None else '[]',
                       ps['id']])

            if rel_b is not None: max_values[0].append(rel_b)
            if rel_e is not None: max_values[1].append(rel_e)
            if rel_m is not None: max_values[2].append(rel_m)
            if rel_d is not None: max_values[3].append(rel_d)

        # Professor-level relevance
        p_rb = round(sum(max_values[0]) / len(max_values[0]), 1) if max_values[0] else None
        p_re = round(sum(max_values[1]) / len(max_values[1]), 1) if max_values[1] else None
        p_rm = round(sum(max_values[2]) / len(max_values[2]), 1) if max_values[2] else None
        p_rd = round(sum(max_values[3]) / len(max_values[3]), 1) if max_values[3] else None

        c.execute("""UPDATE professor SET relevance_b=?, relevance_e=?, relevance_m=?, relevance_d=? WHERE id=?""",
                  [str(p_rb) if p_rb is not None else '[]',
                   str(p_re) if p_re is not None else '[]',
                   str(p_rm) if p_rm is not None else '[]',
                   str(p_rd) if p_rd is not None else '[]',
                   prof_id])

        if professor['enabled']:
            if p_rb is not None: des_dict[campus_id][0].append(p_rb)
            if p_re is not None: des_dict[campus_id][1].append(p_re)
            if p_rm is not None: des_dict[campus_id][2].append(p_rm)
            if p_rd is not None: des_dict[campus_id][3].append(p_rd)

    # Academic program-level metrics
    programs = c.execute("SELECT * FROM academic_program").fetchall()
    for prog in programs:
        pid = prog['id']
        # Get all enabled professor_subject records for subjects in this program
        ps_rows = c.execute("""
            SELECT ps.relevance_b, ps.relevance_e, ps.relevance_m, ps.relevance_d, p.coherence
            FROM professor_subject ps
            JOIN subject s ON s.id = ps.subject_id
            JOIN professor p ON p.id = ps.professor_id
            WHERE s.academic_program_id = ? AND ps.enabled = 1 AND p.enabled = 1
        """, [pid]).fetchall()

        prog_vals = [[], [], [], []]
        prog_coh = []
        seen_profs = set()
        for row in ps_rows:
            rb = _safe_float(row['relevance_b'])
            re_ = _safe_float(row['relevance_e'])
            rm = _safe_float(row['relevance_m'])
            rd = _safe_float(row['relevance_d'])
            if row['relevance_b'] and row['relevance_b'] != '[]':
                prog_vals[0].append(rb)
            if row['relevance_e'] and row['relevance_e'] != '[]':
                prog_vals[1].append(re_)
            if row['relevance_m'] and row['relevance_m'] != '[]':
                prog_vals[2].append(rm)
            if row['relevance_d'] and row['relevance_d'] != '[]':
                prog_vals[3].append(rd)

        # Coherence: average of distinct professors teaching in this program
        prof_rows = c.execute("""
            SELECT DISTINCT p.id, p.coherence
            FROM professor p
            JOIN professor_subject ps ON ps.professor_id = p.id
            JOIN subject s ON s.id = ps.subject_id
            WHERE s.academic_program_id = ? AND ps.enabled = 1 AND p.enabled = 1
        """, [pid]).fetchall()
        for pr in prof_rows:
            if pr['coherence'] is not None:
                prog_coh.append(pr['coherence'])

        pr_b = round(sum(prog_vals[0]) / len(prog_vals[0]), 1) if prog_vals[0] else None
        pr_e = round(sum(prog_vals[1]) / len(prog_vals[1]), 1) if prog_vals[1] else None
        pr_m = round(sum(prog_vals[2]) / len(prog_vals[2]), 1) if prog_vals[2] else None
        pr_d = round(sum(prog_vals[3]) / len(prog_vals[3]), 1) if prog_vals[3] else None
        pr_coh = round(sum(prog_coh) / len(prog_coh), 1) if prog_coh else 0.0

        c.execute("""UPDATE academic_program
                    SET relevance_b=?, relevance_e=?, relevance_m=?, relevance_d=?, coherence=?
                    WHERE id=?""",
                  [str(pr_b) if pr_b is not None else '[]',
                   str(pr_e) if pr_e is not None else '[]',
                   str(pr_m) if pr_m is not None else '[]',
                   str(pr_d) if pr_d is not None else '[]',
                   pr_coh, pid])

    # Campus-level metrics
    campuses = c.execute("SELECT * FROM campus").fetchall()
    for campus in campuses:
        cid = campus['id']
        if cid in des_dict:
            d = des_dict[cid]
            c_rb = round(sum(d[0]) / len(d[0]), 1) if d[0] else None
            c_re = round(sum(d[1]) / len(d[1]), 1) if d[1] else None
            c_rm = round(sum(d[2]) / len(d[2]), 1) if d[2] else None
            c_rd = round(sum(d[3]) / len(d[3]), 1) if d[3] else None
            c_coh = round(sum(d[4]) / len(d[4]), 1) if d[4] else 0.0
            c.execute("""UPDATE campus SET relevance_b=?, relevance_e=?, relevance_m=?, relevance_d=?, coherence=?
                        WHERE id=?""",
                      [str(c_rb) if c_rb is not None else '[]',
                       str(c_re) if c_re is not None else '[]',
                       str(c_rm) if c_rm is not None else '[]',
                       str(c_rd) if c_rd is not None else '[]',
                       c_coh, cid])

    conn.commit()
    conn.close()


# ═══════════════════════════════════════════════════════════════════
# CSV Import functions
# ═══════════════════════════════════════════════════════════════════

def _import_disciplines(uploaded_file):
    conn = get_connection()
    c = conn.cursor()
    content = uploaded_file.read().decode('utf-8')
    reader = csv.DictReader(io.StringIO(content))
    for row in reader:
        existing = c.execute("SELECT id FROM main_area WHERE code=?", [row['IdArea']]).fetchone()
        if not existing:
            c.execute("INSERT INTO main_area (code, name) VALUES (?, ?)", [row['IdArea'], row['Area']])
            main_area_id = c.lastrowid
        else:
            main_area_id = existing['id']

        existing = c.execute("SELECT id FROM discipline WHERE code=?", [row['IdDisciplina']]).fetchone()
        if not existing:
            c.execute("INSERT INTO discipline (main_area_id, code, name) VALUES (?, ?, ?)",
                      [main_area_id, row['IdDisciplina'], row['Disciplina']])
            discipline_id = c.lastrowid
        else:
            discipline_id = existing['id']

        existing = c.execute("SELECT id FROM subdiscipline WHERE code=?", [row['IdSubDisciplina']]).fetchone()
        if not existing:
            c.execute("INSERT INTO subdiscipline (discipline_id, code, name) VALUES (?, ?, ?)",
                      [discipline_id, row['IdSubDisciplina'], row['SubDisciplina']])
    conn.commit()
    conn.close()


def _fill_academic_degrees():
    conn = get_connection()
    c = conn.cursor()
    for title in ['Licenciatura', 'Especialidad', 'Maestría', 'Doctorado']:
        existing = c.execute("SELECT id FROM academic_degree WHERE title=?", [title]).fetchone()
        if not existing:
            c.execute("INSERT INTO academic_degree (title) VALUES (?)", [title])
    conn.commit()
    conn.close()


def _import_degrees(uploaded_file):
    conn = get_connection()
    c = conn.cursor()
    content = uploaded_file.read().decode('utf-8')
    reader = csv.DictReader(io.StringIO(content))
    campus_id = None
    professor_id = None

    for row in reader:
        if row.get('DES', '').strip():
            existing = c.execute("SELECT id FROM campus WHERE name=?", [row['DES']]).fetchone()
            if not existing:
                c.execute("INSERT INTO campus (name) VALUES (?)", [row['DES']])
                campus_id = c.lastrowid
                c.execute("INSERT INTO academic_program (name, campus_id) VALUES (?, ?)", ['Único', campus_id])
            else:
                campus_id = existing['id']

            name = f"{row['Nombre']} {row['Paterno']} {row['Materno']}"
            existing = c.execute("SELECT id FROM professor WHERE name=?", [name]).fetchone()
            if not existing:
                c.execute("INSERT INTO professor (name, campus_id) VALUES (?, ?)", [name, campus_id])
                professor_id = c.lastrowid
            else:
                professor_id = existing['id']

        deg_row = c.execute("SELECT id FROM academic_degree WHERE title=?", [row['Grado']]).fetchone()
        academic_degree_id = deg_row['id'] if deg_row else None

        existing = c.execute(
            "SELECT id FROM professor_degree WHERE professor_id=? AND academic_degree_id=? AND description=?",
            [professor_id, academic_degree_id, row['TituloGrado']]).fetchone()

        if not existing:
            main_area = c.execute("SELECT id FROM main_area WHERE code=?", [row['Area1']]).fetchone()
            discipline = c.execute("SELECT id FROM discipline WHERE code=?", [row['Disciplina1']]).fetchone()
            subdiscipline = c.execute("SELECT id FROM subdiscipline WHERE code=?", [row['Subdisciplina1']]).fetchone()
            subdiscipline_list = [subdiscipline['id']] if subdiscipline else []

            if row.get('Subdisciplina2', '').strip():
                s2 = c.execute("SELECT id FROM subdiscipline WHERE code=?", [row['Subdisciplina2']]).fetchone()
                if s2:
                    subdiscipline_list.append(s2['id'])
                if row.get('Subdisciplina3', '').strip():
                    s3 = c.execute("SELECT id FROM subdiscipline WHERE code=?", [row['Subdisciplina3']]).fetchone()
                    if s3:
                        subdiscipline_list.append(s3['id'])

            c.execute("""INSERT INTO professor_degree
                        (professor_id, academic_degree_id, description, main_area_id, discipline_id, subdiscipline_ids)
                        VALUES (?, ?, ?, ?, ?, ?)""",
                      [professor_id, academic_degree_id, row['TituloGrado'],
                       main_area['id'] if main_area else None,
                       discipline['id'] if discipline else None,
                       encode_id_list(subdiscipline_list)])
    conn.commit()
    conn.close()


def _import_subjects(uploaded_file):
    conn = get_connection()
    c = conn.cursor()
    content = uploaded_file.read().decode('utf-8')
    reader = csv.DictReader(io.StringIO(content))
    campus_id = None
    professor_id = None

    for row in reader:
        if row.get('N', '').strip():
            existing = c.execute("SELECT id FROM campus WHERE name=?", [row['DES']]).fetchone()
            if not existing:
                st.warning(f"Campus no encontrado: {row['DES']}")
                continue
            campus_id = existing['id']

            name = f"{row['Nombre']} {row['Paterno']} {row['Materno']}"
            existing = c.execute("SELECT id FROM professor WHERE name=?", [name]).fetchone()
            if not existing:
                st.warning(f"Profesor no encontrado: {name}")
                continue
            professor_id = existing['id']

        subject_code = row.get('IdAsignatura', '').strip()
        if not subject_code:
            continue

        existing = c.execute("SELECT id FROM subject WHERE code=?", [subject_code]).fetchone()
        if not existing:
            main_area = c.execute("SELECT id FROM main_area WHERE code=?", [row['Area1']]).fetchone()
            discipline = c.execute("SELECT id FROM discipline WHERE code=?", [row['Disciplina1']]).fetchone()
            subdiscipline = c.execute("SELECT id FROM subdiscipline WHERE code=?", [row['Subdisciplina1']]).fetchone()
            subdiscipline_list = [subdiscipline['id']] if subdiscipline else []

            if row.get('Subdisciplina2', '').strip():
                s2 = c.execute("SELECT id FROM subdiscipline WHERE code=?", [row['Subdisciplina2']]).fetchone()
                if s2:
                    subdiscipline_list.append(s2['id'])
                if row.get('Subdisciplina3', '').strip():
                    s3 = c.execute("SELECT id FROM subdiscipline WHERE code=?", [row['Subdisciplina3']]).fetchone()
                    if s3:
                        subdiscipline_list.append(s3['id'])

            prog = c.execute("SELECT id FROM academic_program WHERE name=? AND campus_id=?",
                             [row['Programa'], campus_id]).fetchone()
            if not prog:
                c.execute("INSERT INTO academic_program (name, campus_id) VALUES (?, ?)",
                          [row['Programa'], campus_id])
                prog_id = c.lastrowid
            else:
                prog_id = prog['id']

            c.execute("""INSERT INTO subject
                        (code, nombre, academic_program_id, main_area_id, discipline_id, subdiscipline_ids)
                        VALUES (?, ?, ?, ?, ?, ?)""",
                      [subject_code, row['Asignatura'], prog_id,
                       main_area['id'] if main_area else None,
                       discipline['id'] if discipline else None,
                       encode_id_list(subdiscipline_list)])
            subject_id = c.lastrowid
        else:
            subject_id = existing['id']

        existing_ps = c.execute(
            "SELECT id FROM professor_subject WHERE professor_id=? AND subject_id=?",
            [professor_id, subject_id]).fetchone()
        if not existing_ps:
            c.execute("INSERT INTO professor_subject (professor_id, subject_id) VALUES (?, ?)",
                      [professor_id, subject_id])
    conn.commit()
    conn.close()


def _import_base_datos(uploaded_file):
    """Import from Base-de-datos-oct-2025.csv format.
    Positional columns: 0-Paterno, 1-Materno, 2-Nombre, 3-DES, 4-N,
    5-IdAsignatura, 6-Asignatura, 7-Programa, 8-(counter),
    then groups of 4: [area_name, area_code, discipline_code, subdiscipline_code]
    starting at column 9, up to 17 groups.
    """
    conn = get_connection()
    c = conn.cursor()
    content = uploaded_file.read().decode('utf-8-sig')  # handle BOM
    reader = csv.reader(io.StringIO(content))
    header = next(reader)  # skip header

    campus_id = None
    professor_id = None

    for cols in reader:
        # Pad to avoid index errors
        while len(cols) < 77:
            cols.append('')

        paterno = cols[0].strip()
        materno = cols[1].strip()
        nombre = cols[2].strip()
        des = cols[3].strip()
        n = cols[4].strip()
        id_asignatura = cols[5].strip()
        asignatura = cols[6].strip()
        programa = cols[7].strip()

        # New professor block when N is not empty
        if n:
            existing = c.execute("SELECT id FROM campus WHERE name=?", [des]).fetchone()
            if not existing:
                c.execute("INSERT INTO campus (name) VALUES (?)", [des])
                campus_id = c.lastrowid
                c.execute("INSERT INTO academic_program (name, campus_id) VALUES (?, ?)", ['Único', campus_id])
            else:
                campus_id = existing['id']

            full_name = f"{nombre} {paterno} {materno}"
            existing = c.execute("SELECT id FROM professor WHERE name=?", [full_name]).fetchone()
            if not existing:
                c.execute("INSERT INTO professor (name, campus_id) VALUES (?, ?)", [full_name, campus_id])
                professor_id = c.lastrowid
            else:
                professor_id = existing['id']

        if not id_asignatura:
            continue

        # Parse all subdiscipline groups (up to 17, each group of 4 starting at col 9)
        subdiscipline_list = []
        main_area_id = None
        discipline_id = None

        for g in range(17):
            base = 9 + g * 4
            area_name = cols[base].strip() if base < len(cols) else ''
            area_code = cols[base + 1].strip() if base + 1 < len(cols) else ''
            disc_code = cols[base + 2].strip() if base + 2 < len(cols) else ''
            subdisc_code = cols[base + 3].strip() if base + 3 < len(cols) else ''

            if not subdisc_code:
                continue

            # Ensure area/discipline/subdiscipline exist
            area_row = c.execute("SELECT id FROM main_area WHERE code=?", [area_code]).fetchone()
            if area_row:
                if main_area_id is None:
                    main_area_id = area_row['id']

            disc_row = c.execute("SELECT id FROM discipline WHERE code=?", [disc_code]).fetchone()
            if disc_row:
                if discipline_id is None:
                    discipline_id = disc_row['id']

            subdisc_row = c.execute("SELECT id FROM subdiscipline WHERE code=?", [subdisc_code]).fetchone()
            if subdisc_row and subdisc_row['id'] not in subdiscipline_list:
                subdiscipline_list.append(subdisc_row['id'])

        # Insert or find subject
        existing = c.execute("SELECT id FROM subject WHERE code=?", [id_asignatura]).fetchone()
        if not existing:
            prog = c.execute("SELECT id FROM academic_program WHERE name=? AND campus_id=?",
                             [programa, campus_id]).fetchone()
            if not prog:
                c.execute("INSERT INTO academic_program (name, campus_id) VALUES (?, ?)",
                          [programa, campus_id])
                prog_id = c.lastrowid
            else:
                prog_id = prog['id']

            c.execute("""INSERT INTO subject
                        (code, nombre, academic_program_id, main_area_id, discipline_id, subdiscipline_ids)
                        VALUES (?, ?, ?, ?, ?, ?)""",
                      [id_asignatura, asignatura, prog_id, main_area_id, discipline_id,
                       encode_id_list(subdiscipline_list)])
            subject_id = c.lastrowid
        else:
            subject_id = existing['id']

        # Professor-subject assignment
        existing_ps = c.execute(
            "SELECT id FROM professor_subject WHERE professor_id=? AND subject_id=?",
            [professor_id, subject_id]).fetchone()
        if not existing_ps:
            c.execute("INSERT INTO professor_subject (professor_id, subject_id) VALUES (?, ?)",
                      [professor_id, subject_id])

    conn.commit()
    conn.close()


# ═══════════════════════════════════════════════════════════════════
# SIDEBAR NAVIGATION & PAGE ROUTING
# ═══════════════════════════════════════════════════════════════════

PAGES = {
    "Inicio": "home",
    "DES (Campus)": "mgmt_campuses",
    "Unidades Académicas (Gráficas)": "graphics_campuses",
    "Programas Académicos": "mgmt_programs",
    "Profesores": "mgmt_professors",
    "Materias": "mgmt_subjects",
    "Profesores - Grados": "mgmt_prof_degrees",
    "Profesores - Materias": "mgmt_prof_subjects",
    "Áreas": "mgmt_areas",
    "Disciplinas": "mgmt_disciplines",
    "Subdisciplinas": "mgmt_subdisciplines",
    "Grados Académicos": "mgmt_degrees",
    "Ejecutar Métricas": "compute_metrics",
    "Importar CSVs": "import_csvs",
    "Verificar Datos": "verify",
}

st.sidebar.title("UAT - Coherencia y Pertinencia")
page = st.sidebar.radio("Navegación", list(PAGES.keys()))
selected = PAGES[page]

# ─── PAGE: Home ───
if selected == "home":
    st.title("Congruencia y Pertinencia Disciplinar")
    st.markdown("Sistema de análisis de coherencia y pertinencia disciplinar para la Universidad Autónoma de Tamaulipas.")

    st.markdown("""
---

### ¿Qué mide este sistema?

Este sistema evalúa qué tan adecuada es la formación académica de un profesor para impartir las materias que le son asignadas, a través de dos métricas:

**Coherencia** — Mide la consistencia de la formación académica del profesor. Un profesor con alta coherencia tiene grados académicos (licenciatura, especialidad, maestría, doctorado) en áreas disciplinares relacionadas entre sí. Un profesor con baja coherencia tiene formación en áreas muy distintas.

**Pertinencia** — Mide qué tan alineada está la formación del profesor con el contenido de las materias que imparte. Se calcula por separado para cada nivel de grado académico:

- **Pert. Lic.** — ¿Qué tan relevante es la formación de *licenciatura* del profesor para la materia?
- **Pert. Esp.** — ¿Qué tan relevante es la formación de *especialidad* del profesor para la materia?
- **Pert. Maes.** — ¿Qué tan relevante es la formación de *maestría* del profesor para la materia?
- **Pert. Doc.** — ¿Qué tan relevante es la formación de *doctorado* del profesor para la materia?

Ambas métricas se calculan comparando los códigos de subdisciplina de la formación del profesor contra los de las materias asignadas, y se agregan a nivel de profesor, programa académico y unidad académica (DES).

---
""")

    conn = get_connection()
    stats = {
        "Profesores": conn.execute("SELECT COUNT(*) FROM professor").fetchone()[0],
        "Materias": conn.execute("SELECT COUNT(*) FROM subject").fetchone()[0],
        "DES (Campus)": conn.execute("SELECT COUNT(*) FROM campus").fetchone()[0],
        "Programas Académicos": conn.execute("SELECT COUNT(*) FROM academic_program").fetchone()[0],
    }
    conn.close()
    cols = st.columns(4)
    for i, (label, val) in enumerate(stats.items()):
        cols[i].metric(label, val)

    # Overview charts
    campuses = get_df("SELECT * FROM campus")
    if not campuses.empty and campuses["coherence"].notna().any():
        st.markdown("---")
        st.subheader("Resumen por Unidad Académica (DES)")

        chart_data = []
        for _, campus in campuses.iterrows():
            coh = campus["coherence"] if campus["coherence"] else 0
            chart_data.append({
                "name": campus["name"],
                "code": campus["code"] or campus["name"],
                "Lic.": _safe_float(campus["relevance_b"]),
                "Esp.": _safe_float(campus["relevance_e"]),
                "Maes.": _safe_float(campus["relevance_m"]),
                "Doc.": _safe_float(campus["relevance_d"]),
                "coherence": coh
            })

        # Summary bar chart: all campuses side by side
        degrees = DEGREES
        names = [d['code'] for d in chart_data]

        col1, col2 = st.columns(2)
        fig_bar = go.Figure()
        for deg in degrees:
            fig_bar.add_trace(go.Bar(x=names, y=[d[deg] for d in chart_data], name=deg))
        fig_bar.update_layout(barmode='group', title='Pertinencia por DES',
                              xaxis_tickangle=45, yaxis=dict(range=[0, 105]))
        col1.plotly_chart(fig_bar, use_container_width=True)

        fig_coh = go.Figure()
        fig_coh.add_trace(go.Bar(x=names, y=[d['coherence'] for d in chart_data],
                                 name='Coherencia', opacity=0.9,
                                 marker_color='indianred'))
        fig_coh.update_layout(title='Coherencia por DES', xaxis_tickangle=45,
                              yaxis=dict(range=[0, 105]))
        col2.plotly_chart(fig_coh, use_container_width=True)

        # Scatter: coherence vs avg pertinencia
        fig_scatter = go.Figure()
        for d in chart_data:
            avg_pert = np.mean([d[deg] for deg in degrees if d[deg] > 0]) if any(d[deg] > 0 for deg in degrees) else 0
            fig_scatter.add_trace(go.Scatter(
                x=[avg_pert], y=[d['coherence']],
                mode='markers+text', text=[d['code']], textposition='top center',
                name=d['name'], marker=dict(size=14)))
        fig_scatter.update_layout(
            title='Coherencia vs Pertinencia promedio',
            xaxis=dict(title='Pertinencia promedio', range=[-5, 105]),
            yaxis=dict(title='Coherencia', range=[-5, 105]),
            showlegend=False)
        st.plotly_chart(fig_scatter, use_container_width=True)

# ─── MANAGEMENT PAGES ───
elif selected == "mgmt_areas":
    crud_table("main_area", "Áreas")

elif selected == "mgmt_disciplines":
    area_map = lookup_map("main_area", "id", "name")
    crud_table("discipline", "Disciplinas", fk_maps={"main_area_id": area_map})

elif selected == "mgmt_subdisciplines":
    disc_map = {r[0]: f"{r[1]} {r[2]}" for r in get_connection().execute(
        "SELECT id, code, name FROM discipline").fetchall()}
    crud_table("subdiscipline", "Subdisciplinas", fk_maps={"discipline_id": disc_map})

elif selected == "mgmt_degrees":
    crud_table("academic_degree", "Grados Académicos")

elif selected == "mgmt_subjects":
    st.subheader("Materias")
    area_map = lookup_map("main_area")
    disc_map = lookup_map("discipline")
    prog_map = lookup_map("academic_program")
    df = get_df("SELECT * FROM subject")
    if not df.empty:
        display_df = df.copy()
        display_df["main_area_id"] = display_df["main_area_id"].map(area_map)
        display_df["discipline_id"] = display_df["discipline_id"].map(disc_map)
        display_df["academic_program_id"] = display_df["academic_program_id"].map(prog_map)
        st.dataframe(display_df, use_container_width=True, hide_index=True)

        st.markdown("---")
        st.markdown("**Habilitar/Deshabilitar materia en todas sus asignaciones**")
        subject_options = {row["id"]: f"{row['code']} - {row['nombre']}" for _, row in df.iterrows()}
        subject_id = st.selectbox("Seleccionar materia", options=list(subject_options.keys()),
                                  format_func=lambda x: subject_options[x])
        col1, col2 = st.columns(2)
        if col1.button("Habilitar todas"):
            execute("UPDATE professor_subject SET enabled=1 WHERE subject_id=?", [subject_id])
            st.success("Materia habilitada en todas sus ocurrencias.")
            st.rerun()
        if col2.button("Deshabilitar todas"):
            execute("UPDATE professor_subject SET enabled=0 WHERE subject_id=?", [subject_id])
            st.success("Materia deshabilitada en todas sus ocurrencias.")
            st.rerun()
    else:
        st.info("No hay materias.")

elif selected == "mgmt_programs":
    campus_map = lookup_map("campus")
    df = crud_table("academic_program", "Programas Académicos",
                    hide_cols=["relevance"], fk_maps={"campus_id": campus_map})

    if not df.empty:
        has_metrics = df[df["coherence"].notna() & (df["coherence"] > 0)]

        # ── Comparison charts ──
        if not has_metrics.empty:
            st.markdown("---")
            st.subheader("Comparación entre Programas Académicos")

            campus_options = {"all": "Todos"} | {cid: cname for cid, cname in campus_map.items()
                                                  if cid in df["campus_id"].values}
            selected_campus = st.selectbox("Filtrar por DES", options=list(campus_options.keys()),
                                           format_func=lambda x: campus_options[x],
                                           key="prog_campus_filter")
            if selected_campus != "all":
                filtered = has_metrics[has_metrics["campus_id"] == selected_campus]
            else:
                filtered = has_metrics

            if not filtered.empty:
                chart_data = []
                for _, prog in filtered.iterrows():
                    coh = prog["coherence"] if prog["coherence"] else 0
                    chart_data.append({
                        "name": prog["name"], "code": prog["name"],
                        "Lic.": _safe_float(prog["relevance_b"]),
                        "Esp.": _safe_float(prog["relevance_e"]),
                        "Maes.": _safe_float(prog["relevance_m"]),
                        "Doc.": _safe_float(prog["relevance_d"]),
                        "coherence": coh
                    })
                _render_campus_charts(chart_data)

        # ── Program detail drill-down ──
        st.markdown("---")
        st.subheader("Detalle de Programa Académico")
        prog_options = {row["id"]: f"{row['name']} ({campus_map.get(row['campus_id'], '')})"
                        for _, row in df.iterrows()}
        prog_id = st.selectbox("Seleccionar programa", options=list(prog_options.keys()),
                               format_func=lambda x: prog_options[x], key="prog_detail_select")
        _show_program_detail(prog_id)

elif selected == "mgmt_professors":
    st.subheader("Profesores")
    campus_map = lookup_map("campus")
    df = get_df("SELECT * FROM professor")
    if not df.empty:
        display_df = df.copy()
        display_df["campus_id"] = display_df["campus_id"].map(campus_map)
        display_df = display_df.drop(columns=["relevance"], errors='ignore')
        display_df = display_df.rename(columns=RELEVANCE_RENAME)
        st.dataframe(display_df, use_container_width=True, hide_index=True)

        # Distribution charts
        enabled = df[df["enabled"] == 1]
        if enabled["coherence"].notna().any():
            st.markdown("---")
            st.subheader("Distribución de métricas")

            col1, col2 = st.columns(2)

            # Coherence histogram
            coh_vals = enabled["coherence"].dropna()
            fig_hist = go.Figure()
            fig_hist.add_trace(go.Histogram(x=coh_vals, nbinsx=20, name='Coherencia',
                                            marker_color='indianred', opacity=0.8))
            fig_hist.update_layout(title='Distribución de Coherencia',
                                   xaxis_title='Coherencia', yaxis_title='Frecuencia')
            col1.plotly_chart(fig_hist, use_container_width=True)

            # Pertinencia histograms overlaid
            fig_pert = go.Figure()
            colors = ['#636EFA', '#EF553B', '#00CC96', '#AB63FA']
            for deg_label, col_name, color in zip(DEGREES,
                    ['relevance_b', 'relevance_e', 'relevance_m', 'relevance_d'], colors):
                vals = enabled[col_name].apply(_safe_float)
                vals = vals[vals > 0]
                if not vals.empty:
                    fig_pert.add_trace(go.Histogram(x=vals, nbinsx=20, name=deg_label,
                                                    marker_color=color, opacity=0.6))
            fig_pert.update_layout(title='Distribución de Pertinencia',
                                   xaxis_title='Pertinencia', yaxis_title='Frecuencia',
                                   barmode='overlay')
            col2.plotly_chart(fig_pert, use_container_width=True)

            # Box plot
            box_data = []
            for deg_label, col_name in zip(DEGREES,
                    ['relevance_b', 'relevance_e', 'relevance_m', 'relevance_d']):
                vals = enabled[col_name].apply(_safe_float)
                vals = vals[vals > 0]
                if not vals.empty:
                    box_data.append(go.Box(y=vals, name=deg_label))
            if coh_vals.any():
                box_data.append(go.Box(y=coh_vals, name='Coherencia'))
            if box_data:
                fig_box = go.Figure(data=box_data)
                fig_box.update_layout(title='Comparación de métricas (Box plot)',
                                      yaxis_title='Valor')
                st.plotly_chart(fig_box, use_container_width=True)

        st.markdown("---")
        prof_options = {row["id"]: row["name"] for _, row in df.iterrows()}
        prof_id = st.selectbox("Ver detalles del profesor", options=list(prof_options.keys()),
                               format_func=lambda x: prof_options[x])
        tab1, tab2 = st.tabs(["Materias asignadas", "Grados académicos"])
        with tab1:
            show_professor_subjects(prof_id)
        with tab2:
            show_professor_degrees(prof_id)
    else:
        st.info("No hay profesores.")

elif selected == "mgmt_prof_degrees":
    prof_map = lookup_map("professor")
    deg_map = lookup_map("academic_degree", val_col="title")
    area_map = lookup_map("main_area")
    disc_map = lookup_map("discipline")
    crud_table("professor_degree", "Grados por Profesor",
               fk_maps={"professor_id": prof_map, "academic_degree_id": deg_map,
                        "main_area_id": area_map, "discipline_id": disc_map})

elif selected == "mgmt_prof_subjects":
    prof_map = lookup_map("professor")
    subj_map = {r[0]: r[1] for r in get_connection().execute("SELECT id, nombre FROM subject").fetchall()}
    st.subheader("Materias por Profesor")
    df = get_df("SELECT * FROM professor_subject")
    if not df.empty:
        display_df = df.copy()
        display_df["professor_id"] = display_df["professor_id"].map(prof_map)
        display_df["subject_id"] = display_df["subject_id"].map(subj_map)
        display_df = display_df.drop(columns=["relevance"], errors='ignore')
        display_df = display_df.rename(columns=RELEVANCE_RENAME)
        st.dataframe(display_df, use_container_width=True, hide_index=True)
    else:
        st.info("No hay registros.")

elif selected == "mgmt_campuses":
    df = crud_table("campus", "DES (Campus)", hide_cols=["relevance"])
    if not df.empty and df["coherence"].notna().any():
        chart_data = []
        for _, campus in df.iterrows():
            coh = campus["coherence"] if campus["coherence"] else 0
            chart_data.append({
                "name": campus["name"],
                "code": campus["code"] or campus["name"],
                "Lic.": _safe_float(campus["relevance_b"]),
                "Esp.": _safe_float(campus["relevance_e"]),
                "Maes.": _safe_float(campus["relevance_m"]),
                "Doc.": _safe_float(campus["relevance_d"]),
                "coherence": coh
            })
        if any(d["Lic."] or d["Esp."] or d["Maes."] or d["Doc."] for d in chart_data):
            st.markdown("---")
            _render_campus_charts(chart_data)

# ─── PAGE: Graphics - Campuses Dashboard ───
elif selected == "graphics_campuses":
    st.title("Unidades Académicas - Dashboard")
    campuses = get_df("SELECT * FROM campus")
    if campuses.empty:
        st.warning("No hay campus registrados.")
    else:
        st.subheader("Campus (DES)")
        st.dataframe(campuses.drop(columns=["relevance"], errors='ignore').rename(columns=RELEVANCE_RENAME),
                     use_container_width=True, hide_index=True)

        chart_data = []
        for _, campus in campuses.iterrows():
            coh = campus["coherence"] if campus["coherence"] else 0
            chart_data.append({
                "name": campus["name"],
                "code": campus["code"] or campus["name"],
                "Lic.": _safe_float(campus["relevance_b"]),
                "Esp.": _safe_float(campus["relevance_e"]),
                "Maes.": _safe_float(campus["relevance_m"]),
                "Doc.": _safe_float(campus["relevance_d"]),
                "coherence": coh
            })
        if chart_data:
            _render_campus_charts(chart_data)

        st.markdown("---")
        st.subheader("Detalle por Campus")
        campus_options = {row["id"]: row["name"] for _, row in campuses.iterrows()}
        campus_id = st.selectbox("Seleccionar Campus", options=list(campus_options.keys()),
                                 format_func=lambda x: campus_options[x])
        tab1, tab2 = st.tabs(["Profesores", "Programas Académicos"])
        with tab1:
            _show_professors_by_campus(campus_id)
        with tab2:
            _show_programs_by_campus(campus_id)

# ─── PAGE: Compute Metrics ───
elif selected == "compute_metrics":
    st.title("Computar Métricas")
    st.markdown("Calcula coherencia y pertinencia para todos los profesores, materias y campus.")
    if st.button("Ejecutar cómputo de métricas", type="primary"):
        with st.spinner("Calculando métricas..."):
            _compute_metrics()
        st.success("Cómputo exitoso.")
        st.rerun()

# ─── PAGE: Import CSVs ───
elif selected == "import_csvs":
    st.title("Importar Datos desde CSV")

    # ── Quick import from default files ──
    st.subheader("Importación rápida")
    st.markdown("Importa todos los datos desde los archivos predeterminados en `uploads/`:")
    st.markdown("""
- `uploads/Disciplina.csv` — Áreas, Disciplinas, Subdisciplinas
- `uploads/Grados.csv` — Profesores y sus grados académicos
- `uploads/Base-de-datos-oct-2025.csv` — Materias y asignaciones (hasta 17 subdisciplinas)
""")
    if st.button("Importar CSVs predeterminados y calcular métricas", type="primary"):
        app_dir = os.path.dirname(__file__)
        disc_path = os.path.join(app_dir, "uploads", "Disciplina.csv")
        grados_path = os.path.join(app_dir, "uploads", "Grados.csv")
        base_path = os.path.join(app_dir, "uploads", "Base-de-datos-oct-2025.csv")

        missing = [p for p in [disc_path, grados_path, base_path] if not os.path.exists(p)]
        if missing:
            for m in missing:
                st.error(f"Archivo no encontrado: {m}")
        else:
            with st.spinner("1/4 — Importando disciplinas..."):
                with open(disc_path, 'rb') as f:
                    _import_disciplines(f)
            with st.spinner("2/4 — Creando grados académicos..."):
                _fill_academic_degrees()
            with st.spinner("3/4 — Importando grados de profesores..."):
                with open(grados_path, 'rb') as f:
                    _import_degrees(f)
            with st.spinner("4/4 — Importando materias y asignaciones..."):
                with open(base_path, 'rb') as f:
                    _import_base_datos(f)
            with st.spinner("Calculando métricas..."):
                _compute_metrics()
            st.success("Importación y cómputo de métricas completados.")
            st.rerun()

    st.markdown("---")
    st.subheader("Importación individual")
    tab1, tab2, tab3, tab4, tab5 = st.tabs([
        "Disciplinas (Áreas/Disciplinas/Subdisciplinas)",
        "Grados Académicos (predeterminados)",
        "Grados de Profesores",
        "Materias y Asignaciones",
        "Base de Datos (Oct 2025)"
    ])
    with tab1:
        st.markdown("**Formato:** `IdArea, Area, IdDisciplina, Disciplina, IdSubDisciplina, SubDisciplina`")
        uploaded = st.file_uploader("Subir Disciplina.csv", type="csv", key="disc_csv")
        if uploaded and st.button("Importar Disciplinas"):
            with st.spinner("Importando..."):
                _import_disciplines(uploaded)
            st.success("Importación completada.")
            st.rerun()
    with tab2:
        st.markdown("Crea los 4 grados académicos: Licenciatura, Especialidad, Maestría, Doctorado")
        if st.button("Crear Grados Académicos"):
            _fill_academic_degrees()
            st.success("Grados académicos creados.")
            st.rerun()
    with tab3:
        st.markdown("**Formato:** `Paterno, Materno, Nombre, DES, N, Grado, TituloGrado, NN, Area1, Disciplina1, Subdisciplina1, ...`")
        uploaded = st.file_uploader("Subir Grados.csv", type="csv", key="grados_csv")
        if uploaded and st.button("Importar Grados"):
            with st.spinner("Importando..."):
                _import_degrees(uploaded)
            st.success("Importación completada.")
            st.rerun()
    with tab4:
        st.markdown("**Formato:** `Paterno, Materno, Nombre, DES, N, IdAsignatura, Asignatura, Programa, ...`")
        uploaded = st.file_uploader("Subir Materias.csv", type="csv", key="materias_csv")
        if uploaded and st.button("Importar Materias"):
            with st.spinner("Importando..."):
                _import_subjects(uploaded)
            st.success("Importación completada.")
            st.rerun()
    with tab5:
        st.markdown("**Base de datos Oct 2025** — Formato con hasta 17 subdisciplinas por materia.")
        st.markdown("Requiere que las Disciplinas y los Grados de Profesores ya estén importados.")
        uploaded = st.file_uploader("Subir Base-de-datos-oct-2025.csv", type="csv", key="base_csv")
        if uploaded and st.button("Importar Base de Datos"):
            with st.spinner("Importando..."):
                _import_base_datos(uploaded)
            st.success("Importación completada.")
            st.rerun()

# ─── PAGE: Verify Data ───
elif selected == "verify":
    st.title("Verificar Datos")
    st.subheader("Áreas sin disciplinas")
    orphan_areas = get_df("""
        SELECT ma.id, ma.code, ma.name FROM main_area ma
        LEFT JOIN discipline d ON d.main_area_id = ma.id
        WHERE d.id IS NULL
    """)
    if orphan_areas.empty:
        st.success("Todas las áreas tienen al menos una disciplina.")
    else:
        st.warning(f"{len(orphan_areas)} área(s) sin disciplinas:")
        st.dataframe(orphan_areas, use_container_width=True, hide_index=True)

    st.subheader("Disciplinas sin subdisciplinas")
    orphan_disc = get_df("""
        SELECT d.id, d.code, d.name FROM discipline d
        LEFT JOIN subdiscipline s ON s.discipline_id = d.id
        WHERE s.id IS NULL
    """)
    if orphan_disc.empty:
        st.success("Todas las disciplinas tienen al menos una subdisciplina.")
    else:
        st.warning(f"{len(orphan_disc)} disciplina(s) sin subdisciplinas:")
        st.dataframe(orphan_disc, use_container_width=True, hide_index=True)
