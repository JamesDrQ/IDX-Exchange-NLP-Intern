"""Streamlit presentation layer; all NLP operations go through HTTP."""
from collections import defaultdict
from statistics import median
from time import monotonic

import streamlit as st

from ui.client import APIClient, APIProblem, api_url
from ui.workflows import (FILTER_NAMES, MODES, listing_analysis, search,
                          structured_available, visible_hits)


def problem(result):
    if "error" not in result:
        return False
    st.warning(result["error"])
    if result.get("retry_after"):
        st.caption(f"Try again in {result['retry_after']} seconds.")
    return True


def observe(row):
    rows = st.session_state.setdefault("requests", [])
    rows.append(row)
    del rows[:-500]


def refresh_status(client):
    status = {"checked_at": monotonic(), "ready": None, "health": None, "errors": []}
    for endpoint, key in (("/health", "health"), ("/ready", "ready")):
        try:
            status[key] = client.request(endpoint).data
        except APIProblem as exc:
            status["errors"].append(str(exc))
    st.session_state.service_status = status


def sidebar(client, base_url):
    with st.sidebar:
        st.markdown("### IDX Exchange")
        st.caption("PROPERTY INTELLIGENCE")
        page = st.radio("Workspace", ["Search & compare", "Listing studio", "Session metrics"], key="page")
        st.divider()
        status = st.session_state.get("service_status")
        if st.button("Refresh service status", width="stretch") or not status or monotonic() - status["checked_at"] > 30:
            refresh_status(client)
        status = st.session_state.service_status
        ready = status["ready"]
        if ready and ready["status"] == "ready":
            st.success("NLP services ready")
        elif status["health"]:
            st.warning("Some services are unavailable")
        else:
            st.error("API offline")
        if structured_available(ready):
            mode = ready["database"]["mode"]
            st.caption("Structured search available" if mode == "mysql" else "Structured search: test executor")
        else:
            st.caption("MySQL unavailable · text search can run independently")
        with st.expander("Connection details"):
            st.text(base_url)
            for message in dict.fromkeys(status["errors"]):
                st.caption(message)
            if ready:
                st.dataframe([{"Capability": name, "Ready": value["ready"]}
                    for name, value in ready["capabilities"].items()], hide_index=True)
            st.link_button("Existing API documentation", base_url + "/docs")
        st.divider()
        st.caption("Session history is temporary. The API may cache responses. Metrics contain no query or listing text.")
        if st.button("Clear session", width="stretch"):
            st.session_state.clear()
            st.rerun()
    return page, ready


def query_analysis(bundle):
    left, right = st.columns([2, 1])
    with left:
        st.subheader("How your query was understood")
        result = bundle["parse"]
        if not problem(result):
            data = result["data"]
            filters = [{"Filter": FILTER_NAMES.get(key, key), "Parsed value": str(value)}
                for key, value in data["filters"].items() if value is not None]
            if filters:
                st.dataframe(filters, hide_index=True, width="stretch")
            else:
                st.caption("No supported structured filters were found.")
            for error in data["validation_errors"]:
                st.warning(error)
            check = data["answerability"]
            if not check["answerable"]:
                st.warning("Structured query check: " + check["explanation"])
            else:
                st.caption("Structured query check: " + check["explanation"])
            st.caption("Parsed bounds are query interpretation. Only structured search enforces them, including strict price comparisons.")
    with right:
        st.subheader("Query intent")
        result = bundle["intent"]
        if not problem(result):
            data = result["data"]
            labels = {"browsing": "Browsing", "researching": "Researching", "high_intent_inquiry": "High intent inquiry"}
            st.metric(labels.get(data["intent"], data["intent"]), f"{data['confidence']:.0%}")
            st.caption("Model confidence; not a probability of purchase.")
            if data["low_confidence"]:
                st.warning("Low confidence: interpret this label cautiously.")


def evidence(data):
    st.caption("Automatically supported by the supplied text or fields; not human verified.")
    fields = data.get("fields", {})
    if fields:
        st.dataframe([{"Fact": key.replace("_", " ").title(), "Value": str(value["value"]),
                       "Source": value["source"], "Evidence": value["evidence"]}
                      for key, value in fields.items()], hide_index=True, width="stretch")
    features = data.get("features", [])
    if features:
        st.dataframe([{"Feature": item["value"], "Source": item["source"], "Evidence": item["evidence"]}
                      for item in features], hide_index=True, width="stretch")
    conflicts = data.get("conflicting_fields", []) + data.get("conflicting_features", [])
    if conflicts:
        st.warning("Conflicting evidence: " + ", ".join(conflicts))
    if not fields and not features:
        st.info("No supported facts or features were found.")


