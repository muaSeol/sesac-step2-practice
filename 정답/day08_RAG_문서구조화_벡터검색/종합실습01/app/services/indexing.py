"""서비스 층의 인덱싱: PDF 를 청크로 나누고, 원본 쪽 번호를 붙여 벡터 DB 에 적재합니다."""

from pathlib import Path

from langchain_community.document_loaders import PyPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.core.config import CHUNK_OVERLAP, CHUNK_SIZE, PAGES, PDF_PATH
from app.db.vector_store import connect_engine, create_table, open_store


def split_pdf(pdf_path):
    """PDF 를 쪽마다 읽어 청크 Document 리스트로 나눕니다. 청크는 원래 쪽의 metadata(page, source)를 그대로 가집니다."""
    # TODO 2: PDF 를 읽어 청크로 나눕니다
    # 1) PyPDFLoader 로 pdf_path 의 PDF 를 쪽마다 Document 하나로 읽습니다
    # 2) 설정의 청크 크기와 겹침으로 RecursiveCharacterTextSplitter 를 만듭니다
    # 3) 쪽 Document 리스트를 청크로 나눠 돌려줍니다
    pages = PyPDFLoader(str(pdf_path)).load()  # 쪽마다 Document 하나

    splitter = RecursiveCharacterTextSplitter(chunk_size=CHUNK_SIZE,        # 청크 하나의 최대 글자 수
                                              chunk_overlap=CHUNK_OVERLAP)  # 이웃한 청크가 나눠 갖는 글자 수
    return splitter.split_documents(pages)


def label_chunks(chunks):
    """청크마다 metadata 의 page 를 원본 쪽 번호로, source 를 PDF 파일 이름으로 바꿔 돌려줍니다."""
    # TODO 3: 청크마다 쪽 번호를 원본 쪽 번호로, 출처를 PDF 파일 이름으로 바꿉니다
    # 1) metadata 의 page 에 1을 더해 발췌 PDF 의 쪽(1부터)을 구합니다
    # 2) PAGES 대응으로 원본 쪽 번호를 찾아 page 에 넣습니다
    # 3) source 에서 경로를 빼고 파일 이름만 남긴 뒤, 청크 리스트를 돌려줍니다
    for chunk in chunks:
        pdf_page = chunk.metadata["page"] + 1  # PyPDFLoader 는 쪽을 0부터 셉니다
        chunk.metadata["page"] = PAGES[pdf_page]
        chunk.metadata["source"] = Path(chunk.metadata["source"]).name  # 경로에서 flexible_work.pdf 만 남깁니다
    return chunks


def build_vector_db():
    """설정의 PDF 로 청크를 만들고, 청크 테이블을 새로 만든 뒤 적재합니다. 적재한 청크 리스트를 돌려줍니다."""
    # TODO 4: PDF 를 청크로 만들고 테이블을 새로 만든 뒤 청크를 적재합니다
    # 1) split_pdf 와 label_chunks 로 PDF_PATH 의 PDF 를 원본 쪽 번호가 붙은 청크로 만듭니다
    # 2) connect_engine 으로 엔진을 만들고, create_table 로 테이블을 새로 만든 뒤, open_store 로 store 를 엽니다
    # 3) store 의 add_documents 로 청크를 적재하고 청크 리스트를 돌려줍니다
    chunks = label_chunks(split_pdf(PDF_PATH))

    engine = connect_engine()
    create_table(engine)
    store = open_store(engine)

    store.add_documents(chunks)  # 청크마다 글, 벡터, 메타데이터를 한 행에 담아 저장합니다
    return chunks
