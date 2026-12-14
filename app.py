from pathlib import Path

import streamlit as st
import pandas as pd

from guards import guard
from rag import build_chunks, embed_chunks, answer_question, FALLBACK
import json


# Page title
st.title("Airtel Care Assistant")


# Load the selected RAG configuration
with open(Path(__file__).resolve().parent / "outputs" / "rag_choice.json") as f:
    RAG_CHOICE = json.load(f)


# Cache knowledge-base chunks and embeddings
@st.cache_resource
def load_retrieval_data():

    articles = pd.read_csv(Path(__file__).resolve().parent / "data" / "kb_articles.csv")

    chunks = build_chunks(
        articles,
        RAG_CHOICE["strategy"]
    )

    embeddings = embed_chunks(chunks)

    return chunks, embeddings


# Load retrieval data
chunks, embeddings = load_retrieval_data()


# Initialize conversation history
if "history" not in st.session_state:
    st.session_state.history = []


# Customer question input
question = st.text_input(
    "Ask the care desk",
    key="question"
)


# Ask button
if st.button("Ask", key="ask"):

    decision = guard(question)

    if decision != "allow":

        outcome = f"Blocked: {decision}"
        st.warning(outcome)

    else:

        answer = answer_question(
            question,
            chunks,
            embeddings,
            k=RAG_CHOICE["k"],
            threshold=0.20
        )

        if answer == FALLBACK or answer == "I can only help with telecom questions.":

            outcome = answer
            st.error(answer)

        else:

            outcome = answer
            st.success(answer)

    # Store every question and outcome
    st.session_state.history.append({
        "question": question,
        "outcome": outcome
    })


# Sidebar history
st.sidebar.title("Question History")

for item in st.session_state.history:

    st.sidebar.markdown(
        f"**Question:** {item['question']}"
    )

    st.sidebar.markdown(
        f"**Outcome:** {item['outcome']}"
    )

    st.sidebar.divider()
