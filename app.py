import hashlib
from intelligence import extract_rows, answer as smart_answer, chart_data
import streamlit as st
from engine import LocalIndex, SemanticIndex, ingest_pdf, extractive_answer, ollama_answer, MAX_CHUNKS

st.set_page_config(page_title='DocuIntel AI', page_icon='📚', layout='wide')

@st.cache_resource(show_spinner=False)
def embedding_model():
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2', device='cpu')

for key, value in {'index':None,'semantic':None,'history':[],'warnings':[],'signature':None,'docs':0,'upload_key':0,'rows':[]}.items():
    if key not in st.session_state:
        st.session_state[key] = value

st.title('DocuIntel AI · v0.3')
st.caption('LOCAL DOCUMENT INTELLIGENCE  ·  PRIVATE WORKSPACE  ·  NO PAID API REQUIRED')
st.info('PDFs are processed on this computer. Search works without an AI model. Optional Ollama generation connects only to the local Ollama service; use a downloaded local model, not a cloud model.')
with st.sidebar:
    st.header('Document workspace')
    files = st.file_uploader('Upload text-based PDFs', type=['pdf'], accept_multiple_files=True, key=f"pdf_upload_{st.session_state.upload_key}")
    mode = st.radio('Retrieval', ['Keyword search (offline)', 'Hybrid search (optional)'])
    generate = st.checkbox('Generate answers with local Ollama', value=False)
    model = st.text_input('Downloaded local Ollama model', 'qwen2.5:1.5b', disabled=not generate)
    k = st.slider('Source passages', 1, 6, 4)
    build = st.button('Index documents', type='primary', use_container_width=True)
    if st.button('Clear conversation', use_container_width=True):
        st.session_state.history=[]
    if st.button('Clear workspace', use_container_width=True):
        for key, val in {'index':None,'semantic':None,'history':[],'warnings':[],'signature':None,'docs':0,'rows':[]}.items():
            st.session_state[key]=val
        st.session_state.upload_key += 1
        st.rerun()
    st.caption('Limits: 10 PDFs, 25 MB each, 300 pages each, 4,000 text chunks total. Scanned PDFs need OCR first.')

signature = tuple((f.name, hashlib.sha256(f.getvalue()).hexdigest()) for f in files)
if signature != st.session_state.signature and st.session_state.index is not None:
    st.session_state.index=None
    st.session_state.semantic=None
    st.session_state.history=[]
    st.session_state.warnings=[]
    st.session_state.docs=0
    st.session_state.rows=[]

if build:
    st.session_state.index=None
    st.session_state.semantic=None
    st.session_state.history=[]
    st.session_state.warnings=[]
    st.session_state.docs=0
    st.session_state.rows=[]
    try:
        if not files or len(files)>10:
            raise ValueError('Select between 1 and 10 PDFs.')
        chunks, warnings, rows = [], [], []
        with st.spinner('Reading and indexing documents…'):
            for f in files:
                try:
                    c,w=ingest_pdf(f.name,f.getvalue())
                    chunks.extend(c); warnings.extend(w)
                    try: rows.extend(extract_rows(f.name,f.getvalue()))
                    except Exception as e: warnings.append(f'{f.name}: structured table extraction unavailable ({type(e).__name__}).')
                except Exception as e:
                    warnings.append(f'{f.name}: {e}')
                if len(chunks)>MAX_CHUNKS:
                    raise ValueError('Workspace exceeds 4,000 chunks.')
            if not chunks:
                st.session_state.warnings=warnings
                raise ValueError('No extractable PDF text found.')
            idx=LocalIndex(chunks)
            st.session_state.index=idx
            st.session_state.rows=rows
            st.session_state.signature=signature
            st.session_state.docs=len({c.key.split(':')[0] for c in idx.chunks})
            st.session_state.warnings=warnings
            if mode.startswith('Hybrid'):
                try:
                    st.session_state.semantic=SemanticIndex(idx.chunks,embedding_model())
                except Exception as e:
                    st.warning(f'Semantic index unavailable; keyword search remains ready. {e}')
        st.success('Document workspace indexed.')
    except Exception as e:
        st.error(str(e))

idx=st.session_state.index
c1,c2,c3=st.columns(3)
c1.metric('Indexed documents',st.session_state.docs)
c2.metric('Searchable passages',len(idx.chunks) if idx else 0)
c3.metric('AI service','Local Ollama' if generate else 'Not required')
if st.session_state.warnings:
    with st.expander('Document processing notes'):
        for w in st.session_state.warnings[:100]: st.warning(w)
if mode.startswith('Hybrid') and idx and st.session_state.semantic is None:
    st.warning('Select Index documents again to build the optional semantic index. Until then, keyword search is used.')
if not idx:
    st.write('Upload PDFs in the sidebar and select **Index documents** to begin.')

for item in st.session_state.history:
    with st.chat_message('user'): st.text(item['question'])
    with st.chat_message('assistant'):
        st.caption(item['label'])
        st.text(item['answer'])
        chart = chart_data(item['label'],item['hits'],item['question'])
        if chart:
            import pandas as pd
            frame=pd.DataFrame({'Fiscal year':[str(y) for y in sorted(chart['values'])],chart['unit']:[chart['values'][y] for y in sorted(chart['values'])]})
            st.bar_chart(frame,x='Fiscal year',y=chart['unit'])
            st.dataframe(frame,hide_index=True,use_container_width=True)
        for i,h in enumerate(item['hits'],1):
            with st.expander(f'[{i}] {h.chunk.document} · page {h.chunk.page}'):
                st.text(h.chunk.text)

q=st.chat_input('Ask a question about your documents', disabled=idx is None, max_chars=2000)
if q and idx:
    with st.spinner('Retrieving evidence…'):
        try:
            selected=st.session_state.semantic if mode.startswith('Hybrid') else None
            answer,hits,label=smart_answer(q,idx,st.session_state.rows,k,selected)
        except Exception as e:
            st.warning(f'Advanced search failed; using basic evidence search ({type(e).__name__}).')
            hits=idx.search(q,k)
            answer=extractive_answer(hits); label='Basic evidence fallback'
        if generate and hits and label.startswith(('Evidence preview','Basic evidence')):
            try:
                answer,ok=ollama_answer(q,hits,model)
                if ok: label='Local AI draft · verify against cited passages'
                else: label='AI response did not pass citation-format check · showing retrieved evidence'
            except Exception as e:
                label=f'Local AI unavailable · showing retrieved evidence ({type(e).__name__})'
        st.session_state.history.append({'question':q,'answer':answer,'hits':hits,'label':label})
        st.session_state.history=st.session_state.history[-30:]
    st.rerun()
