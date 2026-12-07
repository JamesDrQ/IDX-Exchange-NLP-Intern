from unittest.mock import Mock

import pytest

from api.config import Settings


@pytest.mark.parametrize("method", ["hybrid", "extractive", "lead2"])
def test_fixture_sql_and_direct_pipeline_parity(make_client, database_rows, method):
    executor=Mock(return_value=database_rows)
    c=make_client(executor=executor,probe=lambda:True)
    query="Find 3-bedroom homes in San Diego under $800k"
    expected=c.app.state.services.require("structured").search(query,method)
    executor.reset_mock()
    response=c.post("/search/structured",json={"query":query,"summary_method":method})
    assert response.status_code==200,response.text
    assert response.json()==expected
    sql,params=executor.call_args.args
    assert "San Diego" not in sql and "800000" not in sql
    assert "L_SystemPrice < %s" in sql
    assert sql.endswith("ORDER BY L_ListingID, id LIMIT %s")
    assert params==["San Diego",800000,3,3,21]


@pytest.mark.parametrize("query", ["Find homes without a pool", "Find homes with a garage",
    "Find homes in Irvine near the beach", "Find homes in Irvine' OR 1=1 --",
    "Find homes under $500000.99", "Find homes with 3 bedrooms and 4 bedrooms"])
def test_rejected_constraints_never_execute(make_client,query):
    executor=Mock(side_effect=AssertionError("No execution allowed"))
    c=make_client(executor=executor)
    response=c.post("/search/structured",json={"query":query})
    assert response.status_code==200,response.text
    assert response.json()["answerable"] is False
    assert response.json()["execution_attempted"] is False
    executor.assert_not_called()


@pytest.mark.parametrize("rows,code", [([],"NO_MATCHING_LISTINGS"),
    ([{"L_ListingID":"x","L_City":"Irvine"}],"MISSING_REQUIRED_DATA"),
    ([{"L_ListingID":"x","L_City":"Sonora","L_SystemPrice":1}],"RESULT_CONSTRAINT_MISMATCH")])
def test_post_query_outcomes(make_client,rows,code):
    c=make_client(executor=lambda sql,params:rows)
    response=c.post("/search/structured",json={"query":"Under $500k in Irvine"})
    assert response.status_code==200,response.text
    assert response.json()["reason_code"]==code


def test_result_cap_and_bad_driver_result(make_client,database_rows):
    c=make_client(settings=Settings(result_limit=1),executor=lambda sql,params:database_rows*2)
    response=c.post("/search/structured",json={"query":"Find homes"})
    assert response.status_code==200
    assert len(response.json()["results"])==1 and response.json()["has_more"]
    c=make_client(executor=lambda sql,params:None)
    response=c.post("/search/structured",json={"query":"Find homes"})
    assert response.status_code==500
    assert response.json()["error"]["code"]=="INVALID_RESULT_FORMAT"
