"""Run:  python -m pytest test_week1.py"""
import duckdb
import pytest
import step1_make_mock_bills as s1
import step2_ingest_to_parquet as s2
import step3_olap_duckdb as s3


@pytest.fixture(scope="module")
def small(tmp_path_factory):
    d = tmp_path_factory.mktemp("w1")
    s1.make(20_000, d / "raw")
    s2.KEY_FILE = d / "key"
    results = s2.ingest_all(d / "raw", d / "parquet")
    return d, results, s3.build(d / "parquet", d / "db.duckdb")


def test_no_rows_or_money_lost(small):
    d, results, _ = small
    raw = duckdb.sql(f"""SELECT count(*), sum(c::DECIMAL(18,8)) FROM (
        SELECT "lineItem/UnblendedCost" c FROM read_csv('{d}/raw/aws*.gz', all_varchar=true) UNION ALL
        SELECT CostInBillingCurrency FROM read_csv('{d}/raw/azure*.csv', all_varchar=true))""").fetchall()[0]
    assert raw == (sum(r["rows"] for r in results), sum(r["cost"] for r in results))


def test_original_ids_are_gone_but_count_is_the_same(small):
    d, _, _ = small
    ids = [r[0] for r in duckdb.sql(f"SELECT DISTINCT resource_id FROM '{d}/parquet/aws/*/*.parquet'").fetchall()]
    raw = duckdb.sql(f"""SELECT count(DISTINCT "lineItem/ResourceId") FROM read_csv('{d}/raw/aws*.gz', all_varchar=true)""").fetchall()[0][0]
    assert len(ids) == raw and all(i.startswith("res_") for i in ids)


def test_repeated_lines_are_counted_once(small):
    d, results, built = small
    assert built["duplicates"] > 0
    assert built["rows"] == sum(r["rows"] for r in results) - built["duplicates"]


def test_masking_depends_on_the_key():
    assert s2.mask("123", "acct", b"a") == s2.mask("123", "acct", b"a") != s2.mask("123", "acct", b"b")


def test_missing_column_stops_the_pipeline(tmp_path):
    (tmp_path / "bad.csv").write_text("Date,Quantity\n09/01/2026,1\n")
    with pytest.raises(ValueError, match="required column is missing"):
        s2.ingest_file(tmp_path / "bad.csv", tmp_path / "x.parquet", s2.AZURE, "%m/%d/%Y", b"k")
