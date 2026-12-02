"""Impor nilai UAS: hentikan manual impor yang macet, batas waktu membaca berkas, berkas dengan banyak baris kosong, dan
jalur cadangan unggah JSON (base64) untuk browser HP."""
import base64
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))

from openpyxl import Workbook  # noqa: E402
from test_ujian_nilai_alur import berkas_nilai, klien, unggah  # noqa: E402,F401


def _log_proses(db, log_id='macet', mapel='mtk'):
    db.nilai_impor_log.docs.append({
        'id': log_id, 'ujian_id': 'uas', 'mapel_id': mapel, 'mapel_nama': 'Matematika', 'jenjang': 7, 'status': 'proses',
        'tahap': 'membaca', 'sheet_aktif': None, 'waktu': '2026-12-02T07:00:00+07:00', 'diperbarui': '2099-01-01T00:00:00+07:00',
        'per_sheet': [], 'galat': [], 'diproses': 3, 'total_baris': 10, 'diunggah_oleh_nama': 'Pak Hadi'})


def test_hentikan_manual_membuka_kunci_unggah_ulang(klien):  # noqa: F811
    db = klien.db
    _log_proses(db)
    isi = berkas_nilai({'7A': [('s-k7a-1', '', '', 80)]})
    assert unggah(klien, 'guru1', 'guru', isi).status_code == 409  # masih "diproses"
    r = klien('guru1', 'guru', 'POST', '/ujian/uas/nilai/impor/macet/hentikan')
    assert r.status_code == 200, r.text
    d = r.json()
    assert d['status'] == 'gagal' and 'dihentikan manual oleh Bu Siti' in d['pesan'] and '3/10 baris' in d['pesan']
    assert d['gagal_di']['tahap'] == 'membaca'
    log = next(x for x in db.nilai_impor_log.docs if x['id'] == 'macet')
    assert log['dihentikan_oleh'] == 'guru1' and any(a['action'] == 'ujian_nilai_impor_hentikan' for a in db.audit_logs.docs)
    assert klien('guru1', 'guru', 'POST', '/ujian/uas/nilai/impor/macet/hentikan').status_code == 409  # sudah tidak berjalan
    assert unggah(klien, 'guru1', 'guru', isi).status_code == 200  # bisa unggah ulang langsung
    assert klien('guru1', 'guru', 'POST', '/ujian/uas/nilai/impor/tidak-ada/hentikan').status_code == 404
    _log_proses(db, 'lain')
    assert klien('guru2', 'guru', 'POST', '/ujian/uas/nilai/impor/lain/hentikan').status_code == 403  # bukan panitia


def test_job_berhenti_tanpa_menimpa_status_dihentikan(klien, monkeypatch):  # noqa: F811
    import ujian_nilai_impor
    db = klien.db
    monkeypatch.setattr(ujian_nilai_impor, 'SIMPAN_PROGRES_TIAP', 1)
    asli = ujian_nilai_impor.simpan_dokumen_nilai

    async def simpan_lalu_dihentikan(db_, dok):
        await asli(db_, dok)
        log = db.nilai_impor_log.docs[-1]
        log.update(status='gagal', pesan='DIHENTIKAN')  # panitia menekan Hentikan saat baris pertama tersimpan
    monkeypatch.setattr(ujian_nilai_impor, 'simpan_dokumen_nilai', simpan_lalu_dihentikan)
    isi = berkas_nilai({'7A': [(f's-k7a-{i}', '', '', 70 + i) for i in range(1, 4)]})
    assert unggah(klien, 'guru1', 'guru', isi).status_code == 200
    log = db.nilai_impor_log.docs[-1]
    assert log['status'] == 'gagal' and log['pesan'] == 'DIHENTIKAN'  # tidak ditimpa 'selesai' oleh job
    assert len(db.nilai_ujian.docs) == 1  # job berhenti setelah baris pertama


