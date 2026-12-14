"""SIMULASI Drill 1 (branch uji): tes ini SENGAJA gagal untuk membuktikan
bahwa CI menghentikan rilis. Jangan di-merge."""


def test_simulasi_drill_pipeline_gagal():
    assert 1 + 1 == 3, "SIMULASI: tes sengaja gagal di branch uji"
