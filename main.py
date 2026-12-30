import os
import uuid
from pathlib import Path
from typing import List, Dict, Any
from fastapi import UploadFile, File, HTTPException, FastAPI,Form
from langchain_community.document_loaders import PyPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
import tempfile
import numpy as np
import chromadb
from dotenv import load_dotenv
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sentence_transformers import SentenceTransformer
from langchain_groq import ChatGroq
from langchain_core.messages import HumanMessage


BASE_DIR = Path(__file__).resolve().parent

load_dotenv(BASE_DIR / ".env")

VECTOR_STORE_PATH = BASE_DIR / "data" / "vector_store"
FRONTEND_DIR = BASE_DIR / "frontend"


app = FastAPI(title="Traditional RAG Application")

app.mount( "/static", StaticFiles(directory=FRONTEND_DIR), name="static")

class Question(BaseModel):
    question: str
    session_id: str



class EmbeddingManager:

    def __init__(self, model_name="all-MiniLM-L6-v2"):
        self.model_name = model_name
        self.model = SentenceTransformer(model_name)

    def generate_embeddings(self, texts: List[str]) -> np.ndarray:
        embeddings = self.model.encode(texts)
        return embeddings


class VectorStore:

    def __init__(self,collection_name="pdf_documents", persist_directory=VECTOR_STORE_PATH):

        self.client = chromadb.PersistentClient(path=str(persist_directory))

        self.collection = self.client.get_collection(name=collection_name)

        print("Vector store connected!")
        print("Existing documents:", self.collection.count())

    def add_documents(self, documents, embeddings):

        if len(documents) != len(embeddings):
            raise ValueError("Documents and embeddings count mismatch")

        ids = []
        texts = []
        metadatas = []
        embedding_list = []

        for i, (doc, embedding) in enumerate(zip(documents, embeddings)):

            ids.append(f"doc_{uuid.uuid4().hex}")

            texts.append(doc.page_content)

            metadata = dict(doc.metadata)
            metadata["doc_index"] = i
            metadata["content_length"] = len(doc.page_content)

            metadatas.append(metadata)
            embedding_list.append(embedding.tolist())

        self.collection.add(
            ids=ids,
            documents=texts,
            embeddings=embedding_list,
            metadatas=metadatas
        )

        print(f"Successfully stored {len(documents)} chunks!")
        print("Total documents:", self.collection.count())


@app.post("/upload-pdf")
async def upload_pdf(file: UploadFile = File(...),session_id: str = Form(...)):

    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=400,
            detail="Only PDF files are allowed"
        )

    temp_path = None

    try:
        with tempfile.NamedTemporaryFile(delete=False,suffix=".pdf") as temp_file:

            temp_file.write(await file.read())
            temp_path = temp_file.name

        loader = PyPDFLoader(temp_path)
        documents = loader.load()

        if not documents:
            raise HTTPException(
                status_code=400,
                detail="No text found in PDF"
            )

        for doc in documents:
            doc.metadata["source_file"] = file.filename
            doc.metadata["file_type"] = "pdf"
            doc.metadata["session_id"] = session_id

        text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=1000,
            chunk_overlap=200,
            separators=["\n\n", "\n", " ", ""]
        )

        chunks = text_splitter.split_documents(documents)

        if not chunks:
            raise HTTPException(
                status_code=400,
                detail="No text chunks created from PDF"
            )

        texts = [chunk.page_content for chunk in chunks]

        embeddings = embedding_manager.generate_embeddings(texts)

        vectorstore.add_documents(chunks, embeddings)

        return {
            "message": "PDF uploaded and stored successfully",
            "filename": file.filename,
            "pages": len(documents),
            "chunks": len(chunks),
            "total_documents": vectorstore.collection.count()
        }

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=str(e)
        )

    finally:
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)


@app.get("/documents")
def get_documents(session_id: str):
    try:
        results = vectorstore.collection.get( where={"session_id": session_id}, include=["metadatas"] )

        filenames = set()

        for metadata in results["metadatas"]:
            if metadata and metadata.get("source_file"):
                filenames.add(metadata["source_file"])

        return {"files": sorted(filenames)}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))