def test_membaca_berkas_terlalu_lama_dihentikan(klien, monkeypatch):  # noqa: F811
    import ujian_nilai_impor
    monkeypatch.setattr(ujian_nilai_impor, 'BATAS_BACA_DETIK', 0.05)
    monkeypatch.setattr(ujian_nilai_impor, 'DETAK_BACA_DETIK', 0.01)
    asli = ujian_nilai_impor.baca_berkas_nilai
    monkeypatch.setattr(ujian_nilai_impor, 'baca_berkas_nilai', lambda isi: (time.sleep(0.3), asli(isi))[1])
    unggah(klien, 'guru1', 'guru', berkas_nilai({'7A': [('s-k7a-1', '', '', 80)]}))
    log = klien.db.nilai_impor_log.docs[-1]
    assert log['status'] == 'gagal' and 'terlalu lama dibaca' in log['pesan'] and log['gagal_di']['tahap'] == 'membaca'


def test_detak_selama_membaca_lalu_selesai(klien, monkeypatch):  # noqa: F811
    import ujian_nilai_impor
    monkeypatch.setattr(ujian_nilai_impor, 'DETAK_BACA_DETIK', 0.01)
    asli = ujian_nilai_impor.baca_berkas_nilai
    monkeypatch.setattr(ujian_nilai_impor, 'baca_berkas_nilai', lambda isi: (time.sleep(0.1), asli(isi))[1])
    unggah(klien, 'guru1', 'guru', berkas_nilai({'7A': [('s-k7a-1', '', '', 80)]}))
    log = klien.db.nilai_impor_log.docs[-1]
    assert log['status'] == 'selesai' and log['berhasil'] == 1


def test_baris_kosong_sangat_banyak_tidak_dibaca_semua():
    from ujian_nilai_xlsx import KOSONG_BERHENTI, baca_berkas_nilai
    import io
    wb = Workbook()
    ws = wb.active
    ws.title = '7A'
    ws.append(['NILAI UAS — KELAS 7A'])
    ws.append(['No', 'ID Siswa', 'NIS', 'Nama', 'Nilai UAS'])
    ws.append([1, 's-k7a-1', '', 'Siswa 7A 1', 80])
    ws.append([2, 's-k7a-2', '', 'Siswa 7A 2', 81])
    ws.cell(row=200000, column=5, value=None).number_format = '0'  # sel berformat jauh di bawah (mis. diedit di HP)
    ws.cell(row=2 + 2 + KOSONG_BERHENTI + 5, column=4, value='Catatan kaki')  # setelah ratusan baris kosong -> diabaikan
    b = io.BytesIO()
    wb.save(b)
    mulai = time.time()
    _meta, sheets = baca_berkas_nilai(b.getvalue())
    assert [x['siswa_id'] for x in sheets[0]['baris']] == ['s-k7a-1', 's-k7a-2']
    assert time.time() - mulai < 5


def test_unggah_lewat_jalur_cadangan_json(klien):  # noqa: F811
    isi = berkas_nilai({'7A': [('s-k7a-1', '', '', 85)]})
    body = {'nama_berkas': 'nilai.xlsx', 'isi_base64': base64.b64encode(isi).decode(), 'mapel_id': 'mtk', 'jenjang': 7}
    r = klien('guru1', 'guru', 'POST', '/ujian/uas/nilai/impor-json', json=body)
    assert r.status_code == 200, r.text
    log = klien.db.nilai_impor_log.docs[-1]
    assert log['status'] == 'selesai' and log['berhasil'] == 1 and log['berkas'] == 'nilai.xlsx'
    assert klien('guru1', 'guru', 'POST', '/ujian/uas/nilai/impor-json', json={**body, 'isi_base64': '!!'}).status_code == 400
    assert klien('guru1', 'guru', 'POST', '/ujian/uas/nilai/impor-json', json={**body, 'nama_berkas': 'a.csv'}).status_code == 400
