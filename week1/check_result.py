import duckdb

for provider in ["aws", "azure"]:
    files = f"data/parquet/{provider}/*/*.parquet"
    print(provider.upper())
    duckdb.sql(f"SELECT count(*) AS total_rows, sum(cost) AS total_cost FROM '{files}'").show()
    duckdb.sql(f"SELECT service, resource_id, cost FROM '{files}' LIMIT 5").show()