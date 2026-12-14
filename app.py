import streamlit as st
import fitz
import docx
from pptx import Presentation
import glob
import urllib.parse
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
import google.generativeai as genai

st.set_page_config(page_title="File-Only Chat", layout="wide")
st.title("📚 File-Only Chat - Answers Only From Your Files")
st.caption("I understand your question, but I will only answer from the files you uploaded.")

# --- API KEY ---
with st.sidebar:
    st.header("🔑 Settings")
    api_key = st.text_input("Paste your free Gemini API Key here", type="password")
    if api_key:
        genai.configure(api_key=api_key)
        model = genai.GenerativeModel("gemini-1.5-flash")
    else:
        st.warning("Paste your Gemini API Key to ask questions. Get it free from aistudio.google.com")

# --- CHATS ---
if "chats" not in st.session_state:
    st.session_state.chats = {"Chat 1": {"docs": [], "messages": []}}
if "current_chat" not in st.session_state:
    st.session_state.current_chat = "Chat 1"

def read_file(file_obj, file_name):
    text = ""
    data = file_obj.read()
    if file_name.endswith(".pdf"):
        doc = fitz.open(stream=data, filetype="pdf")
        for i, page in enumerate(doc):
            text += f"\n[Page {i+1}] " + page.get_text() + "\n"
    elif file_name.endswith(".docx"):
        import io
        d = docx.Document(io.BytesIO(data))
        for p in d.paragraphs:
            text += p.text + "\n"
    elif file_name.endswith(".pptx"):
        import io
        prs = Presentation(io.BytesIO(data))
        for i, slide in enumerate(prs.slides):
            text += f"\n[Slide {i+1}] "
            for shape in slide.shapes:
                if shape.has_text_frame:
                    text += shape.text + " "
                if shape.has_table:
                    for row in shape.table.rows:
                        for cell in row.cells:
                            text += cell.text + " "
            text += "\n"
    elif file_name.endswith(".txt"):
        text += data.decode(errors="ignore")
    return text

# --- LOAD FILES FROM GITHUB SO THEY STAY FOREVER ---
if "docs_loaded_from_github" not in st.session_state:
    st.session_state.docs_loaded_from_github = False

if not st.session_state.docs_loaded_from_github:
    chat = st.session_state.chats[st.session_state.current_chat]
    for filepath in glob.glob("*.pdf") + glob.glob("*.pptx") + glob.glob("*.docx") + glob.glob("*.txt"):
        if filepath not in [d["name"] for d in chat["docs"]]:
            try:
                with open(filepath, "rb") as f:
                    content = read_file(f, filepath)
                    chat["docs"].append({"name": filepath, "text": content, "data": open(filepath, "rb").read()})
            except:
                pass
    st.session_state.docs_loaded_from_github = True

# --- SIDEBAR: CHATS + UPLOAD + SEND ---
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
            if f.name not in [d["name"] for d in chat["docs"]]:
                data = f.getvalue()
                import io
                content = read_file(io.BytesIO(data), f.name)
                chat["docs"].append({"name": f.name, "text": content, "data": data})
                st.write(f"✅ {f.name}")

    st.divider()
    st.header("📁 My Files - Send Option")
    chat = st.session_state.chats[st.session_state.current_chat]
    if not chat["docs"]:
        st.info("No files yet. Upload a file or add it to GitHub.")
    else:
        for doc in chat["docs"]:
            st.write(f"📄 **{doc['name']}**")
            # Download
            if "data" in doc and doc["data"]:
                st.download_button("⬇️ Download", data=doc["data"], file_name=doc["name"], key=f"dl_{doc['name']}_{st.session_state.current_chat}")

            # Send via WhatsApp
            app_url = "https://ffile-only-chat.streamlit.app"
            msg = f"Here is the file from my File-Only Chat app: {doc['name']}. Open the app here: {app_url}"
            wa_link = f"https://wa.me/?text={urllib.parse.quote(msg)}"
            st.link_button("📲 Send via WhatsApp", wa_link)

            # Send via Email
            subject = urllib.parse.quote(f"File: {doc['name']}")
            body = urllib.parse.quote(msg)
            mail_link = f"mailto:?subject={subject}&body={body}"
            st.link_button("✉️ Send via Email", mail_link)

            # Copy App Link
            st.code(app_url, language=None)
            st.divider()

# --- CHAT AREA ---
chat = st.session_state.chats[st.session_state.current_chat]
st.subheader(f"You are chatting in: {st.session_state.current_chat}")

for msg in chat["messages"]:
    with st.chat_message(msg["role"]):
        st.write(msg["content"])

if prompt := st.chat_input("Ask a question from your files... Paste the full exam question here"):
    with st.chat_message("user"):
        st.write(prompt)
    chat["messages"].append({"role": "user", "content": prompt})

    if not chat["docs"]:
        answer = "Please upload a file first for this chat, or add it to GitHub."
    elif not api_key:
        answer = "Please paste your Gemini API Key in the left sidebar first."
    else:
        all_chunks = []
        for doc in chat["docs"]:
            text = doc["text"]
            for i in range(0, len(text), 2500):
                chunk = text[i:i+2500]
                if len(chunk.strip()) > 100:
                    all_chunks.append({"text": chunk, "file": doc["name"]})

        texts = [c["text"] for c in all_chunks]
        vectorizer = TfidfVectorizer().fit(texts + [prompt])
        vectors = vectorizer.transform(texts + [prompt])
        scores = cosine_similarity(vectors[-1], vectors[:-1])[0]
        top_idx = scores.argsort()[-5:][::-1]

        context = ""
        for i in top_idx:
            context += f"\n--- Source: {all_chunks[i]['file']} ---\n{all_chunks[i]['text']}\n"

        ai_prompt = f"""
        You are a strict file-based assistant. Answer ONLY using the CONTEXT below.
        Do not use your own knowledge. Do not guess outside the context.
        If the user pastes exam questions, find the correct option (a, b, c, d, e) from the context and explain it with the exact quote.
        Always show the Source file and Page/Slide number.

        CONTEXT:
        {context}

        QUESTION:
        {prompt}

        Answer in this format:
        Correct Answer:
        Explanation from file:
        Source:
        """
        try:
            response = model.generate_content(ai_prompt)
            answer = response.text
        except Exception as e:
            answer = f"Error: {e}. Please check your API key."

    with st.chat_message("assistant"):
        st.write(answer)
    chat["messages"].append({"role": "assistant", "content": answer})