def analysis_view(results):
    summary = results["summary"]
    st.subheader("Listing summary")
    if not problem(summary):
        data = summary["data"]
        if data["summary_available"]:
            st.text(data["summary"])
        else:
            st.info("There is not enough supported information to generate a summary.")
        if data["method"] == "lead2":
            st.warning("Lead-2 is an unfiltered opening-sentence baseline; its text may include unsupported claims.")
        with st.expander("Summary evidence"):
            evidence(data["supported_evidence"])
            if data.get("hybrid_evidence"):
                st.caption("Facts and features selected for the hybrid summary")
                evidence(data["hybrid_evidence"])
    if "entities" in results:
        with st.expander("Extracted property facts"):
            result = results["entities"]
            if not problem(result):
                data = result["data"]
                if data["spans"]:
                    st.dataframe(data["spans"], hide_index=True, width="stretch")
                    st.caption("Offsets count Unicode characters in the original remarks; end positions are exclusive.")
                else:
                    st.info("No property entities were found.")
                st.caption("These are text extractions, not verified listing fields.")
    if "signals" in results:
        with st.expander("Amenities & signals"):
            result = results["signals"]
            if not problem(result):
                data = result["data"]
                st.text("Amenities: " + (", ".join(data["amenities"]) or "None detected"))
                st.dataframe([{"Signal": key.replace("_", " ").title(),
                    "Value": "Unknown" if value is None else str(value)} for key, value in data["flags"].items()], hide_index=True)
                st.text("Property condition: " + (data["property_condition"] or "Unknown"))
    if "compliance" in results:
        st.subheader("Language screening")
        result = results["compliance"]
        if not problem(result):
            data = result["data"]
            if data["status"] == "blocked":
                st.error("Potentially discriminatory language detected")
            elif data["status"] == "review_required":
                st.warning("Review recommended")
            else:
                st.success("No blocking language detected by this screen")
            st.caption("Rule-based screening, not legal approval. Review the original text and findings.")
            for finding in data["findings"]:
                with st.container(border=True):
                    st.text(f"{finding['severity'].upper()} · {finding['category'].replace('_', ' ')}")
                    st.text(finding["matched_text"])
                    st.text(finding["explanation"])
                    st.text(finding["recommended_action"])


def result_column(bundle, method, client):
    st.subheader("Semantic matches" if method == "semantic" else "Keyword matches")
    st.caption("Ranked by meaning · cosine similarity" if method == "semantic" else "Ranked by word overlap · BM25")
    result = bundle[method]
    if problem(result):
        return
    data = result["data"]
    hits = visible_hits(data)
    st.caption(f"{len(hits)} results shown · {data['corpus_size']:,} listing corpus · {result['elapsed_ms']:.0f} ms")
    if not hits:
        st.info("No positive keyword matches. Try words likely to appear in the remarks." if method == "bm25" else "No listings returned.")
    for index, hit in enumerate(hits):
        with st.container(border=True):
            st.text(f"{index + 1:02d}  /  Listing {hit['listing_id']}")
            score = hit.get("similarity") if method == "semantic" else hit.get("score")
            score_text = f"{score:.3f}" if score is not None else "unavailable"
            st.caption(f"{'Cosine similarity' if method == 'semantic' else 'BM25 score'} {score_text}")
            st.text(hit["remarks"][:280] + ("…" if len(hit["remarks"]) > 280 else ""))
            if st.button("Summary & details", key=f"inspect_{method}_{index}", width="stretch"):
                with st.spinner("Reading the listing…"):
                    st.session_state.selected_listing = {"hit": hit,
                        "analysis": listing_analysis(client, hit["remarks"])}
                st.rerun()


def structured_results(bundle):
    result = bundle["structured"]
    if problem(result):
        return
    data = result["data"]
    if not data["answerable"]:
        st.info(data["explanation"])
        st.caption("Outcome: " + data["reason_code"])
        return
    st.success(f"{len(data['results'])} listings passed the structured checks.")
    if data["has_more"]:
        st.info(f"More matches exist. Showing the API's first {data['result_limit']} results; refine your query to narrow them.")
    for hit in data["results"]:
        with st.container(border=True):
            st.text("Listing " + hit["listing_id"])
            st.text(hit["summary"] if hit["summary_available"] else "No supported summary available.")
            with st.expander("Verified-by-pipeline fields & evidence"):
                st.caption("Passed automated source checks; not independently verified.")
                st.dataframe([{"Source field": key, "Value": "Unknown" if value is None else str(value)}
                    for key, value in hit["requested_fields"].items()], hide_index=True)
                evidence(hit["supported_evidence"])


