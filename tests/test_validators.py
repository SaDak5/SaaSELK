from app.utils.validators import check_name_and_type, validate_file


def make(tmp_path, name, content):
    path = tmp_path / name
    path.write_bytes(content.encode("utf-8"))
    return str(path)


def test_extension_et_type():
    assert check_name_and_type("a.csv", "csv") == []
    assert check_name_and_type("a.csv", "json")
    assert check_name_and_type("a.exe", "csv")
    assert check_name_and_type("a.csv", "xml")


def test_csv_valide(tmp_path):
    src = make(tmp_path, "a.csv",
               "timestamp,level,message\n2026-12-01T10:00:00Z,info,ok\n2026-12-01T10:00:01Z,error,ko\n")
    res = validate_file(src, "csv")
    assert res["ok"] and res["expected_logs"] == 2
    assert res["columns"] == ["timestamp", "level", "message"]


def test_csv_colonnes_incoherentes(tmp_path):
    src = make(tmp_path, "a.csv", "timestamp,level,message\n2026-12-01T10:00:00Z,info\n")
    res = validate_file(src, "csv")
    assert not res["ok"]
    assert "Ligne 2" in res["errors"][0]


def test_csv_point_virgule(tmp_path):
    src = make(tmp_path, "a.csv", "timestamp;level;message\n1;info;ok\n")
    assert not validate_file(src, "csv")["ok"]


def test_json_lines_et_tableau(tmp_path):
    lines = make(tmp_path, "a.json", '{"a": 1}\n{"a": 2}\n')
    assert validate_file(lines, "json")["expected_logs"] == 2
    arr = make(tmp_path, "b.json", '[{"a": 1}, {"a": 2}, {"a": 3}]')
    dst = str(tmp_path / "out.json")
    res = validate_file(arr, "json", dst=dst)
    assert res["ok"] and res["expected_logs"] == 3
    with open(dst, encoding="utf-8") as f:
        assert len(f.read().splitlines()) == 3


def test_json_invalide(tmp_path):
    src = make(tmp_path, "a.json", '{"a": 1}\n{"a": }\n')
    res = validate_file(src, "json")
    assert not res["ok"]
    assert "Ligne 2" in res["errors"][0]


def test_txt(tmp_path):
    ok = make(tmp_path, "a.txt", "2026-12-01T10:00:00Z INFO auth-service Login OK\n")
    assert validate_file(ok, "txt")["ok"]
    vide = make(tmp_path, "b.txt", "\n\n")
    assert not validate_file(vide, "txt")["ok"]


def test_normalisation_bom_crlf(tmp_path):
    src = tmp_path / "a.csv"
    src.write_bytes(b"\xef\xbb\xbftimestamp,level\r\n2026-12-01T10:00:00Z,info\r\n")
    dst = tmp_path / "out.csv"
    res = validate_file(str(src), "csv", dst=str(dst))
    data = dst.read_bytes()
    assert res["ok"]
    assert not data.startswith(b"\xef\xbb\xbf")
    assert b"\r" not in data