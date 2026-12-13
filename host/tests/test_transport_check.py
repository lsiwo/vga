from transport_check import run


def test_vga_transport_recovers_after_missing_and_bad_crc_frames():
    data = run(frames=6, chunk_size=4093)
    assert data["frames_accepted"] == 4
    assert data["missing_sequences"] == [2, 3]
    assert data["crc_errors"] == 1


def test_vga_transport_accepts_all_clean_frames():
    data = run(frames=5, chunk_size=4096, inject=False)
    assert data["frames_accepted"] == 5
    assert data["missing_sequences"] == []
    assert data["crc_errors"] == 0
