from sqlalchemy import BigInteger, Boolean, Column, DateTime, ForeignKey, Integer, SmallInteger, String, Unicode, UnicodeText, func

from db import Base


class Document(Base):
    __tablename__ = "documents"

    document_id = Column(BigInteger, primary_key=True, autoincrement=True)
    course_id = Column(BigInteger, nullable=False)
    scope = Column(String(10), nullable=False)
    uploaded_by_name = Column(Unicode(255))
    created_by_id = Column(BigInteger, nullable=True)
    is_public = Column(Boolean, nullable=False, default=False)
    title = Column(Unicode(255), nullable=False)
    file_path = Column(Unicode(500), nullable=False)
    original_name = Column(Unicode(255))
    file_type = Column(String(10))
    file_size = Column(BigInteger)
    status = Column(String(20), nullable=False, default="PROCESSING")
    progress = Column(SmallInteger, nullable=False, default=0)
    error_message = Column(UnicodeText)
    chunk_count = Column(Integer, nullable=False, default=0)
    progress_updated_at = Column(DateTime)
    uploaded_at = Column(DateTime, server_default=func.getdate())


class DocumentClass(Base):
    __tablename__ = "document_classes"

    document_id = Column(BigInteger, ForeignKey("documents.document_id", ondelete="CASCADE"), primary_key=True)
    class_id = Column(BigInteger, primary_key=True)
    created_at = Column(DateTime, server_default=func.getdate())


class Chunk(Base):
    __tablename__ = "chunks"

    chunk_id = Column(BigInteger, primary_key=True, autoincrement=True)
    document_id = Column(BigInteger, ForeignKey("documents.document_id", ondelete="CASCADE"), nullable=False)
    page = Column(Integer, nullable=False)
    page_end = Column(Integer, nullable=False)
    page_label = Column(Unicode(10))
    text = Column(UnicodeText, nullable=False)
    vector_index = Column(Integer, nullable=False)
