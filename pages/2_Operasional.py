"""Mengelola data historis dan menampilkan prediksi enam bulan setelah data terakhir.
Admin memeriksa dan mengonfirmasi data sebelum disimpan pada Google Sheets.
Model dilatih ulang menggunakan konfigurasi hasil penelitian tanpa tuning ulang."""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from utils.styling import inject_global_css, page_header, section_heading, metric_card, format_rupiah, format_bulan, PALET
from utils.auth import require_login
from utils.model_utils import load_model_config, refit_semua_komponen
from utils.sheets import (
    baca_data_historis, tambah_data_baru, validasi_periode_baru,
    hapus_data_terakhir, periode_maksimal_input, ubah_data_historis,
    BATAS_HISTORI_PENELITIAN,
)

inject_global_css()
require_login()

page_header(
    "Operasional & Forecast",
    "Data historis terbaru dan peramalan rolling 6 bulan ke depan.",
)


try:
    # Membaca histori operasional dari Google Sheets.
    df_historis = baca_data_historis()
    # Membaca jenis model dan hyperparameter hasil penelitian.
    model_config = load_model_config()
except Exception as exc:
    st.markdown(
        f'<div class="alert-warn">Gagal memuat data/koneksi: {exc}</div>',
        unsafe_allow_html=True,
    )
    st.stop()

periode_terakhir = df_historis["Periode"].max()
periode_maksimal = periode_maksimal_input()
ada_periode_masa_depan = bool((df_historis["Periode"] > periode_maksimal).any())


section_heading("Data historis terbaru")

# Mengambil nilai ketiga komponen pada bulan terakhir untuk kartu ringkasan.
baris_terakhir = df_historis[df_historis["Periode"] == periode_terakhir].iloc[0]

kartu_data = [
    ("Periode terakhir", format_bulan(periode_terakhir), f"{len(df_historis)} observasi total", False),
    ("Giro", format_rupiah(baris_terakhir['Giro']), "", True),
    ("Tabungan", format_rupiah(baris_terakhir['Tabungan']), "", True),
    ("Deposito", format_rupiah(baris_terakhir['Deposito']), "", True),
]
grid_html = '<div style="display:grid; grid-template-columns:repeat(4,1fr); gap:1rem; align-items:stretch;">'
for label, value, sub, accent in kartu_data:
    accent_class = "accent" if accent else ""
    grid_html += (
        '<div class="metric-card" style="height:100%; box-sizing:border-box;">'
        f'<div class="label">{label}</div>'
        f'<div class="value {accent_class}">{value}</div>'
        f'<div class="sub">{sub}</div>'
        '</div>'
    )
grid_html += '</div>'
st.markdown(grid_html, unsafe_allow_html=True)

if ada_periode_masa_depan:
    st.error(
        f"Histori memuat bulan yang belum selesai menurut kalender WIB "
        f"(batas: {format_bulan(periode_maksimal)}). "
        "Hapus periode terakhir yang belum valid secara berurutan. "
        "Peramalan dinonaktifkan hingga data diperbaiki."
    )

