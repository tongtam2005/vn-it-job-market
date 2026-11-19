"""Small CLI Athena executor with a deadline, used for provisioning and read-only checks."""
import time

DATABASE = "vn_it_job_market"


def execute_athena(client, sql, bucket, timeout=120):
    query_id = client.start_query_execution(QueryString=sql,
        QueryExecutionContext={"Database": DATABASE},
        ResultConfiguration={"OutputLocation": f"s3://{bucket}/control/athena-results/"})["QueryExecutionId"]
    deadline = time.monotonic() + timeout
    while True:
        info = client.get_query_execution(QueryExecutionId=query_id)["QueryExecution"]["Status"]
        if info["State"] == "SUCCEEDED":
            break
        if info["State"] in ("FAILED", "CANCELLED"):
            raise RuntimeError(f"Athena {query_id}: {info.get('StateChangeReason', info['State'])}")
        if time.monotonic() > deadline:
            client.stop_query_execution(QueryExecutionId=query_id)
            raise TimeoutError(f"Athena query timed out: {query_id}")
        time.sleep(0.4)
    pages = client.get_paginator("get_query_results").paginate(QueryExecutionId=query_id)
    rows, columns, first_row = [], None, True
    for page in pages:
        result = page["ResultSet"]
        if columns is None:
            columns = [column["Name"] for column in result["ResultSetMetadata"]["ColumnInfo"]]
        for row in result["Rows"]:
            values = [cell.get("VarCharValue") for cell in row["Data"]]
            values += [None] * (len(columns) - len(values))
            if first_row and values == columns:
                first_row = False
                continue
            first_row = False
            rows.append(dict(zip(columns, values)))
    return rows