def search_page(client, ready):
    st.caption("DISCOVER / COMPARE / UNDERSTAND")
    st.title("Find more in the remarks.")
    st.write("Describe a property in your own words. Compare meaning with keyword matches, then explore the evidence behind each listing.")
    with st.form("search_form"):
        query = st.text_input("What are you looking for?", value="A home with a private pool and space for entertaining", max_chars=2000, key="query")
        left, right = st.columns([3, 1])
        mode = left.selectbox("Search mode", MODES, key="mode")
        top_k = right.selectbox("Results per method", [3, 5, 10], index=1, key="top_k")
        submitted = st.form_submit_button("Search", type="primary", width="stretch")
    st.caption("Try: “a peaceful retreat with outdoor living” or “3-bedroom homes in Irvine under $800k”.")
    st.info("Text search ranks a frozen 1,000-listing sample. Price, bedroom, and city constraints are not enforced in semantic or keyword results. Structured filtering requires MySQL.")
    if submitted:
        st.session_state.pop("search_bundle", None)
        st.session_state.pop("selected_listing", None)
        if not query.strip():
            st.warning("Enter a property description or question to search.")
        else:
            with st.spinner("Understanding your query and finding listings…"):
                bundle = search(client, query, mode, top_k, ready)
            st.session_state.search_bundle = bundle
            serial = st.session_state.get("search_count", 0) + 1
            st.session_state.search_count = serial
            events = st.session_state.setdefault("search_events", [])
            events.append({"search": serial, "mode": mode, "elapsed_ms": round(bundle["elapsed_ms"], 2),
                "retrieval_completed": any("data" in bundle.get(key, {}) for key in ("semantic", "bm25", "structured")), "feedback": None})
            del events[:-100]
    bundle = st.session_state.get("search_bundle")
    if not bundle:
        with st.container(border=True):
            st.subheader("One query. Two perspectives.")
            st.write("Semantic search finds related language. Keyword search prioritizes shared words. Open a result for a summary, property facts, and language screening.")
            st.caption("The sample provides listing IDs and remarks. Addresses, photos, and verified prices are not available through text search.")
        return
    st.divider()
    st.caption("RESULTS FOR THE SUBMITTED QUERY")
    st.text(bundle["query"])
    st.caption(f"{bundle['mode']} · total query workflow {bundle['elapsed_ms']:.0f} ms")
    query_analysis(bundle)
    selected = st.session_state.get("selected_listing")
    if selected:
        with st.expander("Selected listing · " + selected["hit"]["listing_id"], expanded=True):
            analysis_view(selected["analysis"])
            with st.expander("Original remarks"):
                st.text(selected["hit"]["remarks"])
    if "structured" in bundle:
        structured_results(bundle)
    else:
        methods = [method for method in ("semantic", "bm25") if method in bundle]
        st.caption("Scores use different scales and are not comparable across methods. Similarity is not a match probability. Zero-score keyword results are omitted.")
        for column, method in zip(st.columns(len(methods)), methods):
            with column:
                result_column(bundle, method, client)
    event = st.session_state.search_events[-1]
    if event["retrieval_completed"]:
        st.session_state.setdefault(f"feedback_{event['search']}", event["feedback"])
        choice = st.radio("Were these results useful?", ["Useful", "Partly useful", "Not useful"],
                          index=None, horizontal=True, key=f"feedback_{event['search']}")
        event["feedback"] = choice
        st.caption("Optional session-only feedback; a satisfaction proxy, not a relevance evaluation.")


