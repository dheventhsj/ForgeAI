"""Thin Streamlit client for the shared FastAPI service."""

import json
import os
import urllib.error
import urllib.request
from pathlib import Path

import streamlit as st

st.set_page_config(page_title="ForgeAI", page_icon="⚒️", layout="wide")
st.title("ForgeAI")
st.caption("The agent that builds, evaluates, and exports agents")
api_url = st.sidebar.text_input("ForgeAI API", os.getenv("FORGEAI_API_URL", "http://127.0.0.1:8000"))
tab_build, tab_chat = st.tabs(["Build an agent", "Run an agent"])


def post(path, payload):
    request = urllib.request.Request(api_url.rstrip("/") + path, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(request, timeout=300) as response:
        return json.loads(response.read())


with tab_build:
    st.write("Describe the assistant and provide a folder path available to the API host.")
    brief = st.text_area("Assistant brief", height=130, placeholder="Build an assistant that...")
    folder = st.text_input("Document folder path")
    unattended = st.checkbox("Run unattended", value=True)
    if st.button("Build and evaluate", type="primary"):
        if not brief or not folder:
            st.error("Enter a brief and document folder.")
        else:
            try:
                with st.spinner("Inspecting sources and evaluating the generated agent..."):
                    result = post("/runs", {"brief": brief, "documents_path": folder, "unattended": unattended, "max_iterations": 3})
                st.session_state["last_run_id"] = result["run_id"]
                st.session_state["last_agent_path"] = str(Path(result["output_dir"]) / "agent_definition.json")
                st.session_state["last_knowledge_path"] = str(Path(result["output_dir"]) / "knowledge")
                st.success(f"Run {result['run_id']} completed")
                st.json(result["report"])
                st.download_button("Download quality report", json.dumps(result["report"], indent=2), file_name="quality_report.json", mime="application/json")
                with urllib.request.urlopen(api_url.rstrip("/") + f"/runs/{result['run_id']}/bundle", timeout=60) as response:
                    st.download_button("Download runnable agent bundle", response.read(), file_name=f"forgeai-{result['run_id']}-agent.zip", mime="application/zip")
            except (urllib.error.URLError, KeyError, ValueError) as exc:
                st.error(f"The factory request failed: {exc}")

with tab_chat:
    st.write("Ask questions using a generated agent definition and its source folder.")
    agent_path = st.text_input("Agent definition path", value=st.session_state.get("last_agent_path", ""))
    knowledge_path = st.text_input("Knowledge folder path", value=st.session_state.get("last_knowledge_path", ""))
    question = st.text_input("Question")
    if st.button("Ask"):
        try:
            response = post("/chat", {"agent_path": agent_path, "documents_path": knowledge_path, "question": question})
            st.write(response["answer"])
            if response["citations"]:
                st.caption("Sources: " + ", ".join(response["citations"]))
        except (urllib.error.URLError, KeyError, ValueError) as exc:
            st.error(f"The chat request failed: {exc}")
