"""Streamlit UI: streamlit run app.py"""
import pandas as pd
import streamlit as st

from telecomsql.assistant import answer

st.set_page_config(page_title="Telecom report assistant", page_icon="📶")
st.title("📶 Telecom report assistant")
st.caption("Ask in plain English. Claude writes the SQL, it runs read-only on synthetic CDR data, and Claude summarizes the result.")

examples = [
    "Which 5 cell sites had the highest voice drop rate?",
    "Total data usage in GB by region",
    "How many active subscribers are on each plan?",
    "What hour of the day has the most voice calls?",
]
question = st.selectbox("Example questions", [""] + examples) or st.text_input("Or type your own")
if question:
    with st.spinner("Thinking..."):
        report = answer(question)
    st.subheader("Summary")
    st.write(report.summary)
    st.subheader("SQL")
    st.code(report.sql, language="sql")
    if report.result:
        st.dataframe(pd.DataFrame(report.result.rows, columns=report.result.columns))
    if len(report.attempts) > 1:
        st.info(f"First query failed and was fixed: {report.attempts[0]['error']}")