@app.delete("/delete-pdf")
def delete_pdf(filename: str, session_id: str):
    try:
        vectorstore.collection.delete(
            where={
                "$and": [
                    {"session_id": session_id},
                    {"source_file": filename}
                ]
            }
        )

        return {
            "message": "PDF deleted successfully",
            "filename": filename
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


    
class RAGRetriever:

    def __init__(self, vector_store, embedding_manager):
        self.vector_store = vector_store
        self.embedding_manager = embedding_manager

    def retrieve(self, query: str, session_id: str, top_k: int = 5):

        query_embedding = self.embedding_manager.generate_embeddings([query])[0]

        results = self.vector_store.collection.get(
            where={"session_id": session_id},
            include=[]
        )

        session_count = len(results["ids"])

        if session_count == 0:
            return []

        results = self.vector_store.collection.query(
            query_embeddings=[query_embedding.tolist()],
            n_results=min(top_k, session_count),
            where={"session_id": session_id}
        )

        retrieved_docs = []

        if results["documents"] and results["documents"][0]:

            for doc_id, document, metadata, distance in zip(
                results["ids"][0],
                results["documents"][0],
                results["metadatas"][0],
                results["distances"][0]
            ):

                retrieved_docs.append({
                    "id": doc_id,
                    "content": document,
                    "metadata": metadata,
                    "similarity_score": 1 - distance
                })

        return retrieved_docs

class GroqLLM:

    def __init__( self, model_name="openai/gpt-oss-120b" ):

        api_key = os.getenv("GROQ_API_KEY")

        if not api_key:
            raise ValueError( "GROQ_API_KEY is missing in .env file")

        self.llm = ChatGroq(
            groq_api_key=api_key,
            model_name=model_name,
            temperature=0.1,
            max_tokens=1024
        )

    def generate_response(self, query: str, context: str):

        prompt = f"""
        You are a user-friendly AI assistant.

        Answer the user's question using the provided context as your primary source.

        1. If the answer is available in the context, provide a clear and accurate answer based on it.

        2. If the context does not contain the required information, Then provide a helpful general answer using your own knowledge. Use emojis whenever necessary

        3. Keep answers simple, relevant, and easy to understand.and put more spaces between paragraphs.

        4. If you reach your usage or response limit, Show the reset date and time in the user's local timezone.politely inform the user with this message:
        Example: "Your usage limit has been reached. You can use the service again at 6:30 PM on 30 December 2026."

        5. Answer Formatting
        - For multiple points, use numbered or bulleted lists.
        - For procedures, explain step by step.
        - For comparisons, use tables.
        - For code-related questions, provide properly formatted code blocks and explain the code when needed.
        - Avoid unnecessary long paragraphs.

        Context:
        {context}

        Question:
        {query}

        Answer:
        """

        response = self.llm.invoke([
            HumanMessage(content=prompt)
        ])

        if isinstance(response.content, str):
            return response.content

        return str(response.content)


embedding_manager = EmbeddingManager()

vectorstore = VectorStore()

rag_retriever = RAGRetriever(
    vectorstore,
    embedding_manager
)

groq_llm = GroqLLM()



@app.get("/")
def home():
    return FileResponse(FRONTEND_DIR / "index.html")



@app.post("/ask")
def ask_question(data: Question):

    query = data.question.strip()

    if not query:
        raise HTTPException(
            status_code=400,
            detail="Please enter a question."
        )

    try:

        retrieved_docs = rag_retriever.retrieve(
            query=query,
            session_id=data.session_id,
            top_k=5
        )

        if not retrieved_docs:
            return {
                "question": query,
                "answer": "No relevant documents found.",
                "sources": []
            }

        context = "\n\n".join(
            doc["content"] for doc in retrieved_docs
        )

        answer = groq_llm.generate_response(
            query,
            context
        )

        sources = []

        for doc in retrieved_docs:

            metadata = doc["metadata"]

            sources.append({
                "source": metadata.get("source_file", "Unknown"),
                "page": metadata.get(
                    "page",
                    metadata.get("page_label", "Unknown")
                ),
                "similarity_score": round(
                    doc["similarity_score"], 3
                )
            })

        return {
            "question": query,
            "answer": answer,
            "sources": sources
        }

    except Exception as e:

        raise HTTPException(
            status_code=500,
            detail=str(e)
        )