def studio_page(client):
    st.caption("DESCRIBE / EXTRACT / REVIEW")
    st.title("Listing studio")
    st.write("Turn listing remarks into a supported summary and inspect the extracted facts and language flags.")
    with st.form("studio_form"):
        remarks = st.text_area("Listing remarks", height=150, max_chars=20000, key="remarks",
            value="A 3 bedroom home has 2 bathrooms. Enjoy a covered patio and renovated kitchen.")
        col1, col2 = st.columns(2)
        method = col1.selectbox("Summary method", ["hybrid", "extractive", "lead2"], key="summary_method")
        sentences = col2.selectbox("Sentence budget", [2, 3], key="sentences")
        st.caption("Lead-2 always uses two opening sentences. Other methods may use fewer sentences when evidence is limited.")
        with st.expander("Optional source fields"):
            st.caption("Only supply facts you know from the listing. Blank values remain unknown.")
            city = st.text_input("City", max_chars=500)
            a, b, c = st.columns(3)
            bedrooms = a.text_input("Bedrooms", placeholder="e.g. 3")
            bathrooms = b.text_input("Bathrooms", placeholder="e.g. 2.5")
            price = c.text_input("Price", placeholder="e.g. 750000")
        submitted = st.form_submit_button("Analyze listing", type="primary")
    if submitted:
        st.session_state.pop("studio_result", None)
        try:
            fields = {}
            if city.strip():
                fields["City"] = city.strip()
            for key, value, parser, maximum in (("BedroomsTotal", bedrooms, int, 1000000),
                    ("BathroomsTotalDecimal", bathrooms, float, 1e15), ("ListPrice", price, float, 1e15)):
                if value.strip():
                    number = parser(value.replace(",", "").strip())
                    if not 0 <= number <= maximum:
                        raise ValueError
                    fields[key] = number
            if not remarks.strip() and not fields:
                st.warning("Enter listing remarks or at least one source field.")
            else:
                with st.spinner("Analyzing the listing…"):
                    results = listing_analysis(client, remarks, source_fields=fields, method=method,
                                               sentences=2 if method == "lead2" else sentences)
                st.session_state.studio_result = {"remarks": remarks, "results": results}
        except ValueError:
            st.warning("Use nonnegative numbers for price and bathrooms, and a whole number for bedrooms. Check the API's supported bounds.")
    if "studio_result" in st.session_state:
        result = st.session_state.studio_result
        st.caption("ANALYSIS OF THE LAST SUBMITTED LISTING")
        analysis_view(result["results"])
        with st.expander("Submitted remarks"):
            st.text(result["remarks"] or "No remarks supplied; summary uses source fields only.")


def metrics_page():
    st.caption("OBSERVE / LEARN")
    st.title("Session metrics")
    st.write("Observed activity in this browser session. These measurements are demo telemetry, not production benchmarks or model accuracy.")
    requests = [row for row in st.session_state.get("requests", []) if row["endpoint"] not in ("/health", "/ready")]
    events = st.session_state.get("search_events", [])
    feedback = [row["feedback"] for row in events if row["feedback"] is not None]
    cols = st.columns(4)
    cols[0].metric("Query submissions", st.session_state.get("search_count", 0))
    cols[1].metric("Median API latency", f"{median([row['elapsed_ms'] for row in requests]):.0f} ms" if requests else "—")
    cols[2].metric("Failed API calls", sum(not row["ok"] for row in requests))
    cols[3].metric("Useful feedback", f"{feedback.count('Useful') / len(feedback):.0%}" if feedback else "—")
    st.caption(f"{len(feedback)} feedback responses. Useful / all rated searches; partial votes are not counted as useful. No votes means no estimate.")
    st.caption("Query submissions include structured analysis when MySQL is unavailable. Tables retain the latest 100 submissions and 500 HTTP calls. Latency includes network time and errors; health/readiness calls are excluded below.")
    if requests:
        groups = defaultdict(list)
        for row in requests:
            groups[row["endpoint"]].append(row)
        st.subheader("API activity")
        st.dataframe([{"Endpoint": endpoint, "Calls": len(rows), "Failures": sum(not row["ok"] for row in rows),
            "Median ms": round(median(row["elapsed_ms"] for row in rows), 2),
            "Cache hits": sum(row["cache"] == "HIT" for row in rows)} for endpoint, rows in groups.items()], hide_index=True)
    if events:
        st.subheader("Query activity")
        st.dataframe(events, hide_index=True, width="stretch")
    if not requests and not events:
        st.info("Run a search or analyze a listing to see measured activity here.")


def main():
    st.set_page_config(page_title="IDX Exchange · Property Intelligence", page_icon="⌂", layout="wide")
    st.markdown("""<style>
        .block-container {max-width: 1280px; padding-top: 2.5rem;}
        h1 {letter-spacing: -.035em;}
        [data-testid="stMetricValue"] {font-size: 1.8rem;}
        [data-testid="stText"] {white-space: pre-wrap; overflow-wrap: anywhere;}
    </style>""", unsafe_allow_html=True)
    try:
        base_url = api_url()
    except ValueError as exc:
        st.error(str(exc))
        return
    with APIClient(base_url, observer=observe) as client:
        page, ready = sidebar(client, base_url)
        if page == "Search & compare":
            search_page(client, ready)
        elif page == "Listing studio":
            studio_page(client)
        else:
            metrics_page()