with st.expander("Lihat seluruh data historis"):
    st.dataframe(
        df_historis.sort_values("Periode", ascending=False),
        use_container_width=True,
        hide_index=True,
    )

    st.markdown(
        """
        <style>
        div[class*="st-key-btn_hapus_trigger"] button,
        div[class*="st-key-btn_hapus_ya"] button {
            background: #FFFFFF !important;
            color: #B3261E !important;
            border: 1px solid #B3261E !important;
            font-weight: 600 !important;
        }
        div[class*="st-key-btn_hapus_trigger"] button:hover,
        div[class*="st-key-btn_hapus_ya"] button:hover {
            background: #B3261E !important;
            color: #FFFFFF !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    st.markdown("**Hapus data terakhir**")
    if periode_terakhir <= BATAS_HISTORI_PENELITIAN:
        st.info(
            "Penghapusan dinonaktifkan. Data historis sampai Mei 2026 merupakan "
            "baseline penelitian yang dikunci dan dipertahankan."
        )
    else:
        st.caption(
            "Hanya periode paling terakhir setelah Mei 2026 yang bisa dihapus "
            "(bukan baris di tengah), supaya urutan bulan tetap berurutan. "
            "Data baseline penelitian sampai Mei 2026 tidak dapat dihapus."
        )

        # Meminta konfirmasi sebelum menjalankan penghapusan periode terakhir.
        if "konfirmasi_hapus" not in st.session_state:
            if st.button(f"Hapus data {format_bulan(periode_terakhir)}", key="btn_hapus_trigger"):
                st.session_state["konfirmasi_hapus"] = True
                st.rerun()
        else:
            st.markdown(
                f'<div class="alert-warn">Yakin mau hapus data periode '
                f"<strong>{format_bulan(periode_terakhir)}</strong>? Giro "
                f"{format_rupiah(baris_terakhir['Giro'])}, Tabungan "
                f"{format_rupiah(baris_terakhir['Tabungan'])}, Deposito "
                f"{format_rupiah(baris_terakhir['Deposito'])}. Tindakan ini tidak "
                "bisa dibatalkan.</div>",
                unsafe_allow_html=True,
            )
            col_hapus_ya, col_hapus_tidak = st.columns(2)
            with col_hapus_ya:
                if st.button("Ya, hapus", use_container_width=True, key="btn_hapus_ya"):
                    try:
                        with st.spinner("Menghapus data..."):
                            # Backend memeriksa ulang batas baseline dan jumlah observasi.
                            hapus_data_terakhir()
                            del st.session_state["konfirmasi_hapus"]
                        st.success("Data periode tersebut sudah dihapus.")
                        st.rerun()
                    except ValueError as exc:
                        st.markdown(f'<div class="alert-warn">{exc}</div>', unsafe_allow_html=True)
            with col_hapus_tidak:
                if st.button("Batal", use_container_width=True, key="btn_hapus_batal"):
                    del st.session_state["konfirmasi_hapus"]
                    st.rerun()

    # Fitur koreksi hanya tersedia untuk data operasional setelah Mei 2026.
    # Data baseline penelitian ditampilkan, tetapi tidak dapat dipilih untuk diedit.
    if st.button("Edit nominal data historis", key="btn_edit_toggle"):
        st.session_state["tampilkan_edit_historis"] = not st.session_state.get("tampilkan_edit_historis", False)

    if st.session_state.get("tampilkan_edit_historis", False):
        data_operasional_edit = df_historis[
            df_historis["Periode"] > BATAS_HISTORI_PENELITIAN
        ].copy()

        if data_operasional_edit.empty:
            st.info(
                "Belum ada data operasional setelah Mei 2026 yang dapat dikoreksi. "
                "Data historis penelitian sampai Mei 2026 dikunci."
            )
        else:
            pilihan_periode = sorted(data_operasional_edit["Periode"].unique(), reverse=True)

            # Bersihkan pilihan lama jika periodenya sudah tidak tersedia.
            pilihan_sebelumnya = st.session_state.get("pilihan_periode_edit")
            if pilihan_sebelumnya is not None:
                pilihan_sebelumnya = pd.Timestamp(pilihan_sebelumnya)
                if pilihan_sebelumnya not in pilihan_periode:
                    st.session_state.pop("pilihan_periode_edit", None)

            periode_edit = st.selectbox(
                "Pilih periode operasional setelah Mei 2026 yang akan dikoreksi",
                options=pilihan_periode,
                format_func=format_bulan,
                key="pilihan_periode_edit",
            )
            baris_edit = data_operasional_edit[
                data_operasional_edit["Periode"] == periode_edit
            ].iloc[0]
            st.caption(
                "Koreksi hanya tersedia untuk data setelah Mei 2026. "
                "Data baseline penelitian sampai Mei 2026 tidak dapat diubah. "
                "Pastikan nominal sesuai laporan resmi yang telah diverifikasi."
            )
            with st.form("form_edit_historis"):
                col_g, col_t, col_d = st.columns(3)
                periode_key = pd.Timestamp(periode_edit).strftime("%Y%m")
                revisi_edit = st.session_state.get("edit_revision", 0)
                with col_g:
                    giro_edit = st.number_input(
                        "Giro (juta Rp)", min_value=0.0, value=float(baris_edit["Giro"]),
                        step=1000.0, format="%.0f", key=f"edit_g_{periode_key}_{revisi_edit}",
                    )
                with col_t:
                    tabungan_edit = st.number_input(
                        "Tabungan (juta Rp)", min_value=0.0, value=float(baris_edit["Tabungan"]),
                        step=1000.0, format="%.0f", key=f"edit_t_{periode_key}_{revisi_edit}",
                    )
                with col_d:
                    deposito_edit = st.number_input(
                        "Deposito (juta Rp)", min_value=0.0, value=float(baris_edit["Deposito"]),
                        step=1000.0, format="%.0f", key=f"edit_d_{periode_key}_{revisi_edit}",
                    )
                cek_edit = st.form_submit_button("Periksa koreksi", use_container_width=True)

            if cek_edit:
                if min(giro_edit, tabungan_edit, deposito_edit) <= 0:
                    st.warning("Nominal Giro, Tabungan, dan Deposito harus lebih besar dari nol.")
                else:
                    st.session_state["edit_menunggu_konfirmasi"] = {
                        "periode": pd.Timestamp(periode_edit),
                        "giro": giro_edit, "tabungan": tabungan_edit, "deposito": deposito_edit,
                        "nilai_awal": {k: float(baris_edit[k]) for k in ("Giro", "Tabungan", "Deposito")},
                    }

            pending_edit = st.session_state.get("edit_menunggu_konfirmasi")
            if pending_edit is not None and pending_edit["periode"] != pd.Timestamp(periode_edit):
                del st.session_state["edit_menunggu_konfirmasi"]
                pending_edit = None
            if pending_edit is not None:
                st.markdown(f"**Konfirmasi koreksi {format_bulan(pending_edit['periode'])}:**")
                st.dataframe(pd.DataFrame([
                    {"Status": "Sebelum", **pending_edit["nilai_awal"]},
                    {"Status": "Sesudah", "Giro": pending_edit["giro"],
                     "Tabungan": pending_edit["tabungan"], "Deposito": pending_edit["deposito"]},
                ]), hide_index=True, use_container_width=True)
                ya, batal = st.columns(2)
                with ya:
                    if st.button("Ya, simpan koreksi", type="primary", use_container_width=True):
                        try:
                            with st.spinner("Memperbarui nominal data historis..."):
                                # Backend memeriksa ulang periode dan nilai awal sebelum menulis.
                                ubah_data_historis(
                                    pending_edit["periode"], pending_edit["giro"],
                                    pending_edit["tabungan"], pending_edit["deposito"],
                                    nilai_awal=pending_edit["nilai_awal"],
                                )
                            del st.session_state["edit_menunggu_konfirmasi"]
                            # Ganti key input setelah rerun, sehingga nilai default mengikuti Sheets.
                            st.session_state["edit_revision"] = st.session_state.get("edit_revision", 0) + 1
                            st.success("Koreksi tersimpan. Model akan di-refit menggunakan histori terbaru.")
                            st.rerun()
                        except ValueError as exc:
                            st.warning(str(exc))
                            del st.session_state["edit_menunggu_konfirmasi"]
                with batal:
                    if st.button("Batalkan koreksi", use_container_width=True):
                        del st.session_state["edit_menunggu_konfirmasi"]
                        st.rerun()

st.markdown('<hr class="emas-divider">', unsafe_allow_html=True)


section_heading("Tambah data bulanan baru")

# Menetapkan bulan input secara otomatis agar penambahan data tetap berurutan.
periode_seharusnya = (pd.Timestamp(periode_terakhir) + pd.DateOffset(months=1)).replace(day=1)
periode_boleh_diisi = periode_seharusnya <= periode_maksimal
if not periode_boleh_diisi:
    st.warning(
        f"Bulan {format_bulan(periode_seharusnya)} belum selesai menurut kalender WIB. "
        f"Bulan paling baru yang boleh diinput: {format_bulan(periode_maksimal)} "
        "(setelah laporan resmi tersedia dan diperiksa admin)."
    )

st.markdown(
    f'<div class="alert-info">Periode berikutnya yang valid: '
    f'<strong>{format_bulan(periode_seharusnya)}</strong>. Data harus ditambahkan '
    f"berurutan tanpa lompat bulan.</div>",
    unsafe_allow_html=True,
)

# Memilih pengisian nilai total atau penjumlahan komponen mentah.
mode_input = st.radio(
    "Metode pengisian data",
    ["Isi total langsung", "Isi berdasarkan komponen mentah (Wadiah + Non PS)"],
    horizontal=True,
)

# Mengumpulkan masukan untuk diperiksa sebelum disimpan.
with st.form("form_data_baru"):
    st.markdown(
        f"**Periode: {format_bulan(periode_seharusnya)}** &nbsp; "
        "(otomatis, bulan berikutnya setelah data historis terakhir)"
    )

    if mode_input == "Isi total langsung":
        col_g, col_t, col_d = st.columns(3)
        with col_g:
            giro_input = st.number_input("Giro (juta Rp)", min_value=0.0, step=1000.0, format="%.0f")
        with col_t:
            tabungan_input = st.number_input("Tabungan (juta Rp)", min_value=0.0, step=1000.0, format="%.0f")
        with col_d:
            deposito_input = st.number_input("Deposito (juta Rp)", min_value=0.0, step=1000.0, format="%.0f")
        rincian = None

    else:
        st.markdown("**Giro** &nbsp;·&nbsp; total = Wadiah + Non PS")
        col_gw, col_gn = st.columns(2)
        with col_gw:
            giro_wadiah = st.number_input("Giro - Wadiah (juta Rp)", min_value=0.0, step=1000.0, format="%.0f", key="gw")
        with col_gn:
            giro_nonps = st.number_input("Giro - Non PS (juta Rp)", min_value=0.0, step=1000.0, format="%.0f", key="gn")

        st.markdown("**Tabungan** &nbsp;·&nbsp; total = Wadiah + Non PS")
        col_tw, col_tn = st.columns(2)
        with col_tw:
            tabungan_wadiah = st.number_input("Tabungan - Wadiah (juta Rp)", min_value=0.0, step=1000.0, format="%.0f", key="tw")
        with col_tn:
            tabungan_nonps = st.number_input("Tabungan - Non PS (juta Rp)", min_value=0.0, step=1000.0, format="%.0f", key="tn")

        st.markdown("**Deposito**")
        deposito_input = st.number_input("Deposito - Non PS (juta Rp)", min_value=0.0, step=1000.0, format="%.0f", key="dn")
        st.caption(
            "Deposito hanya memiliki komponen Non Profit Sharing (tidak ada Deposito "
            "Wadiah), sesuai struktur data penelitian."
        )

        # Menjumlahkan komponen Wadiah dan Non PS menjadi nilai Giro dan Tabungan.
        giro_input = giro_wadiah + giro_nonps
        tabungan_input = tabungan_wadiah + tabungan_nonps
        rincian = {
            "Giro_Wadiah": giro_wadiah, "Giro_NonPS": giro_nonps,
            "Tabungan_Wadiah": tabungan_wadiah, "Tabungan_NonPS": tabungan_nonps,
        }

    submit_cek = st.form_submit_button(
        "Periksa data", use_container_width=True, type="primary",
        disabled=not periode_boleh_diisi,
    )

# Memeriksa periode dan nilai total setelah formulir dikirim.
if submit_cek:
    periode_ts = periode_seharusnya
    valid, pesan = validasi_periode_baru(periode_ts, df_historis)

    if not valid:
        st.markdown(f'<div class="alert-warn">{pesan}</div>', unsafe_allow_html=True)
    elif giro_input <= 0 or tabungan_input <= 0 or deposito_input <= 0:
        st.markdown(
            '<div class="alert-warn">Total Giro, Tabungan, dan Deposito harus lebih besar dari nol.</div>',
            unsafe_allow_html=True,
        )
    else:
        # Menyimpan sementara masukan yang lolos pemeriksaan untuk dikonfirmasi admin.
        st.session_state["data_menunggu_konfirmasi"] = {
            "periode": periode_ts, "giro": giro_input, "tabungan": tabungan_input,
            "deposito": deposito_input, "rincian": rincian,
        }

# Menampilkan kembali masukan sebelum admin menyetujui penyimpanan.
if "data_menunggu_konfirmasi" in st.session_state:
    data = st.session_state["data_menunggu_konfirmasi"]
    with st.container(border=True):
        st.markdown("**Konfirmasi data sebelum disimpan:**")
        if data.get("rincian"):
            st.caption(
                f"Giro = Wadiah {data['rincian']['Giro_Wadiah']:,.0f} + "
                f"Non PS {data['rincian']['Giro_NonPS']:,.0f} = {data['giro']:,.0f} juta Rp &nbsp;|&nbsp; "
                f"Tabungan = Wadiah {data['rincian']['Tabungan_Wadiah']:,.0f} + "
                f"Non PS {data['rincian']['Tabungan_NonPS']:,.0f} = {data['tabungan']:,.0f} juta Rp"
            )
        st.write(
            pd.DataFrame([{
                "Periode": format_bulan(data["periode"]),
                "Giro": format_rupiah(data['giro']),
                "Tabungan": format_rupiah(data['tabungan']),
                "Deposito": format_rupiah(data['deposito']),
            }])
        )
        col_ya, col_tidak = st.columns(2)
        with col_ya:
            if st.button("Simpan dan refit model", use_container_width=True, type="primary"):
                try:
                    with st.spinner("Menyimpan data..."):
                        # Memeriksa ulang periode terhadap histori terbaru, kemudian menyimpan data.
                        tambah_data_baru(data["periode"], data["giro"], data["tabungan"], data["deposito"])
                except ValueError as exc:
                    st.warning(f"Data belum disimpan. {exc} Periksa kembali data terbaru.")
                    del st.session_state["data_menunggu_konfirmasi"]
                    st.cache_data.clear()
                else:
                    del st.session_state["data_menunggu_konfirmasi"]
                    st.cache_data.clear()
                    # Memberi tahu bahwa data tersimpan; refit dijalankan pada pemuatan halaman berikutnya.
                    st.success("Data tersimpan. Prediksi akan diperbarui.")
                    st.rerun()
        with col_tidak:
            if st.button("Batalkan", use_container_width=True):
                del st.session_state["data_menunggu_konfirmasi"]
                st.rerun()

st.markdown('<hr class="emas-divider">', unsafe_allow_html=True)


if ada_periode_masa_depan:
    st.warning(
        "Peramalan dihentikan sementara: terdapat data pada bulan yang belum "
        "selesai. Gunakan 'Hapus data terakhir' untuk memperbaiki histori."
    )
    st.stop()

section_heading(f"Peramalan 6 bulan setelah {format_bulan(periode_terakhir)}")

with st.spinner("Melatih ulang model dengan konfigurasi yang telah dikunci..."):
    # Melatih ulang model saat alur halaman mencapai bagian ini dan memprediksi enam bulan.
    df_forecast = refit_semua_komponen(df_historis, model_config, horizon_bulan=6)

tab_giro, tab_tabungan, tab_deposito = st.tabs(["Giro", "Tabungan", "Deposito"])
for tab, target in zip([tab_giro, tab_tabungan, tab_deposito], ["Giro", "Tabungan", "Deposito"]):
    with tab:
        fc_target = df_forecast[df_forecast["Target"] == target]
        model_dipakai = model_config[target]["model"]

        # Membatasi grafik pada 18 bulan terakhir; pelatihan tetap memakai seluruh histori.
        hist_tampil = df_historis[["Periode", target]].tail(18)

        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=hist_tampil["Periode"], y=hist_tampil[target], name="Historis",
            mode="lines+markers", line=dict(color=PALET["hijau_tua"], width=3),
        ))
        fig.add_trace(go.Scatter(
            x=fc_target["Periode"], y=fc_target["Forecast"], name="Forecast",
            mode="lines+markers", line=dict(color=PALET["emas"], width=2.5, dash="dash"),
            marker=dict(size=7, symbol="diamond"),
        ))
        fig.update_layout(
            height=380,
            margin=dict(l=10, r=10, t=30, b=10),
            plot_bgcolor="rgba(0,0,0,0)",
            paper_bgcolor="rgba(0,0,0,0)",
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
            font=dict(family="Plus Jakarta Sans", color=PALET["teks_gelap"]),
            yaxis=dict(showgrid=True, gridcolor="rgba(11,61,46,0.08)", title="Nilai DPK (juta Rp)"),
            xaxis=dict(showgrid=False),
        )
        st.plotly_chart(fig, use_container_width=True)

        # Membandingkan prediksi bulan keenam dengan aktual terakhir untuk ringkasan arah.
        arah = "naik" if fc_target["Forecast"].iloc[-1] > df_historis[target].iloc[-1] else "turun" # ["Forecast"].iloc[-1] → bulan terakhir dari enam bulan prediksi. [target].iloc[-1] → nilai aktual terakhir yang tersedia dalam data historis.
        st.markdown(
            f'<div class="alert-info">Model yang digunakan: <span class="badge-model">{model_dipakai}</span> '
            f"&nbsp; Tren perkiraan {arah} dibandingkan nilai historis terakhir.</div>",
            unsafe_allow_html=True,
        )

        baris_html = ""
        # Menyusun tabel nilai prediksi per bulan untuk komponen yang dipilih.
        for _, r in fc_target.iterrows():
            baris_html += (
                "<tr>"
                f"<td>{format_bulan(r['Periode'])}</td>"
                f"<td style='text-align:right;'>{format_rupiah(r['Forecast'])}</td>"
                "</tr>"
            )
        html_tabel = (
            '<div class="glass-card" style="padding: 0.6rem 1rem;">'
            '<table style="width:100%; border-collapse:collapse; font-size:0.92rem;">'
            '<thead><tr style="border-bottom: 2px solid rgba(11,61,46,0.15);">'
            '<th style="text-align:left; padding:0.6rem 0.4rem; width:60%;">Periode</th>'
            '<th style="text-align:right; padding:0.6rem 0.4rem; width:40%;">Forecast</th>'
            "</tr></thead>"
            f"<tbody>{baris_html}</tbody>"
            "</table></div>"
        )
        st.markdown(html_tabel, unsafe_allow_html=True)
        st.markdown(
            '<style>.glass-card table tr td {padding: 0.55rem 0.4rem; '
            "border-bottom: 1px solid rgba(11,61,46,0.06);}</style>",
            unsafe_allow_html=True,
        )

st.caption(
    "Jenis model dan hyperparameter setiap komponen dikunci dari hasil eksperimen "
    "penelitian (lihat Halaman Hasil Penelitian) dan tidak dipilih ulang di sini."
)
