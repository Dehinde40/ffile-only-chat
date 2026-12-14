import streamlit as st
import fitz  # PDF
import docx
from pptx import Presentation
import re
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

st.set_page_config(page_title="File-Only Chat", layout="wide")
st.title("📚 File-Only Chat - No AI, Only Your Files")
st.caption("I will not guess. If it is not in your file, I will tell you.")

# --- CHATS ---
if "chats" not in st.session_state:
    st.session_state.chats = {"Chat 1": {"docs": [], "messages": []}}
if "current_chat" not in st.session_state:
    st.session_state.current_chat = "Chat 1"

def read_file(f):
    text = ""
    if f.name.endswith(".pdf"):
        doc = fitz.open(stream=f.read(), filetype="pdf")
        for i, page in enumerate(doc):
            text += f"\n[Page {i+1}] " + page.get_text()
    elif f.name.endswith(".docx"):
        d = docx.Document(f)
        for p in d.paragraphs:
            text += p.text + "\n"
    elif f.name.endswith(".pptx"):
        prs = Presentation(f)
        for i, slide in enumerate(prs.slides):
            text += f"\n[Slide {i+1}] "
            for shape in slide.shapes:
                if shape.has_text_frame:
                    text += shape.text + "\n"
    elif f.name.endswith(".txt"):
        text += f.read().decode()
    return text

# --- SIDEBAR ---
with st.sidebar:
    st.header("💬 My Chats")
    if st.button("+ New Chat"):
        name = f"Chat {len(st.session_state.chats)+1}"
        st.session_state.chats[name] = {"docs": [], "messages": []}
        st.session_state.current_chat = name
        st.rerun()
    for name in st.session_state.chats:
        if st.button(name, key=f"btn_{name}"):
            st.session_state.current_chat = name
            st.rerun()

    st.divider()
    st.header("📤 Upload Files (Up to 100)")
    uploaded = st.file_uploader("PDF, DOCX, PPTX, TXT", type=["pdf","docx","pptx","txt"], accept_multiple_files=True)
    if uploaded:
        chat = st.session_state.chats[st.session_state.current_chat]
        for f in uploaded:
            # Avoid duplicate files
            if f.name not in [d["name"] for d in chat["docs"]]:
                content = read_file(f)
                chat["docs"].append({"name": f.name, "text": content})
                st.write(f"✅ {f.name} - {len(content)} characters")
        st.success(f"Total files in this chat: {len(chat['docs'])}")

# --- MAIN CHAT ---
chat = st.session_state.chats[st.session_state.current_chat]
st.subheader(f"You are chatting in: {st.session_state.current_chat}")
st.info(f"Files here: {len(chat['docs'])} | I will only answer from these files.")

for msg in chat["messages"]:
    with st.chat_message(msg["role"]):
        st.write(msg["content"])

if prompt := st.chat_input("Ask a question from your files..."):
    with st.chat_message("user"):
        st.write(prompt)
    chat["messages"].append({"role": "user", "content": prompt})

    if not chat["docs"]:
        answer = "Please upload a file first for this chat."
    else:
        # Break all files into sentences
        all_sentences = []
        for doc in chat["docs"]:
            # Split by period or new line
            sentences = re.split(r'(?<=[.!?])\s+|\n+', doc["text"])
            for s in sentences:
                s = s.strip()
                if len(s) > 20: # Ignore very short sentences
                    all_sentences.append({"text": s, "file": doc["name"]})

        # Find best matching sentences using TF-IDF
        texts = [s["text"] for s in all_sentences]
        vectorizer = TfidfVectorizer().fit(texts + [prompt])
        vectors = vectorizer.transform(texts + [prompt])
        scores = cosine_similarity(vectors[-1], vectors[:-1])[0]
        top_idx = scores.argsort()[-3:][::-1]

        # If best score is too low, it is not in the file
        if scores[top_idx[0]] < 0.1:
            answer = "❌ I did not find it in your files. The answer is not in the files you uploaded for this chat."
        else:
            answer = "✅ **Answer from your files:**\n\n"
            for i in top_idx:
                if scores[i] > 0.1:
                    answer += f"> {all_sentences[i]['text']}\n\n**Source:** {all_sentences[i]['file']}\n\n---\n\n"
            answer += "\n*This is the exact text from your file, I did not add anything.*"

    with st.chat_message("assistant"):
        st.write(answer)
    chat["messages"].append({"role": "assistant", "content": answer})